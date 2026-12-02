"""Safe PyMuPDF PDF rasterization and pecha/book page classification."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import statistics
from typing import Literal

import numpy as np
from PIL import Image
import pymupdf

PageKind = Literal[
    "blank_verso",
    "cover_or_colophon",
    "pecha_1up",
    "pecha_multiup",
    "book_portrait",
]


@dataclass(frozen=True)
class PageClassification:
    """Result of classifying a rendered PDF page before OCR."""

    kind: PageKind
    width: int
    height: int
    aspect_ratio: float
    central_ink_ratio: float


def get_pdf_median_aspect_ratio(pdf_path: Path, sample_limit: int = 25) -> float | None:
    """Computes the median width/height aspect ratio across sampled pages of a PDF."""
    doc = pymupdf.open(pdf_path)
    try:
        n_pages = len(doc)
        if n_pages == 0:
            return None
        step = max(1, n_pages // sample_limit)
        ratios: list[float] = []
        for idx in range(0, n_pages, step):
            rect = doc[idx].rect
            if rect.height > 0:
                ratios.append(rect.width / rect.height)
        return statistics.median(ratios) if ratios else None
    finally:
        doc.close()


def render_pdf_page(pdf_path: Path, page_index: int, dpi: int = 300) -> Image.Image:
    """Rasterizes a PDF page via PyMuPDF (safe for multi-strip tiled TBRC PDFs)."""
    doc = pymupdf.open(pdf_path)
    try:
        page = doc[page_index]
        pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB, alpha=False)
        return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    finally:
        doc.close()


def classify_page(
    image: Image.Image,
    volume_median_ar: float | None = None,
) -> PageClassification:
    """Classifies a rendered page as blank_verso, cover_or_colophon, pecha_1up, pecha_multiup, or book_portrait."""
    w, h = image.size
    ar = w / max(h, 1)

    gray = np.asarray(image.convert("L"))
    # Crop inner 78% width x 80% height to ignore outer border lines and rotated margin numbers
    x0, x1 = int(w * 0.11), int(w * 0.89)
    y0, y1 = int(h * 0.10), int(h * 0.90)
    body = gray[y0:y1, x0:x1]
    central_ink_ratio = float(np.mean(body < 200)) if body.size > 0 else 0.0

    if central_ink_ratio < 0.004:
        kind: PageKind = "blank_verso"
    elif volume_median_ar is not None and volume_median_ar >= 2.2 and ar < 1.1:
        kind = "cover_or_colophon"
    elif ar >= 2.2:
        # Check for bilingual/English colophon leaves with sparse centered Latin lines
        if central_ink_ratio < 0.015 and _looks_like_sparse_colophon(body):
            kind = "cover_or_colophon"
        else:
            kind = "pecha_1up"
    elif ar >= 1.1:
        kind = "pecha_multiup"
    else:
        kind = "book_portrait"

    return PageClassification(
        kind=kind,
        width=w,
        height=h,
        aspect_ratio=round(ar, 3),
        central_ink_ratio=round(central_ink_ratio, 5),
    )


def _looks_like_sparse_colophon(body_gray: np.ndarray) -> bool:
    """Heuristic check for sparse centered publisher/colophon sheets without pecha framing."""
    if body_gray.size == 0:
        return False
    ink = body_gray < 200
    left_strip = float(np.mean(ink[:, : max(1, ink.shape[1] // 6)]))
    right_strip = float(np.mean(ink[:, -max(1, ink.shape[1] // 6) :]))
    return left_strip < 0.002 and right_strip < 0.002
