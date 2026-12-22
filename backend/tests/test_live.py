"""Live tests against the real LLM server. Run with: uv run pytest -m live"""
import pytest

from app.config import load_settings
from app.main import Services
from app.schemas import SongCreate, Status


@pytest.mark.live
def test_photosynthesis_beginner_pop_text(tmp_path):
    from dataclasses import replace
    s = Services(replace(load_settings(), data_dir=tmp_path, music_backend="mock"), start_jobs=False)
    song = s.pipeline.create(SongCreate(concept="how photosynthesis works", genre="pop", level="beginner"))
    song = s.pipeline.run_text(song.id)
    assert song.status == Status.ready_for_review, song.error
    assert 5 <= len(song.facts) <= 8 and song.lyrics is not None
