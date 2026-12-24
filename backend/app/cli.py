"""Command-line driver.

    uv run python -m app.cli health
    uv run python -m app.cli song "how photosynthesis works" --genre pop --level beginner
    uv run python -m app.cli show <song_id>
    uv run python -m app.cli quiz <song_id>            # write the quiz (if needed), then take it
    uv run python -m app.cli quiz <song_id> --answers  # print it with answers instead
    uv run python -m app.cli quiz <song_id> --new      # write a fresh quiz first
"""
from __future__ import annotations

import argparse
import sys
import time

from .config import load_settings
from .main import Services
from .quiz import score
from .schemas import Genre, Level, QuizSubmission, Song, SongCreate, Status


def print_health(s: Services) -> bool:
    all_ok = True
    for label, h in (("LLM", s.llm.health()), ("Music", s.music.health())):
        all_ok &= h.ok
        print(f"{'OK  ' if h.ok else 'DOWN'} {h.name}: {h.detail}")
        if not h.ok and h.start_hint:
            print(f"     start it with: {h.start_hint}")
    return all_ok


def print_song(song: Song) -> None:
    print(f"\n=== {song.concept} ({song.genre}, {song.level}) id={song.id} status={song.status}")
    if song.status == Status.failed:
        print(f"FAILED at {song.failed_stage}: {song.error}")
        return
    if song.facts:
        print("\nFacts (AI-generated: check them against your course material)")
        for f in song.facts:
            star = "*" if f.id == song.main_fact_id else " "
            print(f" {star}{f.id}: {f.statement}   [key term: {f.key_term}]")
    if song.lyrics:
        print(f"\nLyrics: {song.lyrics.title}")
        for section in song.lyrics.sections:
            print(f"\n[{section.tag}]")
            for line in section.lines:
                extra = f"   (display: {line.display})" if line.display != line.sung else ""
                print(f"  {line.sung:<48} {','.join(line.fact_ids):<8}{extra}")
    for w in song.warnings:
        print(f"warning: {w}")


def run_quiz(s: Services, song_id: str, show_answers: bool, new: bool = False) -> int:
    song = s.db.get(song_id)
    if not song.lyrics:
        print("This song has no lyrics yet.")
        return 1
    if new or not song.quiz:
        t = time.monotonic()
        song.quiz = s.pipeline.write_quiz(song)
        s.db.save(song)
        print(f"(quiz written in {time.monotonic() - t:.0f} s)")
    answers: dict[str, int] = {}
    for q in song.quiz:
        print(f"\n{q.id} [{q.kind}, {q.fact_id}] {q.prompt}")
        for i, o in enumerate(q.options):
            mark = "  <- answer" if show_answers and i == q.answer_index else ""
            print(f"   {'ABCD'[i]}) {o}{mark}")
        if show_answers:
            print(f"   why: {q.explanation}")
            continue
        while True:
            choice = input("your answer (A-D): ").strip().upper()
            if choice in ("A", "B", "C", "D"):
                answers[q.id] = "ABCD".index(choice)
                break
    if show_answers:
        return 0
    result = score(song.id, song.quiz, song.facts, QuizSubmission(answers=answers))
    song.quiz_results.append(result)
    s.db.save(song)
    print(f"\nRemembering the song: {result.blank_score.correct}/{result.blank_score.total}")
    print(f"Understanding:        {result.understanding_score.correct}/{result.understanding_score.total}")
    for r in result.results:
        if not r.correct:
            print(f" missed {r.id}: answer was {r.options[r.answer_index]!r}. {r.explanation}")
    for f in result.missed_facts:
        print(f" review {f.id}: {f.statement}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="reasonance")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("health")
    p = sub.add_parser("song")
    p.add_argument("concept")
    p.add_argument("--genre", choices=[g.value for g in Genre], default="pop")
    p.add_argument("--level", choices=[l.value for l in Level], default="beginner")
    p = sub.add_parser("show")
    p.add_argument("song_id")
    p = sub.add_parser("quiz")
    p.add_argument("song_id")
    p.add_argument("--answers", action="store_true", help="print the quiz with answers instead of taking it")
    p.add_argument("--new", action="store_true", help="write a new quiz even if the song has one")
    args = ap.parse_args(argv)

    s = Services(load_settings(), start_jobs=False)
    if args.cmd == "health":
        return 0 if print_health(s) else 1
    if args.cmd == "quiz":
        return run_quiz(s, args.song_id, args.answers, args.new)
    if args.cmd == "show":
        print_song(s.db.get(args.song_id))
        return 0
    song = s.pipeline.create(SongCreate(concept=args.concept, genre=args.genre, level=args.level))
    t = time.monotonic()
    song = s.pipeline.run(song.id)
    print_song(song)
    print(f"\n({time.monotonic() - t:.0f} s)")
    return 0 if song.status == Status.ready_for_review else 1


if __name__ == "__main__":
    sys.exit(main())
