import copy

import pytest
from pydantic import ValidationError

from app.schemas import FactSheet, Lyrics
from app.validate import line_syllables, lyric_errors, lyric_warnings, syllables

from .conftest import FACTS, LYRICS


def facts():
    return FactSheet.model_validate(FACTS)


def test_valid_fact_sheet_and_lyrics_pass():
    sheet = facts()
    assert lyric_errors(sheet.facts, sheet.main_fact_id, Lyrics.model_validate(LYRICS)) == []


def test_key_term_must_appear_in_statement():
    bad = copy.deepcopy(FACTS)
    bad["facts"][0]["key_term"] = "respiration"
    with pytest.raises(ValidationError, match="key_term"):
        FactSheet.model_validate(bad)


def test_fact_count_and_main_fact():
    few = copy.deepcopy(FACTS)
    few["facts"] = few["facts"][:4]
    with pytest.raises(ValidationError, match="5-8 facts"):
        FactSheet.model_validate(few)
    wrong_main = copy.deepcopy(FACTS)
    wrong_main["main_fact_id"] = "f9"
    with pytest.raises(ValidationError, match="main_fact_id"):
        FactSheet.model_validate(wrong_main)


def test_rejection_needs_message_but_no_facts():
    sheet = FactSheet.model_validate({"verdict": "too_broad", "message": "Try photosynthesis.",
                                      "main_fact_id": "", "facts": []})
    assert sheet.verdict == "too_broad"
    with pytest.raises(ValidationError):
        FactSheet.model_validate({"verdict": "not_real", "message": " ", "main_fact_id": "", "facts": []})


def test_uncovered_fact_and_unknown_id_are_errors():
    ly = copy.deepcopy(LYRICS)
    for section in ly["sections"]:
        for l in section["lines"]:
            l["fact_ids"] = ["f9" if i == "f4" else i for i in l["fact_ids"]]
    errors = lyric_errors(facts().facts, "f1", Lyrics.model_validate(ly))
    assert any("unknown fact ids ['f9']" in e for e in errors)
    assert any("['f4'] are not taught" in e for e in errors)


def test_main_fact_must_be_in_chorus():
    errors = lyric_errors(facts().facts, "f2", Lyrics.model_validate(LYRICS))
    assert errors == ["the chorus must teach the main fact f2"]


def test_digits_in_sung_line_are_errors_but_fine_in_display():
    ly = copy.deepcopy(LYRICS)
    ly["sections"][0]["lines"][2]["sung"] = "Leaves breathe in CO2"
    errors = lyric_errors(facts().facts, "f1", Lyrics.model_validate(ly))
    assert len(errors) == 1 and "contains digits" in errors[0]


def test_missing_chorus():
    ly = copy.deepcopy(LYRICS)
    ly["sections"] = [ly["sections"][0], ly["sections"][2]]
    errors = lyric_errors(facts().facts, "f1", Lyrics.model_validate(ly))
    assert "there is no [Chorus] section" in errors


def test_sung_text_has_tags_on_own_lines():
    text = Lyrics.model_validate(LYRICS).sung_text()
    assert text.startswith("[Verse 1]\nChlorophyll is green and bright\n")
    assert "\n\n[Chorus]\n" in text
    assert "C O two" in text and "CO2" in Lyrics.model_validate(LYRICS).display_text()


@pytest.mark.parametrize("word,n", [("cat", 1), ("water", 2), ("oxygen", 3), ("photosynthesis", 5),
                                    ("make", 1), ("chlorophyll", 3)])
def test_syllables(word, n):
    assert syllables(word) == n


def test_line_warnings():
    ly = Lyrics.model_validate(LYRICS)
    assert line_syllables("Photosynthesis, plants make food") == 8
    assert lyric_warnings(ly, 60) == []
    long = copy.deepcopy(LYRICS)
    long["sections"][0]["lines"][0]["sung"] = "Chlorophyll is an extraordinarily complicated molecule indeed"
    assert any("too long" in w for w in lyric_warnings(Lyrics.model_validate(long), 60))
