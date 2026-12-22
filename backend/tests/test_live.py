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
