"""Pydantic models: the single source of truth for data shapes.

LLM output models (FactSheet, Lyrics) double as the JSON schema sent to the model
for structured output, so keep their fields simple and well described.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, computed_field, field_validator, model_validator


def Text(max_chars: int, min_chars: int = 0, description: str = "") -> object:
    """A string for LLM output, limited to `max_chars` in code only.

    Never put maxLength in a schema sent to the model: llama.cpp turns it into a grammar
    that silently cuts the string off mid-word. Checked here instead, a too-long answer
    fails validation and goes back to the model with a request to shorten it.
    """
    def check(v: str) -> str:
        if len(v) > max_chars:
            raise ValueError(f"too long ({len(v)} characters); rewrite it in under {max_chars} characters")
        return v

    hint = f"under {max_chars} characters"
    return Annotated[str, Field(min_length=min_chars, description=f"{description} ({hint})" if description else hint),
                     AfterValidator(check)]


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
    statement: Text(280, 8, "One atomic, true statement in plain words")  # type: ignore[valid-type]
    key_term: Text(60, 1, "The one word or short phrase the fact hinges on; it appears in the statement")  # type: ignore[valid-type]

    @model_validator(mode="after")
    def _key_term_in_statement(self) -> "Fact":
        if self.key_term.lower() not in self.statement.lower():
            raise ValueError(f"fact {self.id}: key_term {self.key_term!r} must appear word-for-word in its statement")
        return self


class FactSheet(BaseModel):
    verdict: Literal["ok", "not_real", "too_broad", "not_science"] = Field(
        description="ok if the concept is a real, suitably narrow science topic")
    message: Text(400, 0, "Empty when ok; otherwise a short, friendly reason and, for too_broad, 2-3 narrower topics")  # type: ignore[valid-type]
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
    sung: Text(120, 1, "The line exactly as sung: no digits, formulas spelled out ('C O two')")  # type: ignore[valid-type]
    display: Text(120, 1, "The same line for reading, with normal notation ('CO2')")  # type: ignore[valid-type]
    fact_ids: list[str] = Field(description="ids of the facts this line teaches; may be empty for a pure hook line")


class LyricSection(BaseModel):
    tag: str = Field(pattern=SECTION_TAG, description="Verse 1, Chorus, Verse 2, ...")
    lines: list[LyricLine] = Field(min_length=1, max_length=8)


class Lyrics(BaseModel):
    title: Text(80, 1)  # type: ignore[valid-type]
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


# ---------------------------------------------------------------- quiz (LLM output)

Options = Field(min_length=4, max_length=4, description="Exactly four options; one is the answer, three plausible distractors of the same kind")


class BlankDraft(BaseModel):
    fact_id: str
    lyric_line: str = Field(description="One lyric line copied exactly, display version")
    answer: Text(40, 1, "The word or short phrase from lyric_line to blank out")  # type: ignore[valid-type]
    options: list[str] = Options
    explanation: Text(240, 10, "One sentence")  # type: ignore[valid-type]


class UnderstandingDraft(BaseModel):
    fact_id: str
    question: Text(320, 10, "Applies the fact to a new situation not in the song; at most 40 words")  # type: ignore[valid-type]
    answer: Text(120, 1)  # type: ignore[valid-type]
    options: list[str] = Options
    explanation: Text(240, 10, "One sentence")  # type: ignore[valid-type]


class QuizDraft(BaseModel):
    blanks: list[BlankDraft] = Field(min_length=3, max_length=3)
    understanding: list[UnderstandingDraft] = Field(min_length=3, max_length=3)


# ---------------------------------------------------------------- quiz (stored and served)

class QuestionKind(StrEnum):
    blank = "blank"
    understanding = "understanding"


class QuestionPublic(BaseModel):
    id: str
    kind: QuestionKind
    fact_id: str
    prompt: str
    options: list[str]


class Question(QuestionPublic):
    answer_index: int
    explanation: str


class QuizPublic(BaseModel):
    song_id: str
    questions: list[QuestionPublic]


class QuizSubmission(BaseModel):
    answers: dict[str, int] = Field(description="question id -> chosen option index (0-3)")


class Score(BaseModel):
    correct: int
    total: int


class QuestionResult(BaseModel):
    id: str
    kind: QuestionKind
    fact_id: str
    prompt: str
    options: list[str]
    chosen_index: int | None
    answer_index: int
    correct: bool
    explanation: str


class QuizResult(BaseModel):
    song_id: str
    blank_score: Score
    understanding_score: Score
    results: list[QuestionResult]
    missed_facts: list[Fact]
    submitted_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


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
    quiz: list[Question] = []
    quiz_results: list[QuizResult] = []
    audio_file: str | None = None
    audio_note: str | None = None
    parent_id: str | None = Field(default=None, description="the song this one re-sings weak facts from")
    focus_fact_ids: list[str] = Field(default=[], description="the weak facts a re-sing was made for")

    @computed_field  # type: ignore[prop-decorator]
    @property
    def audio_url(self) -> str | None:
        return f"/api/audio/{self.audio_file}" if self.audio_file else None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def has_quiz(self) -> bool:
        return bool(self.quiz)


class ResingRequest(BaseModel):
    genre: Genre
    fact_ids: list[str] | None = Field(default=None, description="facts to re-sing; default: those missed in the latest quiz")


# ---------------------------------------------------------------- progress

class ReviewStep(BaseModel):
    days: int
    due_at: datetime
    done_at: datetime | None = None


class ReviewPlan(BaseModel):
    state: Literal["not_started", "upcoming", "due", "complete"]
    steps: list[ReviewStep] = []
    next_due_at: datetime | None = None


class SongSummary(BaseModel):
    id: str
    title: str
    concept: str
    genre: Genre
    level: Level
    status: Status
    created_at: datetime
    parent_id: str | None
    attempts: int
    latest_blank: Score | None
    latest_understanding: Score | None
    last_quiz_at: datetime | None
    review: ReviewPlan


class MissedFact(BaseModel):
    song_id: str
    song_title: str
    concept: str
    genre: Genre
    fact: Fact
    times_missed: int
    last_missed_at: datetime


class Progress(BaseModel):
    songs: list[SongSummary]
    due: list[SongSummary]
    missed: list[MissedFact]


class ServiceHealth(BaseModel):
    ok: bool
    name: str
    detail: str
    start_hint: str = ""


class Health(BaseModel):
    app: ServiceHealth
    llm: ServiceHealth
    music: ServiceHealth
