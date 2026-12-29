from datetime import datetime, timedelta, timezone

from app.progress import missed_facts, resing_facts, review_plan
from app.schemas import Fact, QuestionKind, QuestionResult, QuizResult, Score, Song, Status

from .conftest import FACTS, LYRICS, QUIZ, line

T0 = datetime(2026, 1, 5, 18, 0, tzinfo=timezone.utc)  # first quiz: Monday 6 pm
FACT_OBJS = [Fact(**f) for f in FACTS["facts"]]


def result(at: datetime, wrong: set[str] = frozenset(), song_id: str = "s1", asked: list[str] | None = None) -> QuizResult:
    asked = asked or ["f1", "f2", "f3", "f4", "f5"]
    rs = [QuestionResult(id=f"q{i}", kind=QuestionKind.blank, fact_id=f, prompt="?", options=["a", "b", "c", "d"],
                         chosen_index=0, answer_index=0 if f not in wrong else 1, correct=f not in wrong,
                         explanation="x") for i, f in enumerate(asked)]
    n = sum(r.correct for r in rs)
    return QuizResult(song_id=song_id, blank_score=Score(correct=n, total=len(rs)),
                      understanding_score=Score(correct=0, total=0), results=rs,
                      missed_facts=[f for f in FACT_OBJS if f.id in wrong], submitted_at=at)


def song(*results: QuizResult, id: str = "s1", parent: str | None = None, facts=FACT_OBJS) -> Song:
    return Song(id=id, concept="photosynthesis", genre="pop", level="beginner", status=Status.ready,
                facts=list(facts), main_fact_id="f1", quiz_results=list(results), parent_id=parent)


# ------------------------------------------------------------ review schedule

def test_no_quiz_means_no_reviews_yet():
    assert review_plan(song(), T0).state == "not_started"


def test_reviews_fall_1_3_7_days_after_first_quiz():
    plan = review_plan(song(result(T0)), T0 + timedelta(hours=1))
    assert [s.days for s in plan.steps] == [1, 3, 7]
    assert [s.due_at - T0 for s in plan.steps] == [timedelta(days=d) for d in (1, 3, 7)]
    assert plan.state == "upcoming" and plan.next_due_at == T0 + timedelta(days=1)


def test_review_is_due_from_the_morning_of_its_day():
    s = song(result(T0))
    assert review_plan(s, T0 + timedelta(hours=11)).state == "upcoming"
    assert review_plan(s, T0 + timedelta(hours=15)).state == "due"   # Tuesday 9 am
    assert review_plan(s, T0 + timedelta(days=2)).state == "due"     # overdue stays due


def test_attempts_complete_reviews_in_order_and_early_practice_does_not_count():
    s = song(result(T0), result(T0 + timedelta(minutes=10)),          # retake straight away: practice
             result(T0 + timedelta(days=1, hours=-2)),                # day-1 review, a little early
             result(T0 + timedelta(days=3, hours=5)))                 # day-3 review
    plan = review_plan(s, T0 + timedelta(days=4))
    assert [st.done_at is not None for st in plan.steps] == [True, True, False]
    # the 4-day gap to the last review counts from the day-3 review actually done
    assert plan.state == "upcoming" and plan.next_due_at == T0 + timedelta(days=7, hours=5)


def test_a_late_review_moves_the_next_ones_back_instead_of_making_them_due():
    late = T0 + timedelta(days=10)
    plan = review_plan(song(result(T0), result(late)), late + timedelta(hours=1))
    assert [st.done_at is not None for st in plan.steps] == [True, False, False]
    assert plan.state == "upcoming" and plan.next_due_at == late + timedelta(days=2)


def test_all_reviews_done_is_complete():
    s = song(result(T0), *(result(T0 + timedelta(days=d)) for d in (1, 3, 7)))
    assert review_plan(s, T0 + timedelta(days=30)).state == "complete"


# ------------------------------------------------------------ missed facts

def test_missed_facts_come_from_the_latest_attempt_with_counts():
    s = song(result(T0, {"f3", "f5"}), result(T0 + timedelta(days=1), {"f3"}))
    missed = missed_facts([s])
    assert [(m.fact.id, m.times_missed) for m in missed] == [("f3", 2)]


def test_missed_fact_is_cleared_when_a_later_resing_gets_it_right():
    parent = song(result(T0, {"f3", "f5"}))
    child = song(result(T0 + timedelta(hours=2), set(), song_id="c1", asked=["f3"]), id="c1", parent="s1")
    assert [m.fact.id for m in missed_facts([parent, child])] == ["f5"]


def test_resing_still_missing_the_fact_keeps_it():
    parent = song(result(T0, {"f3"}))
    child = song(result(T0 + timedelta(hours=2), {"f3"}, song_id="c1", asked=["f3"]), id="c1", parent="s1")
    ids = [(m.song_id, m.fact.id) for m in missed_facts([parent, child])]
    assert ("s1", "f3") in ids and ("c1", "f3") in ids


# ------------------------------------------------------------ re-sing facts

def test_resing_tops_up_weak_facts_to_three_in_teaching_order():
    facts, main = resing_facts(song(), ["f5", "f3"])
    assert [f.id for f in facts] == ["f1", "f3", "f5"]  # topped up with the original main fact
    assert main == "f5"                                   # the first (most-missed) weak fact leads the chorus


def test_resing_keeps_all_weak_facts_when_there_are_many():
    facts, main = resing_facts(song(), ["f2", "f3", "f4", "f5"])
    assert [f.id for f in facts] == ["f2", "f3", "f4", "f5"] and main == "f2"


# ------------------------------------------------------------ API

RESING_LYRICS = {
    "title": "Breathe In, Breathe Out",
    "sections": [
        {"tag": "Verse 1", "lines": [line("Photosynthesis feeds the plant", ["f1"]),
                                     line("Making food from light", ["f1"]),
                                     line("Oxygen comes drifting out", ["f5"])]},
        {"tag": "Chorus", "lines": [line("Carbon dioxide, in through the leaf", ["f3"]),
                                    line("Leaves breathe in C O two", ["f3"], "Leaves breathe in CO2")]},
        {"tag": "Verse 2", "lines": [line("Glucose made and oxygen freed", ["f5"])]},
        {"tag": "Chorus", "lines": [line("Carbon dioxide, in through the leaf", ["f3"]),
                                    line("Leaves breathe in C O two", ["f3"], "Leaves breathe in CO2")]},
    ],
}
CORRECT = {**{("blank", b["fact_id"]): b["answer"] for b in QUIZ["blanks"]},
           **{("understanding", u["fact_id"]): u["answer"] for u in QUIZ["understanding"]}}


def finished_song(c) -> str:
    song_id = c.post("/api/songs", json={"concept": "photosynthesis", "genre": "pop", "level": "beginner"}).json()["song_id"]
    assert c.post(f"/api/songs/{song_id}/audio").json()["status"] == "ready"
    return song_id


def answer(c, song_id: str, wrong_facts: set[str]) -> dict:
    answers = {}
    for q in c.get(f"/api/songs/{song_id}/quiz").json()["questions"]:
        right = CORRECT[(q["kind"], q["fact_id"])]
        idx = q["options"].index(right)
        answers[q["id"]] = (idx + 1) % 4 if q["fact_id"] in wrong_facts else idx
    return c.post(f"/api/songs/{song_id}/quiz/submit", json={"answers": answers}).json()


def test_progress_lists_history_due_reviews_and_missed_facts(make_client):
    c, _ = make_client([FACTS, LYRICS, QUIZ])
    assert c.get("/api/progress").json() == {"songs": [], "due": [], "missed": []}
    song_id = finished_song(c)
    answer(c, song_id, {"f5"})
    body = c.get("/api/progress").json()
    [summary] = body["songs"]
    assert summary["title"] == "Green Machine" and summary["attempts"] == 1
    assert summary["latest_understanding"] == {"correct": 2, "total": 3}
    assert summary["review"]["state"] == "upcoming" and body["due"] == []
    assert [m["fact"]["id"] for m in body["missed"]] == ["f5"]


def test_resing_makes_a_new_song_from_missed_facts_in_another_genre(make_client):
    c, llm = make_client([FACTS, LYRICS, QUIZ, RESING_LYRICS])
    song_id = finished_song(c)
    answer(c, song_id, {"f3", "f5"})
    r = c.post(f"/api/songs/{song_id}/resing", json={"genre": "rap"})
    assert r.status_code == 201
    new = c.get(f"/api/songs/{r.json()['song_id']}").json()
    assert new["id"] != song_id and new["parent_id"] == song_id and new["genre"] == "rap"
    assert new["status"] == "ready_for_review" and new["lyrics"]["title"] == "Breathe In, Breathe Out"
    assert [f["id"] for f in new["facts"]] == ["f1", "f3", "f5"] and new["main_fact_id"] == "f3"
    assert new["focus_fact_ids"] == ["f3", "f5"]
    assert "Mood: rap" in llm.calls[-1][0]["content"] and "Main fact: f3" in llm.calls[-1][1]["content"]


def test_resing_needs_a_quiz_and_known_facts(make_client):
    c, _ = make_client([FACTS, LYRICS, QUIZ])
    song_id = finished_song(c)
    assert c.post(f"/api/songs/{song_id}/resing", json={"genre": "rap"}).status_code == 409
    assert c.post(f"/api/songs/{song_id}/resing", json={"genre": "rap", "fact_ids": ["f9"]}).status_code == 422
    answer(c, song_id, set())
    assert c.post(f"/api/songs/{song_id}/resing", json={"genre": "rap"}).status_code == 409  # nothing missed
