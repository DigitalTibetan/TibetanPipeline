"""Pecha layout helpers: multi-up splitting, margin extraction, and yig chung tagging."""

from __future__ import annotations

import re
import shutil
import statistics
import subprocess
from typing import Any

import numpy as np
from PIL import Image

from .backends.base import LineOcrResult


def split_multiup_bands(
    image: Image.Image,
) -> list[tuple[int, Image.Image, tuple[int, int, int, int]]]:
    """Splits a multi-up pecha sheet into horizontal folio bands using ink-projection valleys."""
    w, h = image.size
    gray = np.asarray(image.convert("L"))
    ink = (gray < 200).astype(np.float32)
    row_density = np.mean(ink[:, int(w * 0.05) : int(w * 0.95)], axis=1)

    # Smooth row density slightly to bridge small inter-line gaps inside a single folio.
    win = max(9, int(h * 0.015) | 1)
    kernel = np.ones(win, dtype=np.float32) / win
    smooth = np.convolve(row_density, kernel, mode="same")

    active = smooth > 0.006
    bands: list[tuple[int, int]] = []
    in_band = False
    start_y = 0
    for y, flag in enumerate(active.tolist()):
        if flag and not in_band:
            start_y = y
            in_band = True
        elif not flag and in_band:
            if (y - start_y) >= int(h * 0.12):
                bands.append((max(0, start_y - 12), min(h, y + 12)))
            in_band = False
    if in_band and (h - start_y) >= int(h * 0.12):
        bands.append((max(0, start_y - 12), h))

    if len(bands) <= 1:
        return [(0, image, (0, 0, w, h))]

    out: list[tuple[int, Image.Image, tuple[int, int, int, int]]] = []
    for idx, (y0, y1) in enumerate(bands):
        crop = image.crop((0, y0, w, y1))
        out.append((idx, crop, (0, y0, w, y1)))
    return out


def _ocr_margin_digits(crop: Image.Image) -> int | None:
    """Runs tesseract --psm 7 digits OCR on 90-deg CW and CCW rotations of a vertical margin strip."""
    if shutil.which("tesseract") is None:
        return None
    gray = np.asarray(crop.convert("L"))
    if gray.size == 0 or float(np.mean(gray < 180)) < 0.001:
        return None

    # Trim whitespace around the ink in the margin box for cleaner digit recognition.
    ys, xs = np.where(gray < 180)
    if len(ys) == 0:
        return None
    pad = 8
    y0, y1 = max(0, int(ys.min()) - pad), min(gray.shape[0], int(ys.max()) + pad)
    x0, x1 = max(0, int(xs.min()) - pad), min(gray.shape[1], int(xs.max()) + pad)
    trimmed = crop.crop((x0, y0, x1, y1))

    candidates: list[int] = []
    for angle in (-90, 90):
        rot = trimmed.rotate(angle, expand=True)
        # Upscale small margin crops to >= 60px height for reliable Tesseract digit recognition.
        rw, rh = rot.size
        if rh < 60:
            scale = max(2, 60 // max(rh, 1))
            rot = rot.resize((rw * scale, rh * scale), Image.Resampling.BILINEAR)
        import io

        buf = io.BytesIO()
        rot.save(buf, format="PNG")
        try:
            proc = subprocess.run(
                [
                    "tesseract",
                    "stdin",
                    "stdout",
                    "--psm",
                    "7",
                    "-c",
                    "tessedit_char_whitelist=0123456789",
                ],
                input=buf.getvalue(),
                capture_output=True,
                timeout=5,
                check=False,
            )
        except Exception:
            continue
        txt = proc.stdout.decode("utf-8", errors="ignore").strip()
        m = re.fullmatch(r"\d{1,4}", txt)
        if m:
            candidates.append(int(m.group(0)))

    return candidates[0] if candidates else None


def extract_pecha_margins(image: Image.Image) -> dict[str, Any]:
    """Extracts left/right vertical margin regions and optional Bylakuppe reprint page number."""
    w, h = image.size
    left_bbox = (0, 0, int(w * 0.10), h)
    right_bbox = (int(w * 0.90), 0, w, h)

    # Locate the outer right vertical frame line inside the rightmost 15% of the pecha to isolate the reprint number.
    gray = np.asarray(image.convert("L"))
    right_strip = gray[:, int(w * 0.85) :]
    col_dark = np.mean(right_strip < 160, axis=0)
    border_cols = np.where(col_dark > 0.35)[0]
    if len(border_cols) > 0:
        inner_border_x = int(w * 0.85) + int(border_cols[0])
        # The reprint page number typically sits inside the right compartment or just past the border.
        outer_border_x = int(w * 0.85) + int(border_cols[-1])
        if outer_border_x - inner_border_x > 25:
            margin_crop = image.crop((inner_border_x + 4, int(h * 0.12), outer_border_x - 4, int(h * 0.88)))
        else:
            margin_crop = image.crop((inner_border_x + 4, int(h * 0.12), w - 4, int(h * 0.88)))
    else:
        margin_crop = image.crop((int(w * 0.91), int(h * 0.12), w - 4, int(h * 0.88)))

    reprint_page = _ocr_margin_digits(margin_crop)
    return {
        "reprint_page": reprint_page,
        "left_margin_bbox": list(left_bbox),
        "right_margin_bbox": list(right_bbox),
    }


def tag_line_roles(lines: list[LineOcrResult]) -> list[LineOcrResult]:
    """Tags small-height lines (<= 0.72x median body height) as 'yig_chung' per Plan 001 Section 3.3."""
    boxed = [ln for ln in lines if ln.bbox is not None]
    if len(boxed) < 2:
        return lines

    max_w = max(ln.bbox[2] - ln.bbox[0] for ln in boxed if ln.bbox is not None)
    wide_heights = [
        ln.bbox[3] - ln.bbox[1]
        for ln in boxed
        if ln.bbox is not None and (ln.bbox[2] - ln.bbox[0]) >= 0.25 * max_w
    ]
    heights = wide_heights or [ln.bbox[3] - ln.bbox[1] for ln in boxed if ln.bbox is not None]
    median_h = statistics.median(heights) if heights else 0
    if median_h < 24:
        return lines

    for ln in boxed:
        if ln.bbox is None:
            continue
        lh = ln.bbox[3] - ln.bbox[1]
        if lh <= 0.72 * median_h:
            ln.role = "yig_chung"
        else:
            ln.role = "body"
    return lines


def crop_box_with_midpoints(
    boxes: list[tuple[int, int, int, int]],
    idx: int,
    img_w: int,
    img_h: int,
    pad_x: int = 16,
) -> tuple[int, int, int, int]:
    """Computes generous line crop bounds clamped at midpoints to overlapping neighbor lines."""
    x0, y0, x1, y1 = boxes[idx]
    bh = max(1, y1 - y0)
    cy0 = max(0, y0 - max(20, int(0.80 * bh)))
    cy1 = min(img_h, y1 + max(18, int(0.65 * bh)))

    for j, (nx0, ny0, nx1, ny1) in enumerate(boxes):
        if j == idx:
            continue
        # Only clamp against boxes that horizontally overlap this line.
        if min(x1, nx1) <= max(x0, nx0):
            continue
        if ny1 <= y0:
            mid = (ny1 + y0) // 2 - 4
            cy0 = max(cy0, mid)
        elif ny0 >= y1:
            mid = (y1 + ny0) // 2 + 4
            cy1 = min(cy1, mid)

    cx0 = max(0, x0 - pad_x)
    cx1 = min(img_w, x1 + pad_x)
    return cx0, cy0, cx1, cy1


def format_line_markdown(line: LineOcrResult) -> str:
    """Formats a recognized line for Markdown output using the <small> yig chung convention."""
    txt = line.text.strip()
    if not txt:
        return ""
    if line.role == "mchan_bu":
        return f'<small class="mchan">{txt}</small>'
    if line.role == "yig_chung":
        return f"<small>{txt}</small>"
    return txt
