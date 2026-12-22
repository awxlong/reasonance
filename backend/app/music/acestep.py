"""ACE-Step 1.5 REST client (see ../ACE-Step-1.5/docs/en/API.md)."""
from __future__ import annotations

import httpx

from pathlib import Path

from ..schemas import ServiceHealth
from .base import MusicBackend, MusicError, SongRequest

START_HINT = "cd ../ACE-Step-1.5 && ACESTEP_NO_INIT=true ./start_api_server_macos.sh   (other OS: uv run acestep-api)"


class AceStepMusic(MusicBackend):
    name = "acestep"

    def __init__(self, base_url: str, http: httpx.Client | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.http = http or httpx.Client(timeout=httpx.Timeout(60, connect=5))

    def health(self) -> ServiceHealth:
        name = f"Music (ACE-Step at {self.base_url})"
        try:
            r = self.http.get(f"{self.base_url}/v1/models", timeout=5)
            r.raise_for_status()
            return ServiceHealth(ok=True, name=name, detail="ready")
        except (httpx.HTTPError, ValueError) as e:
            return ServiceHealth(ok=False, name=name, detail=f"not reachable ({type(e).__name__})",
                                 start_hint=START_HINT)

    def compose(self, req: SongRequest, out_dir: Path) -> Path:
        raise MusicError("The ACE-Step client is not built yet (milestone 4). Set MUSIC_BACKEND=mock for now.")
