"""facts -> lyrics (-> quiz -> audio in later milestones), with job status.

Stages run one at a time behind a single lock: the LLM and the music model do not fit in
memory together, so nothing runs in parallel.
"""
from __future__ import annotations

import json
import logging
import threading
import uuid
from functools import cache
from pathlib import Path

from .db import DB
from .llm import LLMClient, LLMError, dumps
from .schemas import ConceptRejected, FactSheet, Level, Lyrics, Song, SongCreate, Status
from .validate import lyric_errors, lyric_warnings

log = logging.getLogger(__name__)
MODEL_LOCK = threading.Lock()
PROMPTS_DIR = Path(__file__).parent / "prompts"


@cache
def fragments() -> dict[str, dict[str, str]]:
    return json.loads((PROMPTS_DIR / "fragments.json").read_text())


class Pipeline:
    def __init__(self, db: DB, llm: LLMClient, song_seconds: int = 60) -> None:
        self.db = db
        self.llm = llm
        self.song_seconds = song_seconds

    # ------------------------------------------------------------ stages

    def write_facts(self, concept: str, level: Level) -> FactSheet:
        sheet = self.llm.generate("facts", FactSheet, concept=concept, level=level.value,
                                  level_rule=fragments()["level_rule"][level.value])
        if sheet.verdict != "ok":
            raise ConceptRejected(sheet.verdict, sheet.message)
        return sheet

    def write_lyrics(self, song: Song) -> Lyrics:
        facts, main = song.facts, song.main_fact_id
        line_count = f"{round(self.song_seconds * 0.2)}-{round(self.song_seconds * 0.27)}"
        return self.llm.generate(
            "lyrics", Lyrics, check=lambda ly: lyric_errors(facts, main, ly),
            concept=song.concept, level=song.level.value, genre=song.genre.value,
            genre_rule=fragments()["genre_rule"][song.genre.value],
            main_fact_id=main or "", line_count=line_count,
            facts=dumps([f.model_dump() for f in facts]))

    # ------------------------------------------------------------ jobs

    def create(self, req: SongCreate) -> Song:
        song = Song(id=uuid.uuid4().hex[:12], concept=req.concept, genre=req.genre, level=req.level,
                    status=Status.writing_facts)
        return self.db.save(song)

    def run_text(self, song_id: str) -> Song:
        """Run facts and lyrics, starting from the song's current (or failed) stage."""
        song = self.db.get(song_id)
        stage = song.failed_stage or song.status
        song.error = song.failed_stage = None
        try:
            with MODEL_LOCK:
                if stage == Status.writing_facts:
                    song.status = Status.writing_facts
                    self.db.save(song)
                    sheet = self.write_facts(song.concept, song.level)
                    song.facts, song.main_fact_id = sheet.facts, sheet.main_fact_id
                    stage = Status.writing_lyrics
                if stage == Status.writing_lyrics:
                    song.status = Status.writing_lyrics
                    self.db.save(song)
                    song.lyrics = self.write_lyrics(song)
                    song.warnings = lyric_warnings(song.lyrics, self.song_seconds)
            song.status = Status.ready_for_review
        except ConceptRejected as e:
            song.status, song.failed_stage, song.rejected, song.error = (
                Status.failed, Status.writing_facts, e.verdict, e.message)  # type: ignore[assignment]
        except LLMError as e:
            song.status, song.failed_stage, song.error = Status.failed, stage, str(e)
        except Exception as e:  # keep the job record readable whatever happens
            log.exception("text pipeline crashed for %s", song_id)
            song.status, song.failed_stage, song.error = Status.failed, stage, f"Unexpected error: {e}"
        return self.db.save(song)

    def regenerate(self, song_id: str, stage: Status) -> Song:
        """Learner asked for new facts (which also means new lyrics) or new lyrics only."""
        song = self.db.get(song_id)
        song.failed_stage = None
        song.status = stage
        if stage == Status.writing_facts:
            song.facts, song.main_fact_id = [], None
        song.lyrics = None
        self.db.save(song)
        return song

    def start(self, song_id: str) -> None:
        threading.Thread(target=self.run_text, args=(song_id,), daemon=True).start()

