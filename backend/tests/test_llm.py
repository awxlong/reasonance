import json

import httpx
import pytest

from app.config import Settings
from app.llm import LLMClient, LLMError, LLMUnavailable, load_prompt
from app.schemas import FactSheet

from .conftest import FACTS, FakeLLM


def test_prompts_fill_without_leftover_placeholders():
    system, user = load_prompt("facts", concept="tides", level="beginner", level_rule="plain words")
    assert "$" not in system + user and "Concept: tides" in user
    system, user = load_prompt("lyrics", concept="c", level="l", genre="pop", genre_rule="r",
                               main_fact_id="f1", line_count="12-16", facts="[]")
    assert "$" not in system + user


def test_generate_retries_with_validation_error_then_succeeds():
    bad = dict(FACTS, facts=FACTS["facts"][:3])
    llm = FakeLLM(["not json at all", bad, FACTS])
    sheet = llm.generate("facts", FactSheet, concept="photosynthesis", level="beginner", level_rule="x")
    assert sheet.main_fact_id == "f1"
    assert len(llm.calls) == 3
    retry_msg = llm.calls[2][-1]["content"]
    assert "5-8 facts" in retry_msg and llm.calls[2][-2]["role"] == "assistant"


def test_generate_runs_extra_check_and_fails_clearly_after_three_tries():
    llm = FakeLLM([FACTS, FACTS, FACTS])
    with pytest.raises(LLMError, match="3 times.*no good"):
        llm.generate("facts", FactSheet, check=lambda s: ["no good"], concept="x", level="b", level_rule="r")


def client(handler, **kw) -> LLMClient:
    return LLMClient(Settings(**kw), http=httpx.Client(transport=httpx.MockTransport(handler)))


def test_openai_request_shape_and_think_stripping():
    seen = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen["url"], seen["body"] = str(req.url), json.loads(req.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "<think>hmm</think>\n{\"a\": 1}"}}]})

    out = client(handler, llm_base_url="http://x:8080").chat_json([{"role": "user", "content": "hi"}], {"type": "object"})
    assert out == '{"a": 1}'
    assert seen["url"] == "http://x:8080/v1/chat/completions"
    assert seen["body"]["response_format"]["json_schema"]["schema"] == {"type": "object"}
    assert seen["body"]["chat_template_kwargs"] == {"enable_thinking": False}


def test_ollama_request_shape():
    seen = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen["url"], seen["body"] = str(req.url), json.loads(req.content)
        return httpx.Response(200, json={"message": {"content": "{}"}})

    client(handler, llm_api="ollama", llm_base_url="http://o:11434", llm_model="qwen4").chat_json([], {"type": "object"})
    assert seen["url"] == "http://o:11434/api/chat"
    assert seen["body"]["format"] == {"type": "object"} and seen["body"]["model"] == "qwen4"


def test_server_down_gives_start_command():
    def handler(req):
        raise httpx.ConnectError("refused")

    c = client(handler, llm_start_hint="llama-server -m q.gguf")
    with pytest.raises(LLMUnavailable, match="llama-server -m q.gguf"):
        c.chat_json([], {})
    h = c.health()
    assert not h.ok and h.start_hint == "llama-server -m q.gguf"


def test_ollama_health_reports_missing_model():
    c = client(lambda r: httpx.Response(200, json={"models": [{"name": "llama3:latest"}]}),
               llm_api="ollama", llm_model="qwen4")
    h = c.health()
    assert not h.ok and "ollama pull qwen4" in h.start_hint


def test_unload_ollama_sends_keep_alive_zero():
    seen = {}

    def handler(req):
        seen["url"], seen["body"] = str(req.url), json.loads(req.content)
        return httpx.Response(200, json={})

    assert "keep_alive" in client(handler, llm_api="ollama", llm_model="qwen4").unload()
    assert seen["url"].endswith("/api/generate") and seen["body"] == {"model": "qwen4", "keep_alive": 0}


def test_unload_llamacpp_waits_for_sleep():
    polls = iter([False, False, True])

    def handler(req):
        if req.url.path == "/models/unload":
            return httpx.Response(404)
        return httpx.Response(200, json={"is_sleeping": next(polls)})

    waits = []
    assert "asleep" in client(handler).unload(sleep=waits.append)
    assert len(waits) == 2


def test_unload_llamacpp_without_sleep_support_fails_readably():
    def handler(req):
        return httpx.Response(404) if req.url.path == "/models/unload" else httpx.Response(200, json={})

    with pytest.raises(LLMError, match="--sleep-idle-seconds"):
        client(handler).unload(sleep=lambda s: None)


def test_unload_router_mode():
    assert "router" in client(lambda r: httpx.Response(200, json={"success": True})).unload()


def test_llm_schemas_never_send_string_max_length():
    """llama.cpp enforces maxLength by cutting strings off mid-word; limits are checked in code instead."""
    from app.schemas import Lyrics, QuizDraft
    for model in (FactSheet, Lyrics, QuizDraft):
        assert "maxLength" not in json.dumps(model.model_json_schema()), model.__name__


def test_too_long_text_is_sent_back_to_be_shortened():
    from app.schemas import QuizDraft

    from .conftest import QUIZ
    long_quiz = json.loads(json.dumps(QUIZ))
    long_quiz["understanding"][0]["question"] = "A plant sits in a cupboard. " * 20 + "Why?"
    llm = FakeLLM([long_quiz, QUIZ])
    llm.generate("quiz", QuizDraft, concept="c", level="b", level_rule="r", main_fact_id="f1", facts="[]", lyrics="")
    assert "rewrite it in under 320 characters" in llm.calls[1][-1]["content"]
