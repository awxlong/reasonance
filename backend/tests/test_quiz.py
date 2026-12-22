import copy

import pytest

from app.quiz import BLANK, build_quiz, public_quiz, score
from app.schemas import FactSheet, Lyrics, QuizDraft, QuizSubmission
from app.validate import quiz_errors

from .conftest import FACTS, LYRICS, QUIZ

FACT_LIST = FactSheet.model_validate(FACTS).facts
LY = Lyrics.model_validate(LYRICS)


def errors_for(quiz):
    return quiz_errors(FACT_LIST, LY, QuizDraft.model_validate(quiz))


def test_valid_quiz_has_no_errors():
    assert errors_for(QUIZ) == []


def test_blank_answer_must_be_in_its_line():
    q = copy.deepcopy(QUIZ)
    q["blanks"][0]["answer"] = "Glucose"
    errs = errors_for(q)
    assert any("'Glucose' does not appear in the line" in e for e in errs)


def test_blank_must_quote_a_real_lyric_line_but_case_and_punctuation_are_ignored():
    q = copy.deepcopy(QUIZ)
    q["blanks"][0]["lyric_line"] = "chlorophyll is GREEN and bright!"
    assert errors_for(q) == []
    q["blanks"][0]["lyric_line"] = "Chlorophyll is a lovely green"
    assert any("is not a line of the song" in e for e in errors_for(q))


def test_blank_of_partial_word_is_rejected():
    q = copy.deepcopy(QUIZ)
    q["blanks"][1]["answer"] = "wat"
    q["blanks"][1]["options"] = ["wat", "oxy", "sug", "lig"]
    assert any("does not appear" in e for e in errors_for(q))


def test_options_unique_and_answer_present():
    q = copy.deepcopy(QUIZ)
    q["understanding"][1]["options"] = ["Oxygen", "oxygen", "nitrogen", "hydrogen"]
    assert any("must all be different" in e for e in errors_for(q))
    q = copy.deepcopy(QUIZ)
    q["understanding"][2]["answer"] = "CO2"
    assert any("must be exactly one of the options" in e for e in errors_for(q))


def test_fact_ids_exist_and_differ_within_a_kind():
    q = copy.deepcopy(QUIZ)
    q["understanding"][0]["fact_id"] = "f42"
    q["blanks"][1]["fact_id"] = "f2"
    errs = errors_for(q)
    assert any("unknown fact_id 'f42'" in e for e in errs)
    assert any("each blank question must test a different fact" in e for e in errs)


def test_exactly_three_of_each():
    q = copy.deepcopy(QUIZ)
    q["blanks"] = q["blanks"][:2]
    with pytest.raises(ValueError):
        QuizDraft.model_validate(q)


def test_build_quiz_makes_blank_from_the_real_line_and_shuffles():
    questions = build_quiz(QuizDraft.model_validate(QUIZ), LY, seed="abc")
    assert [q.id for q in questions] == ["q1", "q2", "q3", "q4", "q5", "q6"]
    assert [q.kind for q in questions] == ["blank"] * 3 + ["understanding"] * 3
    q2 = questions[1]
    assert q2.prompt.endswith(f"\u201cLeaves breathe in CO2 / Roots drink {BLANK} through and through\u201d")
    assert "water" not in q2.prompt
    assert questions[0].prompt.endswith(f"\u201c{BLANK} is green and bright\u201d")  # first line: no context
    assert q2.options[q2.answer_index] == "water"
    # the draft always lists the answer first; after shuffling it must not always be first
    assert {q.answer_index for q in questions} != {0}
    assert build_quiz(QuizDraft.model_validate(QUIZ), LY, seed="abc") == questions  # deterministic per song


def test_public_quiz_hides_answers():
    pub = public_quiz("s1", build_quiz(QuizDraft.model_validate(QUIZ), LY, seed="s1")).model_dump()
    text = str(pub)
    assert "answer_index" not in text and "explanation" not in text
    assert len(pub["questions"]) == 6


def test_scores_are_separate_and_missed_facts_listed():
    questions = build_quiz(QuizDraft.model_validate(QUIZ), LY, seed="s1")
    answers = {q.id: q.answer_index for q in questions}
    answers["q2"] = (answers["q2"] + 1) % 4          # wrong blank (f4)
    answers["q5"] = (answers["q5"] + 1) % 4          # wrong understanding (f5)
    del answers["q6"]                                 # unanswered understanding (f3)
    r = score("s1", questions, FACT_LIST, QuizSubmission(answers=answers))
    assert (r.blank_score.correct, r.blank_score.total) == (2, 3)
    assert (r.understanding_score.correct, r.understanding_score.total) == (1, 3)
    assert [f.id for f in r.missed_facts] == ["f3", "f4", "f5"]
    assert r.results[5].chosen_index is None and not r.results[5].correct


def test_out_of_range_choice_counts_as_unanswered():
    questions = build_quiz(QuizDraft.model_validate(QUIZ), LY, seed="s1")
    r = score("s1", questions, FACT_LIST, QuizSubmission(answers={"q1": 7}))
    assert r.results[0].chosen_index is None


def test_blanks_that_read_the_same_are_rejected():
    ly = copy.deepcopy(LYRICS)
    ly["sections"][0]["lines"][0] = {"sung": "That is called chlorophyll", "display": "That is called chlorophyll", "fact_ids": ["f2"]}
    ly["sections"][0]["lines"][3] = {"sung": "That is called water", "display": "That is called water", "fact_ids": ["f4"]}
    q = copy.deepcopy(QUIZ)
    q["blanks"][0].update(lyric_line="That is called chlorophyll", answer="chlorophyll",
                          options=["chlorophyll", "glucose", "xylem", "starch"])
    q["blanks"][1].update(lyric_line="That is called water", answer="water")
    errs = quiz_errors(FACT_LIST, Lyrics.model_validate(ly), QuizDraft.model_validate(q))
    assert any("reads the same as blank question 1" in e for e in errs)
