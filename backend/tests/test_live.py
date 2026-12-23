"""Live tests against the real LLM server. Run with: uv run pytest -m live"""
from dataclasses import replace

import pytest

from app.config import load_settings
from app.main import Services
from app.music.mock import MockMusic
from app.schemas import SongCreate, Status


@pytest.mark.live
def test_photosynthesis_beginner_pop_text_and_quiz(tmp_path):
    s = Services(replace(load_settings(), data_dir=tmp_path, music_backend="mock"),
                 music=MockMusic(seconds=1), start_jobs=False)
    song = s.pipeline.create(SongCreate(concept="how photosynthesis works", genre="pop", level="beginner"))
    song = s.pipeline.run(song.id)
    assert song.status == Status.ready_for_review, song.error
    assert 5 <= len(song.facts) <= 8 and song.lyrics is not None
    s.pipeline.set_stage(song.id, Status.writing_quiz)
    song = s.pipeline.run(song.id)
    assert song.status == Status.ready, song.error
    assert [q.kind for q in song.quiz].count("blank") == 3 and len(song.quiz) == 6


@pytest.mark.live
def test_acestep_sings_a_short_song(tmp_path):
    """Starts ACE-Step (managed), sings 20 seconds, stops it. Needs ../ACE-Step-1.5 installed."""
    from app.main import Services
    from app.music.base import SongRequest
    from app.schemas import Genre
    settings = replace(load_settings(), data_dir=tmp_path, music_backend="acestep")
    music = Services(settings, start_jobs=False).music
    path = music.compose(SongRequest(song_id="live", lyrics="[Verse 1]\nPlants make food from light\nLeaves are green and bright",
                                     genre=Genre.pop, seconds=20, seed=7), tmp_path)
    assert path.suffix == ".mp3" and path.stat().st_size > 50_000
