"""Placeholder pipeline: a photo of study notes -> facts -> a song in the learner's language.

Design only. Each stage is typed and documented but not implemented; see README.md for the plan
and model candidates. Runs with the standard library only:

    python experiments/notes_to_song/notes_to_song.py notes.jpg --language es --dry-run
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

# Languages to try first: the code ACE-Step expects in `vocal_language`, and how the
# "sung" line spells a formula (the English rule is "C O two"). Rules belong in
# backend/app/prompts/fragments.json once this leaves the experiment.
LANGUAGES: dict[str, dict[str, str]] = {
    "en": {"name": "English", "formula_example": "CO2 -> C O two"},
    "es": {"name": "Spanish", "formula_example": "CO2 -> ce o dos"},
    "fr": {"name": "French", "formula_example": "CO2 -> cé o deux"},
    "de": {"name": "German", "formula_example": "CO2 -> C O zwei"},
    "pt": {"name": "Portuguese", "formula_example": "CO2 -> cê o dois"},
    "zh": {"name": "Chinese", "formula_example": "CO2 -> 二氧化碳 (name, not letters); needs a non-space blank check"},
    "ja": {"name": "Japanese", "formula_example": "CO2 -> 二酸化炭素; needs a non-space blank check"},
}


@dataclass
class OcrLine:
    text: str
    confidence: float  # 0-1; low-confidence lines are shown to the learner to check
    box: tuple[int, int, int, int] = (0, 0, 0, 0)  # x, y, w, h in the image, to highlight the source


@dataclass
class NoteFact:
    id: str
    statement: str
    key_term: str
    source_lines: list[int]  # indexes into the cleaned notes, so the learner can check each fact
    doubt: str = ""  # set when the note itself looks wrong; never silently corrected


@dataclass
class NotesSong:
    image: Path
    language: str
    ocr_lines: list[OcrLine] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    facts: list[NoteFact] = field(default_factory=list)


class OcrBackend(Protocol):
    """One local OCR model. Candidates: PaddleOCR-VL (Apache 2.0, default), LightOnOCR (Apache 2.0),
    Chandra OCR (handwriting; check its OpenRAIL-M licence), Tesseract (printed text only)."""

    name: str

    def read(self, image: Path) -> list[OcrLine]: ...

    def unload(self) -> None:
        """Free memory before Qwen loads; only one model runs at a time."""


def run_ocr(backend: OcrBackend | None, image: Path) -> list[OcrLine]:
    """Step 1: image -> text lines with positions and confidence."""
    if backend is None:
        raise NotImplementedError("No OCR model chosen yet; see the table in README.md.")
    return backend.read(image)


def clean_notes(lines: list[OcrLine]) -> list[str]:
    """Step 2: join broken lines and fix layout with the LLM. Unreadable text becomes [?];
    nothing is guessed. The learner can edit the result next to the photo."""
    raise NotImplementedError


def facts_from_notes(notes: list[str], language: str, level: str) -> list[NoteFact]:
    """Step 3: prompts/facts_from_notes.txt, validated like FactSheet plus: every fact cites
    source_lines that exist, and its key term appears in those lines."""
    raise NotImplementedError


def plan(image: Path, language: str, genre: str) -> list[str]:
    lang = LANGUAGES[language]
    return [
        f"1. OCR {image.name} with a local model (not chosen yet), then unload it",
        "2. Clean the text with Qwen; mark unreadable parts [?]",
        f"3. Write 5-8 facts in {lang['name']} from the notes only, each citing its lines",
        "4. Learner checks facts against the photo",
        f"5. Write {genre} lyrics in {lang['name']}; sung spelling: {lang['formula_example']}",
        f"6. Write the quiz in {lang['name']}, then unload Qwen",
        f"7. ACE-Step sings with vocal_language=\"{language}\"",
    ]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("image", type=Path)
    ap.add_argument("--language", default="en", choices=sorted(LANGUAGES))
    ap.add_argument("--genre", default="pop")
    ap.add_argument("--dry-run", action="store_true", help="print the plan only (the only mode so far)")
    a = ap.parse_args()
    print("\n".join(plan(a.image, a.language, a.genre)))
    if not a.dry_run:
        run_ocr(None, a.image)


if __name__ == "__main__":
    main()
