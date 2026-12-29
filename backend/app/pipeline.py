"""facts -> lyrics -> (learner review) -> quiz -> audio, with job status.

Stages run one at a time behind a single lock: the LLM and the music model do not fit in
memory together, so nothing runs in parallel. A job starts at the song's current stage
(or its failed stage, on retry) and runs until it needs the learner: ready_for_review
after the lyrics, ready after the audio.
"""
from __future__ import annotations

import json
import logging
import random
import threading
import uuid
from functools import cache
from pathlib import Path

from .db import DB
from .llm import LLMClient, LLMError, dumps
from .music.base import MusicBackend, MusicError, SongRequest
from .quiz import build_quiz
from .progress import resing_facts
from .schemas import (ConceptRejected, FactSheet, Genre, Level, Lyrics, Question, QuizDraft, Song, SongCreate,
                      Status)
from .validate import lyric_errors, lyric_warnings, quiz_errors

log = logging.getLogger(__name__)
MODEL_LOCK = threading.Lock()
PROMPTS_DIR = Path(__file__).parent / "prompts"

# Each stage and the stage after it. None: stop and wait for the learner.
NEXT: dict[Status, Status | None] = {
    Status.writing_facts: Status.writing_lyrics,
    Status.writing_lyrics: None,      # -> ready_for_review
    Status.writing_quiz: Status.composing,
    Status.composing: None,           # -> ready
}
DONE = {Status.writing_lyrics: Status.ready_for_review, Status.composing: Status.ready}


@cache
def fragments() -> dict[str, dict[str, str]]:
    return json.loads((PROMPTS_DIR / "fragments.json").read_text())


class Pipeline:
    def __init__(self, db: DB, llm: LLMClient, music: MusicBackend, audio_dir: Path,
                 song_seconds: int = 60) -> None:
        self.db = db
        self.llm = llm
        self.music = music
        self.audio_dir = audio_dir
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

    def write_quiz(self, song: Song) -> list[Question]:
        assert song.lyrics is not None
        lyrics = song.lyrics
        draft = self.llm.generate(
            "quiz", QuizDraft, check=lambda d: quiz_errors(song.facts, lyrics, d),
            concept=song.concept, level=song.level.value,
            level_rule=fragments()["level_rule"][song.level.value],
            main_fact_id=song.main_fact_id or "",
            facts=dumps([f.model_dump() for f in song.facts]), lyrics=lyrics.display_text())
        return build_quiz(draft, lyrics, seed=song.id)

    def compose(self, song: Song) -> str:
        assert song.lyrics is not None
        if self.music.needs_memory:
            song.audio_note = f"Language model {self.llm.unload()}."
            self.db.save(song)
        seed = random.randint(1, 2**31 - 1)
        path = self.music.compose(SongRequest(song_id=song.id, lyrics=song.lyrics.sung_text(), genre=song.genre,
                                              seconds=self.song_seconds, seed=seed), self.audio_dir)
        if self.music.last_note:
            song.audio_note = " ".join(filter(None, [song.audio_note, self.music.last_note]))
        return path.name

    def _run_stage(self, song: Song, stage: Status) -> None:
        if stage == Status.writing_facts:
            sheet = self.write_facts(song.concept, song.level)
            song.facts, song.main_fact_id = sheet.facts, sheet.main_fact_id
        elif stage == Status.writing_lyrics:
            song.lyrics = self.write_lyrics(song)
            song.warnings = lyric_warnings(song.lyrics, self.song_seconds)
        elif stage == Status.writing_quiz:
            song.quiz = self.write_quiz(song)
        elif stage == Status.composing:
            song.audio_file = self.compose(song)

    # ------------------------------------------------------------ jobs

    def create(self, req: SongCreate) -> Song:
        song = Song(id=uuid.uuid4().hex[:12], concept=req.concept, genre=req.genre, level=req.level,
                    status=Status.writing_facts)
        return self.db.save(song)

    def create_resing(self, parent: Song, genre: Genre, fact_ids: list[str]) -> Song:
        """A new song from a song's weak facts, in another style. Starts at the lyrics:
        the facts were already checked by the learner."""
        facts, main = resing_facts(parent, fact_ids)
        song = Song(id=uuid.uuid4().hex[:12], concept=parent.concept, genre=genre, level=parent.level,
                    status=Status.writing_lyrics, facts=[f.model_copy() for f in facts], main_fact_id=main,
                    parent_id=parent.id, focus_fact_ids=list(dict.fromkeys(fact_ids)))
        return self.db.save(song)

    def run(self, song_id: str) -> Song:
        """Run from the song's current (or failed) stage until it needs the learner."""
        song = self.db.get(song_id)
        stage: Status | None = song.failed_stage or song.status
        if stage not in NEXT:
            return song
        song.error = song.failed_stage = None
        try:
            with MODEL_LOCK:
                while stage is not None:
                    song.status = stage
                    self.db.save(song)
                    self._run_stage(song, stage)
                    song.status = DONE.get(stage, song.status)
                    stage = NEXT[stage]
        except ConceptRejected as e:
            song.status, song.failed_stage, song.rejected, song.error = (
                Status.failed, Status.writing_facts, e.verdict, e.message)  # type: ignore[assignment]
        except (LLMError, MusicError) as e:
            song.status, song.failed_stage, song.error = Status.failed, stage, str(e)
        except Exception as e:  # keep the job record readable whatever happens
            log.exception("pipeline crashed for %s at %s", song_id, stage)
            song.status, song.failed_stage, song.error = Status.failed, stage, f"Unexpected error: {e}"
        return self.db.save(song)

    def set_stage(self, song_id: str, stage: Status) -> Song:
        """Point the song at `stage` and clear whatever that stage and later ones produce."""
        song = self.db.get(song_id)
        song.failed_stage = song.error = None
        song.status = stage
        if stage == Status.writing_facts:
            song.facts, song.main_fact_id = [], None
        if stage in (Status.writing_facts, Status.writing_lyrics):
            song.lyrics, song.warnings = None, []
        if stage in (Status.writing_facts, Status.writing_lyrics, Status.writing_quiz):
            song.quiz, song.quiz_results = [], []
        song.audio_file = song.audio_note = None
        return self.db.save(song)

    def start(self, song_id: str) -> None:
        threading.Thread(target=self.run, args=(song_id,), daemon=True).start()
