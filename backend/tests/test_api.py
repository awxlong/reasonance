import copy

from .conftest import FACTS, LYRICS


def test_health_reports_services_separately(make_client):
    c, _ = make_client([])
    body = c.get("/api/health").json()
    assert set(body) == {"app", "llm", "music"} and body["music"]["name"] == "Music (mock)"


def test_create_song_writes_facts_then_lyrics(make_client):
    c, llm = make_client([FACTS, LYRICS])
    song_id = c.post("/api/songs", json={"concept": " how  photosynthesis works ", "genre": "pop",
                                         "level": "beginner"}).json()["song_id"]
    song = c.get(f"/api/songs/{song_id}").json()
    assert song["status"] == "ready_for_review"
    assert song["concept"] == "how photosynthesis works"
    assert len(song["facts"]) == 5 and song["lyrics"]["title"] == "Green Machine"
    lyrics_prompt = llm.calls[1][1]["content"]
    assert "Chlorophyll is the green pigment" in lyrics_prompt and "Main fact: f1" in lyrics_prompt


def test_lyrics_retry_includes_coverage_error(make_client):
    missing_f4 = copy.deepcopy(LYRICS)
    for s in missing_f4["sections"]:
        for l in s["lines"]:
            l["fact_ids"] = [i for i in l["fact_ids"] if i != "f4"]
    c, llm = make_client([FACTS, missing_f4, LYRICS])
    song_id = c.post("/api/songs", json={"concept": "photosynthesis", "genre": "rap", "level": "beginner"}).json()["song_id"]
    assert c.get(f"/api/songs/{song_id}").json()["status"] == "ready_for_review"
    assert "['f4'] are not taught" in llm.calls[2][-1]["content"]


def test_rejected_concept_fails_with_message_and_cannot_retry(make_client):
    c, _ = make_client([{"verdict": "too_broad", "message": "Try 'how muscles contract'.",
                         "main_fact_id": "", "facts": []}])
    song_id = c.post("/api/songs", json={"concept": "biology", "genre": "pop", "level": "beginner"}).json()["song_id"]
    song = c.get(f"/api/songs/{song_id}").json()
    assert song["status"] == "failed" and song["rejected"] == "too_broad"
    assert "muscles" in song["error"]
    assert c.post(f"/api/songs/{song_id}/retry").status_code == 409


def test_llm_failure_can_be_retried_from_failed_stage(make_client):
    bad_lyrics = {"title": "x", "sections": []}
    c, llm = make_client([FACTS, bad_lyrics, bad_lyrics, bad_lyrics, LYRICS])
    song_id = c.post("/api/songs", json={"concept": "photosynthesis", "genre": "pop", "level": "beginner"}).json()["song_id"]
    song = c.get(f"/api/songs/{song_id}").json()
    assert song["status"] == "failed" and song["failed_stage"] == "writing_lyrics"
    song = c.post(f"/api/songs/{song_id}/retry").json()
    assert song["status"] == "ready_for_review" and song["error"] is None
    assert len(llm.calls) == 5  # facts were not rewritten


def test_patch_saves_edits_and_reports_structural_problems(make_client):
    c, _ = make_client([FACTS, LYRICS])
    song_id = c.post("/api/songs", json={"concept": "photosynthesis", "genre": "pop", "level": "beginner"}).json()["song_id"]
    edited = copy.deepcopy(LYRICS)
    edited["sections"][0]["lines"][0]["sung"] = "Chlorophyll is green, alright"
    song = c.patch(f"/api/songs/{song_id}", json={"lyrics": edited}).json()
    assert song["lyrics"]["sections"][0]["lines"][0]["sung"] == "Chlorophyll is green, alright"
    assert song["warnings"] == []
    facts = copy.deepcopy(FACTS["facts"]) + [{"id": "f6", "statement": "Stomata are tiny pores in leaves.",
                                               "key_term": "Stomata"}]
    song = c.patch(f"/api/songs/{song_id}", json={"facts": facts}).json()
    assert any("['f6'] are not taught" in w for w in song["warnings"])
    assert c.patch(f"/api/songs/{song_id}", json={"main_fact_id": "f9"}).status_code == 422


def test_regenerate_lyrics_keeps_facts(make_client):
    c, llm = make_client([FACTS, LYRICS, LYRICS])
    song_id = c.post("/api/songs", json={"concept": "photosynthesis", "genre": "pop", "level": "beginner"}).json()["song_id"]
    song = c.post(f"/api/songs/{song_id}/regenerate", params={"part": "lyrics"}).json()
    assert song["status"] == "ready_for_review" and len(llm.calls) == 3
    assert "original lyrics" in llm.calls[2][0]["content"]


def test_bad_input_is_rejected(make_client):
    c, _ = make_client([])
    assert c.post("/api/songs", json={"concept": "x", "genre": "pop", "level": "beginner"}).status_code == 422
    assert c.post("/api/songs", json={"concept": "tides", "genre": "polka", "level": "beginner"}).status_code == 422
    assert c.get("/api/songs/nope").status_code == 404


def ready_song(c):
    song_id = c.post("/api/songs", json={"concept": "photosynthesis", "genre": "pop", "level": "beginner"}).json()["song_id"]
    return song_id, c.post(f"/api/songs/{song_id}/audio").json()


def test_audio_writes_quiz_then_composes(make_client):
    from .conftest import QUIZ
    c, llm = make_client([FACTS, LYRICS, QUIZ])
    song_id, song = ready_song(c)
    assert song["status"] == "ready" and song["has_quiz"] and "quiz" not in song
    assert song["audio_url"].endswith(".wav")
    assert c.get(song["audio_url"]).status_code == 200
    assert llm.unloads == 0  # the mock backend needs no memory
    assert "Lyrics (display version)" in llm.calls[2][1]["content"]
    assert "Leaves breathe in CO2" in llm.calls[2][1]["content"]


def test_quiz_is_served_without_answers_and_scored(make_client):
    from .conftest import QUIZ
    c, _ = make_client([FACTS, LYRICS, QUIZ])
    song_id, _ = ready_song(c)
    quiz = c.get(f"/api/songs/{song_id}/quiz").json()
    assert len(quiz["questions"]) == 6 and "answer_index" not in str(quiz)
    assert "quiz" not in c.get(f"/api/songs/{song_id}").json()
    result = c.post(f"/api/songs/{song_id}/quiz/submit", json={"answers": {}}).json()
    assert result["blank_score"] == {"correct": 0, "total": 3}
    assert result["understanding_score"] == {"correct": 0, "total": 3}
    assert len(result["missed_facts"]) == 5 and result["results"][0]["explanation"]
    assert len(c.get(f"/api/songs/{song_id}").json()["quiz_results"]) == 1


def test_quiz_retry_includes_validation_error(make_client):
    from .conftest import QUIZ
    bad = copy.deepcopy(QUIZ)
    bad["blanks"][0]["answer"] = "Starch"
    c, llm = make_client([FACTS, LYRICS, bad, QUIZ])
    _, song = ready_song(c)
    assert song["status"] == "ready"
    assert "'Starch' does not appear" in llm.calls[3][-1]["content"]


def test_quiz_failure_is_retried_from_quiz_stage(make_client):
    from .conftest import QUIZ
    c, llm = make_client([FACTS, LYRICS, "{}", "{}", "{}", QUIZ])
    song_id, song = ready_song(c)
    assert song["status"] == "failed" and song["failed_stage"] == "writing_quiz"
    assert c.get(f"/api/songs/{song_id}/quiz").status_code == 409
    song = c.post(f"/api/songs/{song_id}/retry").json()
    assert song["status"] == "ready" and len(llm.calls) == 6


def test_audio_needs_review_state_and_valid_lyrics(make_client):
    from .conftest import QUIZ
    c, _ = make_client([FACTS, LYRICS, QUIZ])
    song_id = c.post("/api/songs", json={"concept": "photosynthesis", "genre": "pop", "level": "beginner"}).json()["song_id"]
    broken = copy.deepcopy(LYRICS)
    broken["sections"] = [s for s in broken["sections"] if s["tag"] != "Chorus"]
    c.patch(f"/api/songs/{song_id}", json={"lyrics": broken})
    r = c.post(f"/api/songs/{song_id}/audio")
    assert r.status_code == 422 and "no [Chorus]" in r.json()["detail"]
    c.patch(f"/api/songs/{song_id}", json={"lyrics": LYRICS})
    assert c.post(f"/api/songs/{song_id}/audio").json()["status"] == "ready"
    assert c.post(f"/api/songs/{song_id}/audio").status_code == 409          # already done
    assert c.patch(f"/api/songs/{song_id}", json={"lyrics": LYRICS}).status_code == 409  # quiz would go stale


def test_sing_again_keeps_quiz_and_makes_new_audio(make_client):
    from .conftest import QUIZ
    c, llm = make_client([FACTS, LYRICS, QUIZ])
    song_id, first = ready_song(c)
    again = c.post(f"/api/songs/{song_id}/audio", params={"again": True}).json()
    assert again["status"] == "ready" and again["has_quiz"]
    assert len(llm.calls) == 3  # no new quiz


def test_real_backend_unloads_llm_before_composing(settings, tmp_path):
    from fastapi.testclient import TestClient

    from app.main import Services, create_app
    from app.music.mock import MockMusic

    from .conftest import QUIZ, FakeLLM

    class HungryMock(MockMusic):
        needs_memory = True

    llm = FakeLLM([FACTS, LYRICS, QUIZ], settings)
    c = TestClient(create_app(Services(settings, llm=llm, music=HungryMock(seconds=1), start_jobs=False)))
    _, song = ready_song(c)
    assert llm.unloads == 1 and "unloaded" in song["audio_note"]


def test_audio_route_rejects_path_tricks(make_client):
    c, _ = make_client([])
    assert c.get("/api/audio/..%2F.env").status_code == 404
    assert c.get("/api/audio/missing.wav").status_code == 404
