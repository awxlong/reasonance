"""HTTP routes."""
from __future__ import annotations

import re
from datetime import datetime, timezone
from functools import cache

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from .config import Settings, load_settings
from .db import DB, SongNotFound
from .llm import LLMClient
from .music.acestep import AceStepMusic
from .music.base import MusicBackend
from .music.mock import MockMusic
from .pipeline import Pipeline
from .progress import missed_facts, progress
from .quiz import public_quiz, score
from .schemas import (Health, Progress, QuizPublic, QuizResult, QuizSubmission, ResingRequest, ServiceHealth, Song,
                      SongCreate, SongCreated, SongPatch, Status)
from .validate import lyric_errors, lyric_warnings


class Services:
    def __init__(self, settings: Settings, llm: LLMClient | None = None, music: MusicBackend | None = None,
                 start_jobs: bool = True) -> None:
        self.settings = settings
        self.db = DB(settings.db_path)
        self.llm = llm or LLMClient(settings)
        self.music = music or (MockMusic() if settings.music_backend == "mock" else AceStepMusic(
            settings.acestep_base_url, managed=settings.acestep_managed, acestep_dir=settings.acestep_dir,
            lm_model=settings.acestep_lm_model, thinking=settings.acestep_thinking,
            startup_timeout=settings.acestep_startup_timeout, generate_timeout=settings.acestep_generate_timeout,
            log_path=settings.data_dir / "acestep.log"))
        self.pipeline = Pipeline(self.db, self.llm, self.music, settings.audio_dir, settings.song_seconds)
        self.start_jobs = start_jobs

    def start(self, song_id: str) -> None:
        if self.start_jobs:
            self.pipeline.start(song_id)
        else:  # tests: run inline so results are deterministic
            self.pipeline.run(song_id)


@cache
def default_services() -> Services:
    return Services(load_settings())


def create_app(services: Services | None = None) -> FastAPI:
    app = FastAPI(title="Reasonance")

    def svc() -> Services:
        return services or default_services()

    def get_song(song_id: str) -> Song:
        try:
            return svc().db.get(song_id)
        except SongNotFound:
            raise HTTPException(404, "No song with that id.")

    @app.get("/api/health", response_model=Health)
    def health() -> Health:
        s = svc()
        return Health(app=ServiceHealth(ok=True, name="Reasonance", detail="running"),
                      llm=s.llm.health(), music=s.music.health())

    @app.post("/api/songs", response_model=SongCreated, status_code=201)
    def create_song(req: SongCreate) -> SongCreated:
        song = svc().pipeline.create(req)
        svc().start(song.id)
        return SongCreated(song_id=song.id)

    hide_answers = {"quiz"}

    @app.get("/api/songs", response_model=list[Song], response_model_exclude={"__all__": hide_answers})
    def list_songs() -> list[Song]:
        return svc().db.list()

    @app.get("/api/songs/{song_id}", response_model=Song, response_model_exclude=hide_answers)
    def read_song(song_id: str) -> Song:
        return get_song(song_id)

    @app.patch("/api/songs/{song_id}", response_model=Song, response_model_exclude=hide_answers)
    def edit_song(song_id: str, patch: SongPatch) -> Song:
        song = get_song(song_id)
        if song.status != Status.ready_for_review:
            raise HTTPException(409, "Facts and lyrics can only be edited while the song is waiting for review.")
        if patch.facts is not None:
            song.facts = patch.facts
        if patch.main_fact_id is not None:
            song.main_fact_id = patch.main_fact_id
        if patch.lyrics is not None:
            song.lyrics = patch.lyrics
        ids = {f.id for f in song.facts}
        if len(ids) != len(song.facts):
            raise HTTPException(422, "Each fact needs its own id.")
        if song.main_fact_id not in ids:
            raise HTTPException(422, "The main fact must be one of the facts.")
        # Learner edits are allowed to break the structure; show the problems instead of blocking.
        song.warnings = ((lyric_errors(song.facts, song.main_fact_id, song.lyrics)
                          + lyric_warnings(song.lyrics, svc().settings.song_seconds)) if song.lyrics else [])
        return svc().db.save(song)

    @app.post("/api/songs/{song_id}/regenerate", response_model=Song, response_model_exclude=hide_answers)
    def regenerate(song_id: str, part: str) -> Song:
        song = get_song(song_id)
        if song.status not in (Status.ready_for_review, Status.failed):
            raise HTTPException(409, "This song is busy; wait for the current step to finish.")
        stage = {"facts": Status.writing_facts, "lyrics": Status.writing_lyrics}.get(part)
        if stage is None:
            raise HTTPException(422, "part must be 'facts' or 'lyrics'.")
        if stage == Status.writing_lyrics and not song.facts:
            raise HTTPException(409, "There are no facts yet to write lyrics from.")
        svc().pipeline.set_stage(song_id, stage)
        svc().start(song_id)
        return svc().db.get(song_id)

    @app.post("/api/songs/{song_id}/retry", response_model=Song, response_model_exclude=hide_answers)
    def retry(song_id: str) -> Song:
        song = get_song(song_id)
        if song.status != Status.failed:
            raise HTTPException(409, "Only a failed song can be retried.")
        if song.rejected:
            raise HTTPException(409, "This concept was not accepted; try a different or narrower one.")
        svc().start(song_id)
        return svc().db.get(song_id)

    @app.post("/api/songs/{song_id}/audio", response_model=Song, response_model_exclude=hide_answers)
    def make_audio(song_id: str, again: bool = False) -> Song:
        """Learner approved the lyrics: write the quiz, then the music.
        again=true: sing the same lyrics again with a new seed (keeps the quiz)."""
        song = get_song(song_id)
        if again:
            if song.status not in (Status.ready, Status.failed) or not song.quiz:
                raise HTTPException(409, "There is no finished song to sing again yet.")
            svc().pipeline.set_stage(song_id, Status.composing)
        else:
            if song.status != Status.ready_for_review:
                raise HTTPException(409, "The lyrics must be ready for review before making the song.")
            problems = lyric_errors(song.facts, song.main_fact_id, song.lyrics) if song.lyrics else ["no lyrics"]
            if problems:
                raise HTTPException(422, "Fix these before making the song: " + "; ".join(problems))
            svc().pipeline.set_stage(song_id, Status.writing_quiz)
        svc().start(song_id)
        return svc().db.get(song_id)

    @app.get("/api/songs/{song_id}/quiz", response_model=QuizPublic)
    def get_quiz(song_id: str) -> QuizPublic:
        song = get_song(song_id)
        if not song.quiz:
            raise HTTPException(409, "The quiz is written after you approve the lyrics.")
        return public_quiz(song.id, song.quiz)

    @app.post("/api/songs/{song_id}/quiz/submit", response_model=QuizResult)
    def submit_quiz(song_id: str, sub: QuizSubmission) -> QuizResult:
        song = get_song(song_id)
        if not song.quiz:
            raise HTTPException(409, "This song has no quiz yet.")
        result = score(song.id, song.quiz, song.facts, sub)
        song.quiz_results.append(result)
        svc().db.save(song)
        return result

    @app.post("/api/songs/{song_id}/resing", response_model=SongCreated, status_code=201)
    def resing(song_id: str, req: ResingRequest) -> SongCreated:
        """Re-sing a song's weak facts in another style, as a new song that starts at the lyrics."""
        song = get_song(song_id)
        if req.fact_ids is None:
            if not song.quiz_results:
                raise HTTPException(409, "Take the quiz first, so Reasonance knows which facts to practise.")
            wanted = [m.fact.id for m in missed_facts([song])]  # most-missed first
            if not wanted:
                raise HTTPException(409, "You got every question right in your last quiz; nothing to re-sing.")
        else:
            wanted = req.fact_ids
            known = {f.id for f in song.facts}
            unknown = [i for i in wanted if i not in known]
            if not wanted or unknown:
                raise HTTPException(422, f"Choose facts from this song; unknown: {unknown}" if unknown
                                    else "Choose at least one fact to re-sing.")
        new = svc().pipeline.create_resing(song, req.genre, wanted)
        svc().start(new.id)
        return SongCreated(song_id=new.id)

    @app.get("/api/progress", response_model=Progress)
    def get_progress() -> Progress:
        return progress(svc().db.list(limit=500), datetime.now(timezone.utc))

    @app.get("/api/audio/{name}")
    def audio(name: str) -> FileResponse:
        if not re.fullmatch(r"[\w-]+\.(mp3|wav|flac)", name):
            raise HTTPException(404, "No such audio file.")
        path = svc().settings.audio_dir / name
        if not path.is_file():
            raise HTTPException(404, "No such audio file.")
        return FileResponse(path)

    return app


app = create_app()
