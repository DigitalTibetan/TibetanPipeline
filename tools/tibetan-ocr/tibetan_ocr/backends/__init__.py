"""OCR backend abstractions and factory."""

from __future__ import annotations

from .base import LineOcrResult, OcrBackend, PageOcrResult

__all__ = ["LineOcrResult", "OcrBackend", "PageOcrResult", "create_backend"]


def create_backend(name: str, **kwargs: object) -> OcrBackend:
    """Lazily instantiates a named OCR backend ('yigdzin' or 'bdrc-onnx')."""
    normalized = name.strip().lower()
    if normalized == "yigdzin":
        from .yigdzin import YigdzinBackend

        return YigdzinBackend(**kwargs)  # type: ignore[arg-type]
    if normalized in ("bdrc-onnx", "bdrc_onnx", "onnx"):
        from .bdrc_onnx import BdrcOnnxBackend

        return BdrcOnnxBackend(**kwargs)  # type: ignore[arg-type]
    raise ValueError(f"Unknown OCR backend: {name!r}")
