"""ACE-Step 1.5 REST client (see ../ACE-Step-1.5/docs/en/API.md).

Flow: POST /release_task -> poll POST /query_result -> GET /v1/audio?path=... -> copy into DATA_DIR.

Managed mode (default): ACE-Step keeps its models in memory until the process exits (about
20 GB on Apple Silicon), which leaves no room for the language model afterwards. So Reasonance
starts the ACE-Step server just before composing and stops it as soon as the file is saved.
"""
from __future__ import annotations

import json
import os
import platform
import signal
import subprocess
import time
from pathlib import Path
from typing import Callable, IO

import httpx

from ..schemas import Genre, ServiceHealth
from .base import MusicBackend, MusicError, SongRequest

# One place for genre style prompts. Every one asks for a clear, prominent vocal: the words are
# the point. No artist or song names, ever.
STYLES: dict[Genre, tuple[str, int]] = {
    Genre.pop: ("upbeat educational pop song, clear prominent lead vocal with crisp diction, bright synths, "
                "simple catchy chorus", 100),
    Genre.rap: ("educational hip hop, clear prominent rap vocal with crisp diction, punchy drums, "
                "steady head-nodding beat, sparse backing so every word is heard", 90),
    Genre.rock: ("energetic pop rock, clear prominent lead vocal with crisp diction, driving electric guitars, "
                 "live drums, chant-along chorus", 120),
    Genre.lullaby: ("gentle lullaby, soft but clear prominent lead vocal with crisp diction, warm piano and "
                    "music box, slow and soothing", 70),
    Genre.jazz: ("light swing jazz, clear prominent lead vocal with crisp diction, upright bass, brushed drums, "
                 "piano, relaxed and playful", 110),
}

POLL_SECONDS = 3.0


def start_command(lm_model: str) -> list[str]:
    cmd = ["uv", "run", "acestep-api"]
    if lm_model:
        cmd += ["--lm-model-path", lm_model]
    return cmd


class AceStepMusic(MusicBackend):
    name = "acestep"

    def __init__(self, base_url: str, *, managed: bool = False, acestep_dir: Path | None = None,
                 lm_model: str = "acestep-5Hz-lm-1.7B", thinking: bool = True,
                 startup_timeout: float = 300.0, generate_timeout: float = 900.0,
                 log_path: Path | None = None, http: httpx.Client | None = None,
                 sleep: Callable[[float], None] = time.sleep,
                 popen: Callable[..., subprocess.Popen] = subprocess.Popen) -> None:
        self.base_url = base_url.rstrip("/")
        self.managed = managed
        self.acestep_dir = acestep_dir
        self.lm_model = lm_model
        self.thinking = thinking and bool(lm_model)
        self.startup_timeout = startup_timeout
        self.generate_timeout = generate_timeout
        self.log_path = log_path
        self.http = http or httpx.Client(timeout=httpx.Timeout(60, connect=5))
        self.sleep = sleep
        self.popen = popen

    # ------------------------------------------------------------ health

    def start_hint(self) -> str:
        where = self.acestep_dir or Path("../ACE-Step-1.5")
        return (f"cd {where} && ACESTEP_LM_BACKEND=mlx uv run acestep-api "
                f"--lm-model-path {self.lm_model or 'none'}   (or start_api_server_macos.sh)")

    def _running(self) -> bool:
        try:
            return self.http.get(f"{self.base_url}/health", timeout=3).status_code == 200
        except httpx.HTTPError:
            return False

    def health(self) -> ServiceHealth:
        name = f"Music (ACE-Step at {self.base_url})"
        if self._running():
            return ServiceHealth(ok=True, name=name, detail="running")
        if self.managed:
            problem = self._install_problem()
            if problem:
                return ServiceHealth(ok=False, name=name, detail=problem,
                                     start_hint="git clone https://github.com/ACE-Step/ACE-Step-1.5.git "
                                                "../ACE-Step-1.5 && cd ../ACE-Step-1.5 && uv sync && uv run acestep-download")
            return ServiceHealth(ok=True, name=name, detail="starts automatically when a song is made")
        return ServiceHealth(ok=False, name=name, detail="not running", start_hint=self.start_hint())

    def _install_problem(self) -> str | None:
        d = self.acestep_dir
        if d is None or not (d / "pyproject.toml").is_file():
            return f"ACE-Step is not installed at {d}"
        if not (d / "checkpoints" / "acestep-v15-turbo").is_dir():
            return "ACE-Step's models are not downloaded (run: uv run acestep-download)"
        if self.lm_model and not (d / "checkpoints" / self.lm_model).is_dir():
            return f"ACE-Step's planner model {self.lm_model} is not downloaded"
        return None

    # ------------------------------------------------------------ managed server

    def _start_server(self) -> subprocess.Popen | None:
        """Start ACE-Step if it is not already running. Returns the process we started, if any."""
        if self._running():
            return None
        problem = self._install_problem()
        if problem:
            raise MusicError(problem + ".")
        env = dict(os.environ, TOKENIZERS_PARALLELISM="false", HF_HUB_OFFLINE="1")
        env.pop("VIRTUAL_ENV", None)   # ours; ACE-Step uses its own .venv
        if platform.system() == "Darwin" and platform.machine() == "arm64":
            env["ACESTEP_LM_BACKEND"] = "mlx"
        if self.lm_model:
            env["ACESTEP_LM_MODEL_PATH"] = self.lm_model
        port = self.base_url.rsplit(":", 1)[-1].split("/")[0]
        cmd = start_command(self.lm_model) + ["--host", "127.0.0.1", "--port", port]
        log: IO[bytes] | int = subprocess.DEVNULL
        if self.log_path:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            log = open(self.log_path, "ab")
        proc = self.popen(cmd, cwd=self.acestep_dir, env=env, stdout=log, stderr=subprocess.STDOUT,
                          start_new_session=True)
        deadline = time.monotonic() + self.startup_timeout
        while not self._running():
            if proc.poll() is not None:
                raise MusicError(f"ACE-Step stopped while starting (exit code {proc.returncode}). "
                                 f"See {self.log_path or 'its output'}.")
            if time.monotonic() > deadline:
                self._stop_server(proc)
                raise MusicError(f"ACE-Step did not start within {self.startup_timeout:.0f} s.")
            self.sleep(2.0)
        return proc

    def _stop_server(self, proc: subprocess.Popen) -> None:
        if proc.poll() is not None:
            return
        try:
            os.killpg(proc.pid, signal.SIGTERM)
            proc.wait(timeout=30)
        except (ProcessLookupError, PermissionError):
            pass
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait(timeout=10)

    # ------------------------------------------------------------ API

    def _post(self, path: str, body: dict) -> object:
        try:
            r = self.http.post(f"{self.base_url}{path}", json=body)
        except httpx.TransportError as e:
            raise MusicError(f"ACE-Step is not reachable at {self.base_url} ({type(e).__name__}). "
                             f"Start it with: {self.start_hint()}") from e
        try:
            wrapped = r.json()
        except ValueError:
            raise MusicError(f"ACE-Step returned HTTP {r.status_code} with no JSON: {r.text[:200]}")
        if r.status_code >= 400 or wrapped.get("code", 200) != 200 or wrapped.get("error"):
            raise MusicError(f"ACE-Step error on {path}: {wrapped.get('error') or wrapped.get('detail') or r.status_code}")
        return wrapped.get("data")

    def payload(self, req: SongRequest) -> dict:
        style, bpm = STYLES[req.genre]
        return {
            "prompt": style,
            "lyrics": req.lyrics,
            "vocal_language": "en",
            "audio_duration": req.seconds,
            "bpm": bpm,
            "inference_steps": 8,
            "batch_size": 1,               # the default is 2
            "thinking": self.thinking,     # needs the planner LM
            "use_format": False,           # never let the model rewrite the lyrics
            "use_random_seed": False,
            "seed": req.seed,
            "audio_format": "mp3",
        }

    def _generate(self, req: SongRequest, out_dir: Path) -> Path:
        data = self._post("/release_task", self.payload(req))
        task_id = data.get("task_id") if isinstance(data, dict) else None
        if not task_id:
            raise MusicError(f"ACE-Step did not return a task id: {data}")
        deadline = time.monotonic() + self.generate_timeout
        while True:
            items = self._post("/query_result", {"task_id_list": [task_id]})
            item = items[0] if isinstance(items, list) and items else {}
            status = int(item.get("status", 0))
            if status == 1:
                break
            if status == 2:
                raise MusicError(f"ACE-Step could not make the song: {item.get('progress_text') or item.get('result')}")
            if time.monotonic() > deadline:
                raise MusicError(f"ACE-Step did not finish within {self.generate_timeout:.0f} s.")
            self.sleep(POLL_SECONDS)
        result = item.get("result")
        files = json.loads(result) if isinstance(result, str) else result   # a JSON string holding a list
        if not files or not files[0].get("file"):
            raise MusicError(f"ACE-Step finished but returned no file: {result!r:.200}")
        url = files[0]["file"]
        try:
            audio = self.http.get(url if url.startswith("http") else f"{self.base_url}{url}", timeout=120)
            audio.raise_for_status()
        except httpx.HTTPError as e:
            raise MusicError(f"Could not download the song from ACE-Step: {e}") from e
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / f"{req.song_id}-{req.seed}.mp3"
        path.write_bytes(audio.content)    # ACE-Step's own output folder is temporary
        return path

    def compose(self, req: SongRequest, out_dir: Path) -> Path:
        proc = self._start_server() if self.managed else None
        self.last_note = ("ACE-Step was started for this song and stopped afterwards to free memory."
                          if proc else "")
        try:
            return self._generate(req, out_dir)
        finally:
            if proc is not None:
                self._stop_server(proc)
