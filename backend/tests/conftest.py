from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from app.config import Settings
from app.llm import LLMClient
from app.main import Services, create_app
from app.music.mock import MockMusic

FACTS = {
    "verdict": "ok", "message": "", "main_fact_id": "f1",
    "facts": [
        {"id": "f1", "statement": "Plants make their own food by photosynthesis.", "key_term": "photosynthesis"},
        {"id": "f2", "statement": "Chlorophyll is the green pigment that absorbs light.", "key_term": "Chlorophyll"},
        {"id": "f3", "statement": "Plants take in carbon dioxide through their leaves.", "key_term": "carbon dioxide"},
        {"id": "f4", "statement": "Roots take up water from the soil.", "key_term": "water"},
        {"id": "f5", "statement": "Photosynthesis makes glucose and releases oxygen.", "key_term": "oxygen"},
    ],
}


def line(sung: str, ids: list[str], display: str | None = None) -> dict[str, Any]:
    return {"sung": sung, "display": display or sung, "fact_ids": ids}


CHORUS = {"tag": "Chorus", "lines": [line("Photosynthesis, plants make food", ["f1"]),
                                     line("Sunlight turns to something good", ["f1"]),
                                     line("Out comes oxygen to breathe", ["f5"]),
                                     line("Glucose stored in every leaf", ["f5"])]}
LYRICS = {
    "title": "Green Machine",
    "sections": [
        {"tag": "Verse 1", "lines": [line("Chlorophyll is green and bright", ["f2"]),
                                     line("It soaks up all the light", ["f2"]),
                                     line("Leaves breathe in C O two", ["f3"], "Leaves breathe in CO2"),
                                     line("Roots drink water through and through", ["f4"])]},
        CHORUS,
        {"tag": "Verse 2", "lines": [line("Water rising from the ground", ["f4"]),
                                     line("Carbon dioxide all around", ["f3"]),
                                     line("Light and green work as a team", ["f2"]),
                                     line("Making food is quite a dream", [])]},
        CHORUS,
    ],
}


class FakeLLM(LLMClient):
    """Returns scripted replies in order and records every request."""

    def __init__(self, replies: list[Any], settings: Settings | None = None) -> None:
        super().__init__(settings or Settings())
        self.replies = list(replies)
        self.calls: list[list[dict[str, str]]] = []

    def chat_json(self, messages: list[dict[str, str]], schema: dict) -> str:
        self.calls.append([dict(m) for m in messages])
        reply = self.replies.pop(0)
        return reply if isinstance(reply, str) else json.dumps(reply)

    def health(self):  # type: ignore[override]
        from app.schemas import ServiceHealth
        return ServiceHealth(ok=True, name="LLM (fake)", detail="ready")


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(data_dir=tmp_path, music_backend="mock")


@pytest.fixture
def make_client(settings: Settings):
    from fastapi.testclient import TestClient

    def make(replies: list[Any]) -> tuple[TestClient, FakeLLM]:
        llm = FakeLLM(replies, settings)
        services = Services(settings, llm=llm, music=MockMusic(), start_jobs=False)
        return TestClient(create_app(services)), llm

    return make
