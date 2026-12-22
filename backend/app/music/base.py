"""Interface every music backend implements."""
from __future__ import annotations

from abc import ABC, abstractmethod

from ..schemas import ServiceHealth


class MusicBackend(ABC):
    name: str

    @abstractmethod
    def health(self) -> ServiceHealth: ...
