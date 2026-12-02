"""Author-agnostic Tibetan OCR package for TibetanPipeline."""

from .backends.base import LineOcrResult, OcrBackend, PageOcrResult
from .raster import PageClassification, classify_page, get_pdf_median_aspect_ratio, render_pdf_page

__all__ = [
    "LineOcrResult",
    "OcrBackend",
    "PageClassification",
    "PageOcrResult",
    "classify_page",
    "get_pdf_median_aspect_ratio",
    "render_pdf_page",
]
