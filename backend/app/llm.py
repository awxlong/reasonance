"""The only module that talks to the LLM.

Two wire formats:
  openai  - llama.cpp's llama-server, LM Studio or any OpenAI-compatible server
            (structured output via response_format json_schema)
  ollama  - Ollama's /api/chat (structured output via format)
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from string import Template
from typing import Callable, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from .config import Settings
from .schemas import ServiceHealth

PROMPTS_DIR = Path(__file__).parent / "prompts"
MAX_ATTEMPTS = 3  # first try + 2 retries with the validation error included

T = TypeVar("T", bound=BaseModel)
Check = Callable[[T], list[str]]


class LLMError(Exception):
    """A readable failure: shown to the learner as-is."""


class LLMUnavailable(LLMError):
    pass


def load_prompt(name: str, **variables: str) -> tuple[str, str]:
    """prompts/<name>.txt holds a system part and a user part split by a '### USER' line.
    Placeholders use $name (string.Template), so JSON braces in prompts are safe."""
    text = (PROMPTS_DIR / f"{name}.txt").read_text()
    system, sep, user = text.partition("\n### USER\n")
    if not sep:
        raise ValueError(f"prompt {name}.txt has no '### USER' line")
    system = system.removeprefix("### SYSTEM\n")
    return Template(system).substitute(variables).strip(), Template(user).substitute(variables).strip()


def _strip_reasoning(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, flags=re.S)
    return fence.group(1) if fence else text


class LLMClient:
    def __init__(self, settings: Settings, http: httpx.Client | None = None) -> None:
        self.s = settings
        self.http = http or httpx.Client(timeout=httpx.Timeout(settings.llm_timeout, connect=5.0))

    # ------------------------------------------------------------ low level

    def _hint(self) -> str:
        if self.s.llm_start_hint:
            return self.s.llm_start_hint
        if self.s.llm_api == "ollama":
            return f"ollama serve   (and once: ollama pull {self.s.llm_model})"
        return "llama-server -m <model.gguf> --port 8080 -c 8192 --sleep-idle-seconds 20"

    def _unavailable(self, exc: Exception) -> LLMUnavailable:
        return LLMUnavailable(
            f"The language model server at {self.s.llm_base_url} is not reachable ({type(exc).__name__}). "
            f"Start it with: {self._hint()}")

    def chat_json(self, messages: list[dict[str, str]], schema: dict) -> str:
        """One chat call constrained to `schema`; returns the raw JSON text."""
        try:
            if self.s.llm_api == "ollama":
                r = self.http.post(f"{self.s.llm_base_url}/api/chat", json={
                    "model": self.s.llm_model, "messages": messages, "format": schema,
                    "stream": False, "think": False,
                    "options": {"temperature": self.s.llm_temperature, "num_ctx": 8192},
                })
                r.raise_for_status()
                content = r.json()["message"]["content"]
            else:
                r = self.http.post(f"{self.s.llm_base_url}/v1/chat/completions", json={
                    "model": self.s.llm_model, "messages": messages,
                    "temperature": self.s.llm_temperature, "max_tokens": 4096,
                    "chat_template_kwargs": {"enable_thinking": False},
                    "response_format": {"type": "json_schema",
                                        "json_schema": {"name": "answer", "strict": True, "schema": schema}},
                })
                r.raise_for_status()
                content = r.json()["choices"][0]["message"]["content"] or ""
        except httpx.TransportError as e:
            raise self._unavailable(e) from e
        except httpx.HTTPStatusError as e:
            raise LLMError(f"The language model server returned HTTP {e.response.status_code}: "
                           f"{e.response.text[:300]}") from e
        except (KeyError, IndexError, ValueError) as e:
            raise LLMError(f"Unexpected reply from the language model server: {e}") from e
        return _strip_reasoning(content)

    # ------------------------------------------------------------ structured generation

    def generate(self, prompt: str, model: type[T], check: Check[T] | None = None, **variables: str) -> T:
        """Fill prompts/<prompt>.txt, ask for JSON matching `model`, validate with Pydantic and
        then `check` (extra rules in code). Retry up to twice with the errors included."""
        system, user = load_prompt(prompt, **variables)
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        schema = model.model_json_schema()
        errors: list[str] = []
        for _ in range(MAX_ATTEMPTS):
            raw = self.chat_json(messages, schema)
            try:
                parsed = model.model_validate_json(raw)
                errors = check(parsed) if check else []
            except ValidationError as e:
                errors = [f"{'.'.join(map(str, err['loc'])) or 'answer'}: {err['msg']}" for err in e.errors()]
                parsed = None
            if not errors and parsed is not None:
                return parsed
            messages += [
                {"role": "assistant", "content": raw},
                {"role": "user", "content": "Your answer has these problems:\n- " + "\n- ".join(errors)
                 + "\nReturn the full corrected JSON. Keep everything that was already right."},
            ]
        raise LLMError(f"The language model gave an invalid {prompt} answer {MAX_ATTEMPTS} times. "
                       f"Last problems: {'; '.join(errors[:5])}")

    # ------------------------------------------------------------ health and memory

    def health(self) -> ServiceHealth:
        name = f"LLM ({self.s.llm_model} via {self.s.llm_api} at {self.s.llm_base_url})"
        try:
            if self.s.llm_api == "ollama":
                r = self.http.get(f"{self.s.llm_base_url}/api/tags", timeout=5)
                r.raise_for_status()
                tags = [m["name"] for m in r.json().get("models", [])]
                wanted = self.s.llm_model if ":" in self.s.llm_model else f"{self.s.llm_model}:latest"
                if wanted not in tags and self.s.llm_model not in tags:
                    return ServiceHealth(ok=False, name=name, detail=f"Ollama is running but has no model "
                                         f"{self.s.llm_model!r}. Installed: {', '.join(tags) or 'none'}",
                                         start_hint=f"ollama pull {self.s.llm_model}")
                return ServiceHealth(ok=True, name=name, detail="ready")
            r = self.http.get(f"{self.s.llm_base_url}/v1/models", timeout=5)
            r.raise_for_status()
            detail = "ready"
            props = self._props()
            if props.get("is_sleeping"):
                detail = "asleep (model unloaded; it reloads on the next request)"
            return ServiceHealth(ok=True, name=name, detail=detail)
        except (httpx.HTTPError, ValueError) as e:
            return ServiceHealth(ok=False, name=name, detail=f"not reachable ({type(e).__name__})",
                                 start_hint=self._hint())

    def _props(self) -> dict:
        try:
            r = self.http.get(f"{self.s.llm_base_url}/props", timeout=5)
            return r.json() if r.status_code == 200 else {}
        except (httpx.HTTPError, ValueError):
            return {}

    def unload(self, sleep: Callable[[float], None] = time.sleep) -> str:
        """Free the LLM's memory before music generation. Returns what was done."""
        mode = self.s.llm_unload
        if mode == "auto":
            mode = "ollama" if self.s.llm_api == "ollama" else "llamacpp"
        if mode == "none":
            return "not unloaded (LLM_UNLOAD=none)"
        try:
            if mode == "ollama":
                self.http.post(f"{self.s.llm_base_url}/api/generate",
                               json={"model": self.s.llm_model, "keep_alive": 0}, timeout=30).raise_for_status()
                return "unloaded (Ollama keep_alive 0)"
            # llama.cpp router mode has an explicit unload.
            r = self.http.post(f"{self.s.llm_base_url}/models/unload", json={"model": self.s.llm_model}, timeout=30)
            if r.status_code < 300:
                return "unloaded (llama.cpp router)"
        except httpx.TransportError:
            return "server not running, nothing to unload"
        except httpx.HTTPStatusError as e:
            raise LLMError(f"Could not unload the language model: HTTP {e.response.status_code}") from e
        # Single-model llama-server: wait for --sleep-idle-seconds to unload it.
        deadline = time.monotonic() + self.s.llm_unload_timeout
        while True:
            props = self._props()
            if "is_sleeping" not in props:
                raise LLMError("This llama-server cannot unload its model, so music generation may run out of "
                               "memory. Restart it with --sleep-idle-seconds 20, or set LLM_UNLOAD=none if "
                               "you have memory to spare.")
            if props["is_sleeping"]:
                return "unloaded (llama-server asleep)"
            if time.monotonic() > deadline:
                raise LLMError(f"The language model was still loaded after {self.s.llm_unload_timeout:.0f} s. "
                               "Restart llama-server with --sleep-idle-seconds 20 (it is probably running "
                               "without that flag), or set LLM_UNLOAD=none.")
            sleep(2.0)


def dumps(obj: object) -> str:
    """Compact JSON for embedding data in prompts."""
    if isinstance(obj, BaseModel):
        return obj.model_dump_json(indent=1)
    return json.dumps(obj, indent=1, ensure_ascii=False, default=lambda o: o.model_dump())
