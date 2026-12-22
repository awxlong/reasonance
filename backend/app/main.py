"""HTTP routes."""
from __future__ import annotations

from functools import cache

from fastapi import FastAPI, HTTPException

from .config import Settings, load_settings
from .db import DB, SongNotFound
from .llm import LLMClient
from .music.acestep import AceStepMusic
from .music.base import MusicBackend
from .music.mock import MockMusic
from .pipeline import Pipeline
from .schemas import Health, ServiceHealth, Song, SongCreate, SongCreated, SongPatch, Status
from .validate import lyric_errors, lyric_warnings


class Services:
    def __init__(self, settings: Settings, llm: LLMClient | None = None, music: MusicBackend | None = None,
                 start_jobs: bool = True) -> None:
        self.settings = settings
        self.db = DB(settings.db_path)
        self.llm = llm or LLMClient(settings)
        self.music = music or (MockMusic() if settings.music_backend == "mock"
                               else AceStepMusic(settings.acestep_base_url))
        self.pipeline = Pipeline(self.db, self.llm, settings.song_seconds)
        self.start_jobs = start_jobs

    def start(self, song_id: str) -> None:
        if self.start_jobs:
            self.pipeline.start(song_id)
        else:  # tests: run inline so results are deterministic
            self.pipeline.run_text(song_id)


@cache
def default_services() -> Services:
    return Services(load_settings())


def create_app(services: Services | None = None) -> FastAPI:
    app = FastAPI(title="MindBeat")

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
        return Health(app=ServiceHealth(ok=True, name="MindBeat", detail="running"),
                      llm=s.llm.health(), music=s.music.health())

    @app.post("/api/songs", response_model=SongCreated, status_code=201)
    def create_song(req: SongCreate) -> SongCreated:
        song = svc().pipeline.create(req)
        svc().start(song.id)
        return SongCreated(song_id=song.id)

    @app.get("/api/songs", response_model=list[Song])
    def list_songs() -> list[Song]:
        return svc().db.list()

    @app.get("/api/songs/{song_id}", response_model=Song)
    def read_song(song_id: str) -> Song:
        return get_song(song_id)

    @app.patch("/api/songs/{song_id}", response_model=Song)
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

    @app.post("/api/songs/{song_id}/regenerate", response_model=Song)
    def regenerate(song_id: str, part: str) -> Song:
        song = get_song(song_id)
        if song.status not in (Status.ready_for_review, Status.failed):
            raise HTTPException(409, "This song is busy; wait for the current step to finish.")
        stage = {"facts": Status.writing_facts, "lyrics": Status.writing_lyrics}.get(part)
        if stage is None:
            raise HTTPException(422, "part must be 'facts' or 'lyrics'.")
        if stage == Status.writing_lyrics and not song.facts:
            raise HTTPException(409, "There are no facts yet to write lyrics from.")
        svc().pipeline.regenerate(song_id, stage)
        svc().start(song_id)
        return svc().db.get(song_id)

    @app.post("/api/songs/{song_id}/retry", response_model=Song)
    def retry(song_id: str) -> Song:
        song = get_song(song_id)
        if song.status != Status.failed:
            raise HTTPException(409, "Only a failed song can be retried.")
        if song.rejected:
            raise HTTPException(409, "This concept was not accepted; try a different or narrower one.")
        svc().start(song_id)
        return svc().db.get(song_id)

    return app


app = create_app()
