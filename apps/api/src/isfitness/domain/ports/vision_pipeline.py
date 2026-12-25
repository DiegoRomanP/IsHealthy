from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class DetectedRegion:
    label: str
    bbox: tuple[int, int, int, int]
    confidence: float


@dataclass(frozen=True, slots=True)
class OcrLine:
    text: str
    confidence: float
    bbox: tuple[int, int, int, int]


class BarcodeReader(Protocol):
    def read(self, image: bytes) -> str | None: ...


class RegionDetector(Protocol):
    def detect(self, image: bytes) -> list[DetectedRegion]: ...


class OcrEngine(Protocol):
    def extract_lines(self, image: bytes) -> list[OcrLine]: ...


class VisualEmbedder(Protocol):
    @property
    def model_version(self) -> str: ...

    def embed(self, image: bytes) -> tuple[float, ...]: ...


class PerceptualHasher(Protocol):
    def compute(self, image: bytes) -> int: ...
