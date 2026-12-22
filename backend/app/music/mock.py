"""Mock music backend for tests and UI work: no GPU, no server.

It writes a short quiet tone as WAV with the standard library, so no audio file
needs to be committed.
"""
from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

from ..schemas import ServiceHealth
from .base import MusicBackend, SongRequest

RATE = 16000


class MockMusic(MusicBackend):
    name = "mock"
    needs_memory = False

    def __init__(self, seconds: int | None = None) -> None:
        self.seconds = seconds  # override the requested length (tests use 1 s)

    def health(self) -> ServiceHealth:
        return ServiceHealth(ok=True, name="Music (mock)", detail="mock backend: plays a placeholder tone, no singing")

    def compose(self, req: SongRequest, out_dir: Path) -> Path:
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / f"{req.song_id}-{req.seed}.wav"
        seconds = self.seconds or req.seconds
        with wave.open(str(path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            frames = bytearray()
            for i in range(seconds * RATE):
                t = i / RATE
                envelope = 0.5 * (1 - math.cos(2 * math.pi * min(1.0, (t % 1.0) / 0.5)))  # gentle pulse each second
                frames += struct.pack("<h", int(1500 * envelope * math.sin(2 * math.pi * 440 * t)))
            w.writeframes(bytes(frames))
        return path
