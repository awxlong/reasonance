"""Interface every music backend implements."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

from ..schemas import Genre, ServiceHealth


class MusicError(Exception):
    """A readable failure: shown to the learner as-is."""


@dataclass(frozen=True)
class SongRequest:
    song_id: str
    lyrics: str            # sung text, section tags on their own lines
    genre: Genre
    seconds: int
    seed: int


class MusicBackend(ABC):
    name: str
    needs_memory: bool = True  # True: unload the LLM before composing
    last_note: str = ""        # a short note about the last compose, shown with the song

    @abstractmethod
    def health(self) -> ServiceHealth: ...

    @abstractmethod
    def compose(self, req: SongRequest, out_dir: Path) -> Path:
        """Render the song and return the path of the finished file inside out_dir."""
