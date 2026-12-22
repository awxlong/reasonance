"""Command-line driver.

    uv run python -m app.cli health
    uv run python -m app.cli song "how photosynthesis works" --genre pop --level beginner
    uv run python -m app.cli show <song_id>
"""
from __future__ import annotations

import argparse
import sys
import time

from .config import load_settings
from .main import Services
from .schemas import Genre, Level, Song, SongCreate, Status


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


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="mindbeat")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("health")
    p = sub.add_parser("song")
    p.add_argument("concept")
    p.add_argument("--genre", choices=[g.value for g in Genre], default="pop")
    p.add_argument("--level", choices=[l.value for l in Level], default="beginner")
    p = sub.add_parser("show")
    p.add_argument("song_id")
    args = ap.parse_args(argv)

    s = Services(load_settings(), start_jobs=False)
    if args.cmd == "health":
        return 0 if print_health(s) else 1
    if args.cmd == "show":
        print_song(s.db.get(args.song_id))
        return 0
    song = s.pipeline.create(SongCreate(concept=args.concept, genre=args.genre, level=args.level))
    t = time.monotonic()
    song = s.pipeline.run_text(song.id)
    print_song(song)
    print(f"\n({time.monotonic() - t:.0f} s)")
    return 0 if song.status == Status.ready_for_review else 1


if __name__ == "__main__":
    sys.exit(main())
