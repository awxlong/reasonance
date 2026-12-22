"""Mock music backend for tests and UI work: no GPU, no server."""
from __future__ import annotations

from ..schemas import ServiceHealth
from .base import MusicBackend


class MockMusic(MusicBackend):
    name = "mock"

    def health(self) -> ServiceHealth:
        return ServiceHealth(ok=True, name="Music (mock)", detail="mock backend: returns a bundled audio file")
