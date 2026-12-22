"""Structural checks done in code.

They catch structural mistakes (a fact no lyric teaches, an unknown fact id, a blanked
word that is not in the song), not false science. `errors` are fed back to the LLM for a
retry; `warnings` are shown to the learner but do not block.
"""
from __future__ import annotations

import re

from .schemas import Fact, Lyrics, QuizDraft

_VOWEL_GROUPS = re.compile(r"[aeiouy]+")


def syllables(word: str) -> int:
    """Rough English syllable count; good enough for line length and timing estimates."""
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return 0
    if len(w) <= 3:
        return 1
    w = re.sub(r"(?:[^laeiouy]es|[^laeiouy]ed|[^laeiouy]e)$", "", w)
    w = re.sub(r"^y", "", w)
    return max(1, len(_VOWEL_GROUPS.findall(w)))


def line_syllables(line: str) -> int:
    return sum(syllables(w) for w in re.findall(r"[A-Za-z']+", line))


def lyric_errors(facts: list[Fact], main_fact_id: str | None, lyrics: Lyrics) -> list[str]:
    errors: list[str] = []
    ids = {f.id for f in facts}
    covered: set[str] = set()
    for section in lyrics.sections:
        for line in section.lines:
            unknown = [i for i in line.fact_ids if i not in ids]
            if unknown:
                errors.append(f"line {line.sung!r} cites unknown fact ids {unknown}; valid ids are {sorted(ids)}")
            covered.update(i for i in line.fact_ids if i in ids)
            if re.search(r"\d", line.sung):
                errors.append(f"sung line {line.sung!r} contains digits; spell numbers and formulas as sung "
                              "(digits are fine in 'display')")
    missing = [f.id for f in facts if f.id not in covered]
    if missing:
        errors.append(f"facts {missing} are not taught by any line; every fact needs at least one line "
                      "whose fact_ids include it")
    choruses = [s for s in lyrics.sections if s.tag == "Chorus"]
    if not choruses:
        errors.append("there is no [Chorus] section")
    elif main_fact_id and not any(main_fact_id in l.fact_ids for s in choruses for l in s.lines):
        errors.append(f"the chorus must teach the main fact {main_fact_id}")
    return errors


def lyric_warnings(lyrics: Lyrics, song_seconds: int = 60) -> list[str]:
    warnings: list[str] = []
    lines = lyrics.lines()
    target = (round(song_seconds * 0.2), round(song_seconds * 0.27))  # 12-16 lines for 60 s
    if not target[0] - 2 <= len(lines) <= target[1] + 2:
        warnings.append(f"{len(lines)} lines; about {target[0]}-{target[1]} fit a {song_seconds}-second song")
    long_lines = [l.sung for l in lines if line_syllables(l.sung) > 13]
    if long_lines:
        warnings.append(f"{len(long_lines)} line(s) may be too long to sing clearly: {long_lines[0]!r}")
    return warnings


# ---------------------------------------------------------------- quiz

def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s']", " ", text.lower())).strip()


def find_term(term: str, line: str) -> re.Match[str] | None:
    """Whole-word, case-insensitive match of `term` inside `line`."""
    return re.search(rf"(?<!\w){re.escape(term.strip())}(?!\w)", line, flags=re.I)


def locate_lyric_line(candidate: str, lyrics: Lyrics) -> tuple[str, str | None] | None:
    """(display text, previous line in the same section or None) of the first lyric line
    `candidate` copies, ignoring case and punctuation."""
    want = _norm(candidate)
    for section in lyrics.sections:
        for i, line in enumerate(section.lines):
            if want in (_norm(line.display), _norm(line.sung)):
                return line.display, section.lines[i - 1].display if i > 0 else None
    return None


def matching_lyric_line(candidate: str, lyrics: Lyrics) -> str | None:
    """The display text of the lyric line `candidate` copies (ignoring case and punctuation)."""
    found = locate_lyric_line(candidate, lyrics)
    return found[0] if found else None


def _option_errors(label: str, options: list[str], answer: str) -> list[str]:
    errors = []
    normed = [_norm(o) for o in options]
    if len(set(normed)) != len(normed):
        errors.append(f"{label}: options must all be different, got {options}")
    if _norm(answer) not in normed:
        errors.append(f"{label}: the answer {answer!r} must be exactly one of the options {options}")
    elif normed.count(_norm(answer)) > 1:
        errors.append(f"{label}: the answer appears more than once in the options")
    return errors


def quiz_errors(facts: list[Fact], lyrics: Lyrics, draft: QuizDraft) -> list[str]:
    errors: list[str] = []
    ids = {f.id for f in facts}
    for kind, items in (("blank", draft.blanks), ("understanding", draft.understanding)):
        used = [q.fact_id for q in items]
        if len(set(used)) != len(used):
            errors.append(f"each {kind} question must test a different fact, got {used}")
        for n, q in enumerate(items, 1):
            label = f"{kind} question {n}"
            if q.fact_id not in ids:
                errors.append(f"{label}: unknown fact_id {q.fact_id!r}; valid ids are {sorted(ids)}")
            errors += _option_errors(label, q.options, q.answer)
    blanked_seen: dict[str, int] = {}
    for n, b in enumerate(draft.blanks, 1):
        label = f"blank question {n}"
        line = matching_lyric_line(b.lyric_line, lyrics)
        m = find_term(b.answer, line) if line else None
        if line and m:
            blanked = _norm(line[:m.start()] + " ___ " + line[m.end():])
            if blanked in blanked_seen:
                errors.append(f"{label}: with its word blanked it reads the same as blank question "
                              f"{blanked_seen[blanked]}, so the learner cannot tell them apart; pick a different line")
            blanked_seen.setdefault(blanked, n)
        if line is None:
            errors.append(f"{label}: lyric_line {b.lyric_line!r} is not a line of the song; copy one exactly")
        elif not find_term(b.answer, line):
            errors.append(f"{label}: the blanked answer {b.answer!r} does not appear in the line {line!r}")
        elif len(line.split()) - len(b.answer.split()) < 2:
            errors.append(f"{label}: blanking {b.answer!r} leaves too little of the line to recall it from")
    return errors
