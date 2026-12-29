"""Learning progress: review reminders, facts still missed, and re-sings of weak facts.

Reviews follow a spaced schedule: 1, 3 and 7 days after the learner first takes a song's
quiz. Each gap is counted from the review actually done before it (1 day, then 2, then 4),
so a late review moves the later ones back instead of making them all due at once; a
learner who keeps to time gets days 1, 3 and 7. Each later quiz attempt completes the
earliest open review it is due for; attempts before that are practice. A review counts as
due from REVIEW_GRACE before its time, so a learner who quizzed at 6 pm can do the next
day's review in the morning.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from .schemas import Fact, MissedFact, Progress, ReviewPlan, ReviewStep, Song, SongSummary, Status

REVIEW_DAYS = (1, 3, 7)
REVIEW_GRACE = timedelta(hours=12)
MIN_RESING_FACTS = 3  # the quiz asks 3 questions of each kind, each about a different fact


def review_plan(song: Song, now: datetime) -> ReviewPlan:
    attempts = sorted(r.submitted_at for r in song.quiz_results)
    if not attempts:
        return ReviewPlan(state="not_started")
    base, later = attempts[0], attempts[1:]
    steps: list[ReviewStep] = []
    i, prev_days = 0, 0
    for days in REVIEW_DAYS:
        due = base + timedelta(days=days - prev_days)
        while i < len(later) and later[i] < due - REVIEW_GRACE:
            i += 1  # an early extra attempt: practice, not this review
        done = later[i] if i < len(later) else None
        if done is not None:
            i += 1
        steps.append(ReviewStep(days=days, due_at=due, done_at=done))
        base, prev_days = done or due, days
    open_steps = [s for s in steps if s.done_at is None]
    if not open_steps:
        return ReviewPlan(state="complete", steps=steps)
    nxt = open_steps[0].due_at
    return ReviewPlan(state="due" if now >= nxt - REVIEW_GRACE else "upcoming", steps=steps, next_due_at=nxt)


def summarize(song: Song, now: datetime) -> SongSummary:
    latest = song.quiz_results[-1] if song.quiz_results else None
    return SongSummary(
        id=song.id, title=song.lyrics.title if song.lyrics else song.concept, concept=song.concept,
        genre=song.genre, level=song.level, status=song.status, created_at=song.created_at,
        parent_id=song.parent_id, attempts=len(song.quiz_results),
        latest_blank=latest.blank_score if latest else None,
        latest_understanding=latest.understanding_score if latest else None,
        last_quiz_at=latest.submitted_at if latest else None, review=review_plan(song, now))


def missed_facts(songs: list[Song]) -> list[MissedFact]:
    """Facts missed in each song's latest quiz attempt, unless a later re-sing of that song
    has since been quizzed with that fact answered correctly."""
    children: dict[str, list[Song]] = {}
    for s in songs:
        if s.parent_id:
            children.setdefault(s.parent_id, []).append(s)
    out: list[MissedFact] = []
    for song in songs:
        if not song.quiz_results:
            continue
        latest = song.quiz_results[-1]
        for fact in latest.missed_facts:
            relearned = any(
                r.submitted_at > latest.submitted_at
                and any(q.fact_id == fact.id for q in r.results)
                and all(q.correct for q in r.results if q.fact_id == fact.id)
                for child in children.get(song.id, []) for r in child.quiz_results)
            if relearned:
                continue
            out.append(MissedFact(
                song_id=song.id, song_title=song.lyrics.title if song.lyrics else song.concept,
                concept=song.concept, genre=song.genre, fact=fact,
                times_missed=sum(any(m.id == fact.id for m in r.missed_facts) for r in song.quiz_results),
                last_missed_at=latest.submitted_at))
    out.sort(key=lambda m: (-m.times_missed, -m.last_missed_at.timestamp()))  # most-missed, then most recent
    return out


def progress(songs: list[Song], now: datetime) -> Progress:
    summaries = [summarize(s, now) for s in songs if s.status != Status.failed or s.quiz_results]
    due = sorted((s for s in summaries if s.review.state == "due"),
                 key=lambda s: s.review.next_due_at or now)
    return Progress(songs=summaries, due=due, missed=missed_facts(songs))


def resing_facts(song: Song, wanted: list[str]) -> tuple[list[Fact], str]:
    """The facts for a re-sing: the weak ones first, topped up from the rest of the song so the
    quiz has enough facts to ask about. Returns the facts and the main (chorus) fact id."""
    by_id = {f.id: f for f in song.facts}
    weak = [by_id[i] for i in dict.fromkeys(wanted)]
    extra = sorted((f for f in song.facts if f.id not in wanted),
                   key=lambda f: (f.id != song.main_fact_id, song.facts.index(f)))
    facts = weak + extra[:max(0, MIN_RESING_FACTS - len(weak))]
    facts.sort(key=song.facts.index)  # keep the original teaching order
    return facts, weak[0].id
