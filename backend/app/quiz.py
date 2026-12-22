"""Turn a validated quiz draft into stored questions, and score submissions."""
from __future__ import annotations

import random

from .schemas import (Fact, Lyrics, Question, QuestionKind, QuestionPublic, QuestionResult, QuizDraft, QuizPublic,
                      QuizResult, QuizSubmission, Score)
from .validate import _norm, find_term, locate_lyric_line

BLANK = "_____"


def _shuffle(options: list[str], answer: str, rng: random.Random) -> tuple[list[str], int]:
    """LLMs tend to put the answer first; shuffle so its position carries no clue."""
    opts = [o.strip() for o in options]
    rng.shuffle(opts)
    return opts, [_norm(o) for o in opts].index(_norm(answer))


def build_quiz(draft: QuizDraft, lyrics: Lyrics, seed: str) -> list[Question]:
    """Assumes `quiz_errors` passed. Blank prompts are made in code from the real lyric line."""
    rng = random.Random(seed)
    questions: list[Question] = []
    for b in draft.blanks:
        line, before = locate_lyric_line(b.lyric_line, lyrics) or (b.lyric_line, None)
        m = find_term(b.answer, line)
        prompt = line[:m.start()] + BLANK + line[m.end():] if m else line
        if before:  # the line before gives context, so similar lines ("That is called ___") stay distinct
            prompt = f"{before} / {prompt}"
        options, idx = _shuffle(b.options, b.answer, rng)
        questions.append(Question(id=f"q{len(questions) + 1}", kind=QuestionKind.blank, fact_id=b.fact_id,
                                  prompt=f"Fill in the missing word from the song: \u201c{prompt}\u201d",
                                  options=options, answer_index=idx, explanation=b.explanation.strip()))
    for u in draft.understanding:
        options, idx = _shuffle(u.options, u.answer, rng)
        questions.append(Question(id=f"q{len(questions) + 1}", kind=QuestionKind.understanding,
                                  fact_id=u.fact_id, prompt=u.question.strip(), options=options,
                                  answer_index=idx, explanation=u.explanation.strip()))
    return questions


def public_quiz(song_id: str, questions: list[Question]) -> QuizPublic:
    return QuizPublic(song_id=song_id, questions=[
        QuestionPublic.model_validate(q.model_dump(include=set(QuestionPublic.model_fields))) for q in questions])


def score(song_id: str, questions: list[Question], facts: list[Fact], sub: QuizSubmission) -> QuizResult:
    results: list[QuestionResult] = []
    for q in questions:
        chosen = sub.answers.get(q.id)
        if chosen is not None and not 0 <= chosen < len(q.options):
            chosen = None
        results.append(QuestionResult(id=q.id, kind=q.kind, fact_id=q.fact_id, prompt=q.prompt, options=q.options,
                                      chosen_index=chosen, answer_index=q.answer_index,
                                      correct=chosen == q.answer_index, explanation=q.explanation))

    def tally(kind: QuestionKind) -> Score:
        mine = [r for r in results if r.kind == kind]
        return Score(correct=sum(r.correct for r in mine), total=len(mine))

    missed_ids = {r.fact_id for r in results if not r.correct}
    return QuizResult(song_id=song_id, blank_score=tally(QuestionKind.blank),
                      understanding_score=tally(QuestionKind.understanding), results=results,
                      missed_facts=[f for f in facts if f.id in missed_ids])
