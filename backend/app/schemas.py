"""Pydantic models: the single source of truth for data shapes.

LLM output models (FactSheet, Lyrics) double as the JSON schema sent to the model
for structured output, so keep their fields simple and well described.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class Genre(StrEnum):
    rap = "rap"
    pop = "pop"
    rock = "rock"
    lullaby = "lullaby"
    jazz = "jazz"


class Level(StrEnum):
    beginner = "beginner"
    intermediate = "intermediate"


class Status(StrEnum):
    writing_facts = "writing_facts"
    writing_lyrics = "writing_lyrics"
    ready_for_review = "ready_for_review"
    writing_quiz = "writing_quiz"
    composing = "composing"
    ready = "ready"
    failed = "failed"


# ---------------------------------------------------------------- facts

class Fact(BaseModel):
    id: str = Field(pattern=r"^f[1-9][0-9]?$", description="f1, f2, ... in order")
    statement: str = Field(min_length=8, max_length=280, description="One atomic, true statement in plain words")
    key_term: str = Field(min_length=1, max_length=60, description="The one word or short phrase the fact hinges on; it appears in the statement")

    @model_validator(mode="after")
    def _key_term_in_statement(self) -> "Fact":
        if self.key_term.lower() not in self.statement.lower():
            raise ValueError(f"fact {self.id}: key_term {self.key_term!r} must appear word-for-word in its statement")
        return self


class FactSheet(BaseModel):
    verdict: Literal["ok", "not_real", "too_broad", "not_science"] = Field(
        description="ok if the concept is a real, suitably narrow science topic")
    message: str = Field(max_length=400, description="Empty when ok; otherwise a short, friendly reason and, for too_broad, 2-3 narrower topics")
    main_fact_id: str = Field(description="id of the single most important fact (goes in the chorus); empty when not ok")
    facts: list[Fact] = Field(max_length=8, description="5-8 facts when ok; empty otherwise")

    @model_validator(mode="after")
    def _check(self) -> "FactSheet":
        if self.verdict != "ok":
            if not self.message.strip():
                raise ValueError("message must explain why the concept was not accepted")
            return self
        if not 5 <= len(self.facts) <= 8:
            raise ValueError(f"need 5-8 facts, got {len(self.facts)}")
        ids = [f.id for f in self.facts]
        if len(set(ids)) != len(ids):
            raise ValueError(f"fact ids must be unique, got {ids}")
        if self.main_fact_id not in ids:
            raise ValueError(f"main_fact_id {self.main_fact_id!r} is not one of {ids}")
        return self


class ConceptRejected(Exception):
    """The LLM judged the concept not real, too broad or outside science."""

    def __init__(self, verdict: str, message: str) -> None:
        super().__init__(message)
        self.verdict = verdict
        self.message = message


# ---------------------------------------------------------------- lyrics

SECTION_TAG = r"^(Intro|Verse [1-4]|Pre-Chorus|Chorus|Bridge|Outro)$"


class LyricLine(BaseModel):
    sung: str = Field(min_length=1, max_length=120, description="The line exactly as sung: no digits, formulas spelled out ('C O two')")
    display: str = Field(min_length=1, max_length=120, description="The same line for reading, with normal notation ('CO2')")
    fact_ids: list[str] = Field(description="ids of the facts this line teaches; may be empty for a pure hook line")


class LyricSection(BaseModel):
    tag: str = Field(pattern=SECTION_TAG, description="Verse 1, Chorus, Verse 2, ...")
    lines: list[LyricLine] = Field(min_length=1, max_length=8)


class Lyrics(BaseModel):
    title: str = Field(min_length=1, max_length=80)
    sections: list[LyricSection] = Field(min_length=2, max_length=7)

    def lines(self) -> list[LyricLine]:
        return [line for s in self.sections for line in s.lines]

    def _text(self, attr: str) -> str:
        blocks = [f"[{s.tag}]\n" + "\n".join(getattr(l, attr) for l in s.lines) for s in self.sections]
        return "\n\n".join(blocks)

    def sung_text(self) -> str:
        """What ACE-Step sings: section tags on their own lines."""
        return self._text("sung")

    def display_text(self) -> str:
        return self._text("display")


# ---------------------------------------------------------------- songs

class SongCreate(BaseModel):
    concept: str = Field(min_length=3, max_length=120)
    genre: Genre
    level: Level

    @field_validator("concept")
    @classmethod
    def _clean(cls, v: str) -> str:
        v = re.sub(r"\s+", " ", v).strip()
        if len(v) < 3:
            raise ValueError("concept is too short")
        return v


class SongCreated(BaseModel):
    song_id: str


class SongPatch(BaseModel):
    facts: list[Fact] | None = None
    main_fact_id: str | None = None
    lyrics: Lyrics | None = None


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Song(BaseModel):
    id: str
    concept: str
    genre: Genre
    level: Level
    status: Status
    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)
    facts: list[Fact] = []
    main_fact_id: str | None = None
    lyrics: Lyrics | None = None
    warnings: list[str] = []
    error: str | None = None
    failed_stage: Status | None = None
    rejected: Literal["not_real", "too_broad", "not_science"] | None = None


class ServiceHealth(BaseModel):
    ok: bool
    name: str
    detail: str
    start_hint: str = ""


class Health(BaseModel):
    app: ServiceHealth
    llm: ServiceHealth
    music: ServiceHealth
