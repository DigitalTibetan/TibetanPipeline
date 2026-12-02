"""Shared protocol and dataclasses for pluggable Tibetan OCR backends."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

from PIL import Image


@dataclass
class LineOcrResult:
    """Recognition output for a single text line."""

    text: str
    bbox: tuple[int, int, int, int] | None = None
    confidence: float | None = None
    raw_wylie: str | None = None
    role: str = "body"  # body | yig_chung | mchan_bu | margin


@dataclass
class PageOcrResult:
    """Recognition output for a full page image."""

    backend: str
    text: str
    lines: list[LineOcrResult]
    elapsed_s: float
    peak_vram_mb: float | None = None
    meta: dict[str, Any] = field(default_factory=dict)


class OcrBackend(Protocol):
    """Protocol implemented by every Tibetan OCR backend."""

    name: str

    def recognize_page(self, image: Image.Image) -> PageOcrResult:
        """Recognizes all text on a page image."""
        ...

    def recognize_line(self, line_crop: Image.Image) -> LineOcrResult:
        """Recognizes text in a single cropped line image."""
        ...
