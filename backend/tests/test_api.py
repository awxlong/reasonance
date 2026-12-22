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
