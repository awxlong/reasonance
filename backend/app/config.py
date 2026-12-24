"""Settings, read from the repo-root .env (environment variables win)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

REPO_ROOT = Path(__file__).resolve().parents[2]


def _read_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.split(" #", 1)[0].strip().strip('"').strip("'")
        values[key.strip()] = value
    return values


@dataclass(frozen=True)
class Settings:
    llm_api: Literal["openai", "ollama"] = "openai"
    llm_base_url: str = "http://127.0.0.1:8080"
    llm_model: str = "local"
    llm_unload: Literal["auto", "ollama", "llamacpp", "none"] = "auto"
    llm_unload_timeout: float = 180.0
    llm_start_hint: str = ""
    llm_temperature: float = 0.3
    llm_timeout: float = 300.0
    acestep_base_url: str = "http://localhost:8001"
    # managed: Reasonance starts the ACE-Step server for each song and stops it afterwards,
    # because ACE-Step keeps its models (about 20 GB on Apple Silicon) in memory until it exits.
    acestep_managed: bool = True
    acestep_dir: Path = field(default_factory=lambda: REPO_ROOT.parent / "ACE-Step-1.5")
    acestep_lm_model: str = "acestep-5Hz-lm-1.7B"   # planner LM; empty: none (then thinking is off)
    acestep_thinking: bool = True
    acestep_startup_timeout: float = 300.0
    acestep_generate_timeout: float = 900.0
    music_backend: Literal["acestep", "mock"] = "acestep"
    song_seconds: int = 60
    data_dir: Path = field(default_factory=lambda: REPO_ROOT / "data")

    @property
    def db_path(self) -> Path:
        return self.data_dir / "reasonance.sqlite3"

    @property
    def audio_dir(self) -> Path:
        return self.data_dir / "audio"


def load_settings(env_file: Path | None = None) -> Settings:
    file_values = _read_env_file(env_file or REPO_ROOT / ".env")

    def get(key: str, default: str) -> str:
        return os.environ.get(key, file_values.get(key, default))

    def path(key: str, default: str) -> Path:
        p = Path(os.path.expanduser(get(key, default)))
        return p if p.is_absolute() else (REPO_ROOT / p).resolve()

    def flag(key: str, default: str) -> bool:
        return get(key, default).strip().lower() in ("1", "true", "yes", "on")

    api = get("LLM_API", "openai")
    default_url = "http://localhost:11434" if api == "ollama" else "http://127.0.0.1:8080"
    return Settings(
        llm_api=api,  # type: ignore[arg-type]
        llm_base_url=get("LLM_BASE_URL", default_url).rstrip("/"),
        llm_model=get("LLM_MODEL", "local"),
        llm_unload=get("LLM_UNLOAD", "auto"),  # type: ignore[arg-type]
        llm_unload_timeout=float(get("LLM_UNLOAD_TIMEOUT", "180")),
        llm_start_hint=get("LLM_START_HINT", ""),
        llm_temperature=float(get("LLM_TEMPERATURE", "0.3")),
        llm_timeout=float(get("LLM_TIMEOUT", "300")),
        acestep_base_url=get("ACESTEP_BASE_URL", "http://localhost:8001").rstrip("/"),
        acestep_managed=flag("ACESTEP_MANAGED", "true"),
        acestep_dir=path("ACESTEP_DIR", "../ACE-Step-1.5"),
        acestep_lm_model=get("ACESTEP_LM_MODEL", "acestep-5Hz-lm-1.7B"),
        acestep_thinking=flag("ACESTEP_THINKING", "true"),
        acestep_startup_timeout=float(get("ACESTEP_STARTUP_TIMEOUT", "300")),
        acestep_generate_timeout=float(get("ACESTEP_GENERATE_TIMEOUT", "900")),
        music_backend=get("MUSIC_BACKEND", "acestep"),  # type: ignore[arg-type]
        song_seconds=int(get("SONG_SECONDS", "60")),
        data_dir=path("DATA_DIR", "./data"),
    )
