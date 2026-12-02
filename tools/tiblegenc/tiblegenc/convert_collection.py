"""Converter for legacy Sambhota-encoded Tibetan PDFs to Unicode Markdown.

Extracts embedded Dakini script graphics, deduplicates them by SHA-256 hash,
converts Sambhota Dedris text into Tibetan Unicode using BDRC font tables,
and generates structured Markdown files and an HTML visual catalog.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import dataclasses
import hashlib
import io
import json
import logging
import os
from pathlib import Path
import re
import sys
import tomllib
from typing import Any

from PIL import Image
import pymupdf
from pdfminer.converter import PDFLayoutAnalyzer
from pdfminer.layout import LTContainer, LTText, LTTextBox, LTTextLineHorizontal
from pdfminer.pdfdocument import PDFDocument
from pdfminer.pdfinterp import PDFPageInterpreter, PDFResourceManager
from pdfminer.pdfpage import PDFPage
from pdfminer.pdfparser import PDFParser

from tiblegenc import (
    DuffedTextConverter,
    build_font_hash_index_from_csv,
    build_glyph_lookup_tables,
    get_glyph_db_path,
    identify_pdf_fonts_from_db,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


@dataclasses.dataclass
class ImageRect:
    hash_id: str
    x0: float
    y0: float
    x1: float
    y1: float
    band_idx: int = 0


@dataclasses.dataclass
class PageBandLayout:
    is_a3_3up: bool
    page_height: float
    cut1: float
    cut2: float
    margin_nums: list[int | None]


@dataclasses.dataclass
class DocTask:
    pdf_path: Path
    rel_doc_path: Path
    volume_name: str
    doc_name: str


@dataclasses.dataclass
class TaskResult:
    rel_doc_path: str
    volume_name: str
    doc_name: str
    success: bool
    char_count: int
    image_count: int
    error_message: str | None = None
    occurrences: list[dict[str, Any]] = dataclasses.field(default_factory=list)


def detect_pecha_frames(page: pymupdf.Page) -> list[tuple[float, float]]:
    """Detects outer vertical intervals [y_top, y_bot] of pecha table frames on an A3 page."""
    intervals: list[tuple[float, float, float, float]] = []
    for dr in page.get_drawings():
        r = dr["rect"]
        # Ignore full-page clipping/background rects if present
        if r.height > 300:
            continue
        intervals.append((r.y0, r.y1, r.x0, r.x1))

    if not intervals:
        return []

    intervals.sort(key=lambda t: t[0])
    merged: list[list[float]] = []
    for y0, y1, x0, x1 in intervals:
        # Inside a Word pecha table, row border strokes touch with ~0pt gap and
        # double borders are ~1.4pt apart; distinct pecha frames are >= 20pt apart.
        if not merged or y0 > merged[-1][1] + 5.0:
            merged.append([y0, y1, x0, x1])
        else:
            merged[-1][1] = max(merged[-1][1], y1)
            merged[-1][2] = min(merged[-1][2], x0)
            merged[-1][3] = max(merged[-1][3], x1)

    return [
        (round(a, 1), round(b, 1))
        for a, b, x0, x1 in merged
        if (x1 - x0) > 300 and (b - a) > 60
    ]


def compute_band_cuts(frames: list[tuple[float, float]]) -> tuple[float, float]:
    """Computes (cut1, cut2) in PyMuPDF top-down y separating canonical bands 0, 1, 2."""
    default_cut1, default_cut2 = 334.0, 575.0
    if len(frames) == 3:
        return (frames[0][1] + frames[1][0]) / 2.0, (frames[1][1] + frames[2][0]) / 2.0
    if len(frames) == 2:
        c0 = (frames[0][0] + frames[0][1]) / 2.0
        c1 = (frames[1][0] + frames[1][1]) / 2.0
        if c1 - c0 > 360.0:
            # Frames occupy slots 0 and 2 (middle slot empty)
            mid = (c0 + c1) / 2.0
            return (c0 + mid) / 2.0, (mid + c1) / 2.0
        if (c0 + c1) / 2.0 < 450.0:
            # Frames occupy slots 0 and 1
            return (frames[0][1] + frames[1][0]) / 2.0, frames[1][1] + 40.0
        # Frames occupy slots 1 and 2
        return frames[0][0] - 40.0, (frames[0][1] + frames[1][0]) / 2.0
    if len(frames) == 1:
        y0, y1 = frames[0]
        c = (y0 + y1) / 2.0
        if c < 334.0:
            return max(y1 + 30.0, 334.0), 575.0
        if c < 575.0:
            return min(y0 - 30.0, 334.0), max(y1 + 30.0, 575.0)
        return 334.0, min(y0 - 30.0, 575.0)
    return default_cut1, default_cut2


def _parse_margin_num(texts: list[str]) -> int | None:
    joined = " ".join(texts)
    m = re.search(r"\d+(?:\s+\d+)*", joined)
    return int(re.sub(r"\s+", "", m.group(0))) if m else None


def analyze_page_layout(page: pymupdf.Page) -> PageBandLayout:
    """Analyzes a PDF page to determine 3-up band cutpoints and right-margin folio numbers."""
    page_w = page.rect.width
    page_h = page.rect.height
    if page_w < 1000.0:
        return PageBandLayout(
            is_a3_3up=False,
            page_height=page_h,
            cut1=page_h,
            cut2=page_h,
            margin_nums=[None],
        )

    frames = detect_pecha_frames(page)
    cut1, cut2 = compute_band_cuts(frames)

    band_rm: list[list[str]] = [[], [], []]
    raw_dict = page.get_text("rawdict")
    for block in raw_dict.get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            dx, dy = line["dir"]
            if abs(dx) > abs(dy):
                continue
            x0, y0, x1, y1 = line["bbox"]
            if x0 <= page_w * 0.8:
                continue
            txt = "".join(
                "".join(c["c"] for c in span["chars"]) for span in line["spans"]
            ).strip()
            if not txt:
                continue
            ym = (y0 + y1) / 2.0
            bi = 0 if ym < cut1 else (1 if ym < cut2 else 2)
            band_rm[bi].append(txt)

    return PageBandLayout(
        is_a3_3up=True,
        page_height=page_h,
        cut1=cut1,
        cut2=cut2,
        margin_nums=[_parse_margin_num(t) for t in band_rm],
    )


def _clean_text(raw_text: str) -> str:
    cleaned = re.sub(r"[ \t]+", " ", raw_text)
    cleaned = re.sub(r" ?\n ?", "\n", cleaned)
    return re.sub(r"\n{3,}", "\n\n", cleaned).strip()


def reorder_a3_strips(
    page_layouts: list[PageBandLayout],
    page_band_texts: list[list[str]],
) -> list[tuple[int, int, str]]:
    """De-imposes A3 3-up duplex sheets into true reading order.

    Each physical A3 duplex sheet (PDF pages 2k and 2k+1) carries 3 folios:
      Front (page 2k):   band 0 = folio 3k+1 a, band 1 = folio 3k+2 a, band 2 = folio 3k+3 a
      Back  (page 2k+1): band 0 = folio 3k+3 b, band 1 = folio 3k+2 b, band 2 = folio 3k+1 b
    Therefore the canonical reading order for a sheet is:
      (front, 0), (back, 2), (front, 1), (back, 1), (front, 2), (back, 0).

    If every populated slot in a sheet carries a distinct right-margin folio number
    (or all slots after an unnumbered title leaf on sheet 0 slot 0 do) and the
    canonical order is non-monotonic (e.g. an original typesetter swap between two
    strips on the same sheet), sorts those numbered slots by margin number.
    """
    ordered: list[tuple[int, int, str]] = []
    n_pages = len(page_layouts)

    for s in range(0, n_pages, 2):
        front = s
        back = s + 1 if s + 1 < n_pages else None
        canonical: list[tuple[int, int]] = [(front, 0)]
        if back is not None:
            canonical.append((back, 2))
        canonical.append((front, 1))
        if back is not None:
            canonical.append((back, 1))
        canonical.append((front, 2))
        if back is not None:
            canonical.append((back, 0))

        sheet_entries: list[tuple[int, int, str, int | None]] = []
        for pno, bi in canonical:
            if pno < len(page_band_texts) and bi < len(page_band_texts[pno]):
                txt = page_band_texts[pno][bi]
                mnum = page_layouts[pno].margin_nums[bi] if bi < len(page_layouts[pno].margin_nums) else None
                if txt:
                    sheet_entries.append((pno, bi, txt, mnum))

        if len(sheet_entries) >= 2:
            # Check for within-sheet margin-number swap (e.g. 18 - Tsha/[42].pdf)
            prefix: list[tuple[int, int, str, int | None]] = []
            sortable = sheet_entries
            if s == 0 and sheet_entries[0][0] == 0 and sheet_entries[0][1] == 0 and sheet_entries[0][3] is None:
                prefix = [sheet_entries[0]]
                sortable = sheet_entries[1:]

            nums = [e[3] for e in sortable]
            if all(n is not None for n in nums) and len(set(nums)) == len(nums):
                int_nums = [int(n) for n in nums if n is not None]
                if max(int_nums) - min(int_nums) <= 6 and any(
                    int_nums[i + 1] < int_nums[i] for i in range(len(int_nums) - 1)
                ):
                    sortable = sorted(sortable, key=lambda e: int(e[3]))  # type: ignore[arg-type]
                    sheet_entries = prefix + sortable

        for pno, bi, txt, _ in sheet_entries:
            ordered.append((pno, bi, txt))

    return ordered


class ImageAwareTextConverter(DuffedTextConverter):
    """PDF layout-to-text converter with per-band capture and inline Dakini image anchors."""

    def __init__(
        self,
        rsrcmgr: PDFResourceManager,
        outfp: io.StringIO,
        stats: dict[str, Any],
        page_images: dict[int, list[ImageRect]],
        page_layouts: list[PageBandLayout],
        rel_img_prefix: str,
        *args: Any,
        **kwargs: Any,
    ) -> None:
        super().__init__(rsrcmgr, outfp, stats, *args, **kwargs)
        self.page_images = page_images
        self.page_layouts = page_layouts
        self.rel_img_prefix = rel_img_prefix
        self.current_page_idx = 0
        self.page_band_texts: list[list[str]] = []

    def receive_layout(self, ltpage: Any) -> None:
        pno = self.current_page_idx
        self.current_page_idx += 1
        layout = self.page_layouts[pno]
        p_imgs = list(self.page_images.get(pno, []))

        if not layout.is_a3_3up:
            orig_outfp = self.outfp
            buf = io.StringIO()
            self.outfp = buf

            def render_single(item: Any, linenumref: dict[str, int]) -> None:
                if isinstance(item, LTTextLineHorizontal):
                    remaining: list[ImageRect] = []
                    for img in p_imgs:
                        if img.y0 >= item.y0 - 15:
                            self.write_text(f"\n\n![dakini]({self.rel_img_prefix}/dakini_{img.hash_id}.png)\n\n")
                        else:
                            remaining.append(img)
                    p_imgs.clear()
                    p_imgs.extend(remaining)
                    for child in item:
                        render_single(child, linenumref)
                elif isinstance(item, LTContainer):
                    for child in item:
                        render_single(child, linenumref)
                elif isinstance(item, LTText):
                    self.convert_item(item, ltpage)

                if isinstance(item, LTTextBox):
                    self.write_text("\n")
                    linenumref["linenum"] += 1

            render_single(ltpage, {"linenum": 1})
            for img in p_imgs:
                self.write_text(f"\n\n![dakini]({self.rel_img_prefix}/dakini_{img.hash_id}.png)\n\n")

            self.outfp = orig_outfp
            self.page_band_texts.append([_clean_text(buf.getvalue())])
            return

        # A3 3-up page: route each horizontal text line and image into band 0, 1, or 2
        orig_outfp = self.outfp
        band_bufs = [io.StringIO(), io.StringIO(), io.StringIO()]
        band_imgs: list[list[ImageRect]] = [[], [], []]
        for img in p_imgs:
            bi = max(0, min(2, img.band_idx))
            band_imgs[bi].append(img)

        page_h = layout.page_height
        cut1 = layout.cut1
        cut2 = layout.cut2
        last_box_for_band: list[int | None] = [None, None, None]

        def render_a3(item: Any, cur_box_id: int | None) -> None:
            if isinstance(item, LTTextBox):
                cur_box_id = id(item)
            if isinstance(item, LTTextLineHorizontal):
                mu_ym = page_h - (item.y0 + item.y1) / 2.0
                bi = 0 if mu_ym < cut1 else (1 if mu_ym < cut2 else 2)
                self.outfp = band_bufs[bi]

                # Preserve paragraph separation between distinct LTTextBoxes within the same band
                if (
                    cur_box_id is not None
                    and last_box_for_band[bi] is not None
                    and last_box_for_band[bi] != cur_box_id
                    and band_bufs[bi].tell() > 0
                ):
                    self.write_text("\n")
                last_box_for_band[bi] = cur_box_id

                remaining: list[ImageRect] = []
                for img in band_imgs[bi]:
                    if img.y0 >= item.y0 - 15:
                        self.write_text(f"\n\n![dakini]({self.rel_img_prefix}/dakini_{img.hash_id}.png)\n\n")
                    else:
                        remaining.append(img)
                band_imgs[bi].clear()
                band_imgs[bi].extend(remaining)

                for child in item:
                    render_a3(child, cur_box_id)
            elif isinstance(item, LTContainer):
                for child in item:
                    render_a3(child, cur_box_id)
            elif isinstance(item, LTText):
                self.convert_item(item, ltpage)

        render_a3(ltpage, None)

        # Emit any remaining images below all text lines in each band
        for bi in range(3):
            if band_imgs[bi]:
                self.outfp = band_bufs[bi]
                for img in band_imgs[bi]:
                    self.write_text(f"\n\n![dakini]({self.rel_img_prefix}/dakini_{img.hash_id}.png)\n\n")

        self.outfp = orig_outfp
        self.page_band_texts.append([_clean_text(b.getvalue()) for b in band_bufs])


def extract_layout_and_images(
    doc_mu: pymupdf.Document,
    images_dir: Path,
) -> tuple[list[PageBandLayout], dict[int, list[ImageRect]], list[dict[str, Any]]]:
    """Analyzes page layouts, extracts all embedded images as PNGs, and maps them to bands."""
    page_layouts: list[PageBandLayout] = []
    page_images: dict[int, list[ImageRect]] = {}
    occurrences: list[dict[str, Any]] = []

    for pno in range(len(doc_mu)):
        page = doc_mu[pno]
        layout = analyze_page_layout(page)
        page_layouts.append(layout)
        page_h = page.rect.height
        imgs: list[ImageRect] = []

        for img_tuple in page.get_images():
            xref = img_tuple[0]
            try:
                base_img = doc_mu.extract_image(xref)
                raw_bytes = base_img["image"]
                h = hashlib.sha256(raw_bytes).hexdigest()[:12]
                out_path = images_dir / f"dakini_{h}.png"

                if not out_path.exists():
                    # Save cleanly using PIL to normalize formats to standard PNG
                    with io.BytesIO(raw_bytes) as bio:
                        with Image.open(bio) as im:
                            im.save(out_path, format="PNG")

                rects = page.get_image_rects(xref)
                for r in rects:
                    pm_y0 = page_h - r.y1
                    pm_y1 = page_h - r.y0
                    pm_x0 = r.x0
                    pm_x1 = r.x1
                    mu_ym = (r.y0 + r.y1) / 2.0
                    if layout.is_a3_3up:
                        bi = 0 if mu_ym < layout.cut1 else (1 if mu_ym < layout.cut2 else 2)
                    else:
                        bi = 0
                    img_rect = ImageRect(
                        hash_id=h, x0=pm_x0, y0=pm_y0, x1=pm_x1, y1=pm_y1, band_idx=bi
                    )
                    imgs.append(img_rect)
                    occurrences.append({
                        "hash_id": h,
                        "page": pno + 1,
                        "pdf_page": pno + 1,
                        "band": bi,
                        "width": base_img.get("width", 0),
                        "height": base_img.get("height", 0),
                        "rect": [round(r.x0, 1), round(r.y0, 1), round(r.x1, 1), round(r.y1, 1)],
                    })
            except Exception as ex:
                logging.warning("Failed to extract image xref %s on page %d: %s", xref, pno, ex)

        # Sort images top to bottom (descending y0 in PDF coordinates)
        page_images[pno] = sorted(imgs, key=lambda i: -i.y0)

    return page_layouts, page_images, occurrences


_worker_glyph_index: dict[str, Any] | None = None
_worker_glyph_lookup: tuple[dict[str, Any], dict[str, Any]] | None = None


def init_worker(glyph_db_path: str) -> None:
    """Initializes per-worker font tables once to avoid redundant CSV parsing."""
    global _worker_glyph_index, _worker_glyph_lookup
    _worker_glyph_index = build_font_hash_index_from_csv(glyph_db_path)
    _worker_glyph_lookup = build_glyph_lookup_tables(glyph_db_path)


def convert_single_doc(
    task: DocTask,
    output_base_dir: Path,
) -> TaskResult:
    """Processes a single PDF document to Unicode Markdown."""
    global _worker_glyph_index, _worker_glyph_lookup
    images_dir = output_base_dir / "images"
    texts_dir = output_base_dir / "texts"
    out_md_path = texts_dir / task.rel_doc_path.with_suffix(".md")
    out_md_path.parent.mkdir(parents=True, exist_ok=True)

    # Relative path from Markdown file inside texts/ to images dir
    depth = len(task.rel_doc_path.parts)
    rel_img_prefix = "../" * depth + "images"

    try:
        # 1. Analyze A3 3-up layout and extract embedded images using PyMuPDF
        with pymupdf.open(task.pdf_path) as doc_mu:
            page_layouts, page_images, occurrences = extract_layout_and_images(doc_mu, images_dir)

        # 2. Convert text using pdfminer + pytiblegenc
        stats: dict[str, Any] = {
            "unhandled_fonts": {},
            "handled_fonts": {},
            "unknown_characters": {},
            "error_characters": 0,
            "diffs_with_utfc": {},
            "nb_non_horizontal_removed": 0,
        }

        output_io = io.StringIO()
        with open(task.pdf_path, "rb") as in_file:
            parser = PDFParser(in_file)
            doc_pm = PDFDocument(parser)
            font_normalization = identify_pdf_fonts_from_db(doc_pm, _worker_glyph_index)

            rsrcmgr = PDFResourceManager()
            device = ImageAwareTextConverter(
                rsrcmgr,
                output_io,
                stats,
                page_images=page_images,
                page_layouts=page_layouts,
                rel_img_prefix=rel_img_prefix,
                font_normalization=font_normalization,
                glyph_lookup=_worker_glyph_lookup,
                pbs="\n\n-- Page {} --\n\n",
            )
            interpreter = PDFPageInterpreter(rsrcmgr, device)
            for page in PDFPage.create_pages(doc_pm):
                interpreter.process_page(page)

        # 3. Assemble strips in true reading order (de-imposing A3 3-up duplex sheets)
        if page_layouts and page_layouts[0].is_a3_3up:
            ordered_strips = reorder_a3_strips(page_layouts, device.page_band_texts)
            cleaned = "\n\n".join(txt for _, _, txt in ordered_strips if txt)
            slot_to_logical_page = {
                (pno, bi): idx + 1 for idx, (pno, bi, _) in enumerate(ordered_strips)
            }
        else:
            cleaned = "\n\n".join(
                txt for bands in device.page_band_texts for txt in bands if txt
            )
            slot_to_logical_page = {}

        # Write output markdown
        doc_header = f"# {task.doc_name}\n\n**Volume:** {task.volume_name}\n\n---\n\n"
        final_content = doc_header + cleaned + "\n"
        out_md_path.write_text(final_content, encoding="utf-8")

        # Enrich occurrences with document location and reading-order page index
        for occ in occurrences:
            occ["volume"] = task.volume_name
            occ["file"] = str(task.rel_doc_path.with_suffix(".md"))
            slot_key = (occ["pdf_page"] - 1, occ["band"])
            if slot_key in slot_to_logical_page:
                occ["page"] = slot_to_logical_page[slot_key]

        return TaskResult(
            rel_doc_path=str(task.rel_doc_path),
            volume_name=task.volume_name,
            doc_name=task.doc_name,
            success=True,
            char_count=len(cleaned),
            image_count=len(occurrences),
            occurrences=occurrences,
        )

    except Exception as ex:
        logging.exception("Failed to convert %s: %s", task.pdf_path, ex)
        return TaskResult(
            rel_doc_path=str(task.rel_doc_path),
            volume_name=task.volume_name,
            doc_name=task.doc_name,
            success=False,
            char_count=0,
            image_count=0,
            error_message=str(ex),
        )


def build_doc_tasks(
    pdf_base: Path,
    doc_base: Path,
) -> list[DocTask]:
    """Maps PDF directories (仁孜降措X-END) to canonical volume names (01 - Ka, etc.)."""
    # Scan canonical DOC folders
    doc_dirs = sorted([
        d for d in (doc_base / "2006-10-23").iterdir()
        if d.is_dir()
    ], key=lambda d: _extract_dir_num(d.name))

    pdf_dirs = sorted([
        d for d in (pdf_base / "2006-10-23").iterdir()
        if d.is_dir()
    ], key=lambda d: _extract_dir_num(d.name))

    # Map volume number to canonical volume name
    num_to_canon: dict[int, str] = {}
    for d in doc_dirs:
        num = _extract_dir_num(d.name)
        if num is not None:
            num_to_canon[num] = d.name

    tasks: list[DocTask] = []

    # Map files in volume directories
    for pdir in pdf_dirs:
        num = _extract_dir_num(pdir.name)
        canon_vol = num_to_canon.get(num, pdir.name) if num is not None else pdir.name

        for pdf_path in sorted(pdir.glob("*.pdf")):
            doc_name = pdf_path.stem
            rel_path = Path(canon_vol) / f"{doc_name}.md"
            tasks.append(
                DocTask(
                    pdf_path=pdf_path,
                    rel_doc_path=rel_path,
                    volume_name=canon_vol,
                    doc_name=doc_name,
                )
            )

    # Check root PDF files (like 111.pdf)
    for root_pdf in sorted((pdf_base / "2006-10-23").glob("*.pdf")):
        doc_name = root_pdf.stem
        rel_path = Path(f"{doc_name}.md")
        tasks.append(
            DocTask(
                pdf_path=root_pdf,
                rel_doc_path=rel_path,
                volume_name="Root",
                doc_name=doc_name,
            )
        )

    return tasks


def _extract_dir_num(name: str) -> int | None:
    match = re.search(r"(\d+)", name)
    return int(match.group(1)) if match else None


def generate_html_catalog(
    catalog_data: dict[str, Any],
    output_file: Path,
) -> None:
    """Generates a responsive static HTML visual catalog of all unique Dakini ciphers."""
    json_data = json.dumps(catalog_data, ensure_ascii=False)

    html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>Lerab Lingpa - Dakini Script & Cipher Catalog</title>
<style>
:root {{
  --bg-primary: #12141a;
  --bg-card: #1b1e27;
  --bg-card-hover: #242834;
  --text-primary: #e6e8ee;
  --text-secondary: #9aa1b2;
  --accent: #4f8cff;
  --accent-light: #70a3ff;
  --border: #2c3242;
  --badge-bg: #293145;
}}
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
body {{
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Noto Sans Tibetan", sans-serif;
  background-color: var(--bg-primary);
  color: var(--text-primary);
  padding: 2rem 1rem;
  line-height: 1.5;
}}
header {{
  max-width: 1200px;
  margin: 0 auto 2rem auto;
  text-align: center;
}}
h1 {{
  font-size: 2rem;
  margin-bottom: 0.5rem;
  color: #fff;
}}
p.subtitle {{
  color: var(--text-secondary);
  font-size: 1rem;
  margin-bottom: 1.5rem;
}}
.stats-bar {{
  display: flex;
  justify-content: center;
  gap: 2rem;
  margin-bottom: 2rem;
  flex-wrap: wrap;
}}
.stat-box {{
  background: var(--bg-card);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 0.75rem 1.5rem;
  text-align: center;
}}
.stat-number {{
  font-size: 1.5rem;
  font-weight: bold;
  color: var(--accent-light);
}}
.stat-label {{
  font-size: 0.85rem;
  color: var(--text-secondary);
}}
.controls {{
  max-width: 1200px;
  margin: 0 auto 1.5rem auto;
  display: flex;
  gap: 1rem;
  flex-wrap: wrap;
}}
.search-input {{
  flex: 1;
  min-width: 250px;
  padding: 0.75rem 1rem;
  background: var(--bg-card);
  border: 1px solid var(--border);
  border-radius: 8px;
  color: #fff;
  font-size: 0.95rem;
}}
.search-input:focus {{
  outline: none;
  border-color: var(--accent);
}}
.grid {{
  max-width: 1200px;
  margin: 0 auto;
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 1.25rem;
}}
.card {{
  background: var(--bg-card);
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 1.25rem;
  display: flex;
  flex-direction: column;
  transition: transform 0.15s ease, background 0.15s ease;
}}
.card:hover {{
  transform: translateY(-2px);
  background: var(--bg-card-hover);
}}
.image-container {{
  background: #ffffff;
  border-radius: 6px;
  padding: 1rem;
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 110px;
  margin-bottom: 1rem;
}}
.image-container img {{
  max-width: 100%;
  max-height: 90px;
  object-fit: contain;
}}
.card-header {{
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  margin-bottom: 0.5rem;
}}
.cipher-id {{
  font-family: monospace;
  font-size: 0.9rem;
  color: var(--accent-light);
  font-weight: 600;
}}
.cipher-badge {{
  background: var(--badge-bg);
  padding: 0.2rem 0.6rem;
  border-radius: 12px;
  font-size: 0.8rem;
  color: #d1d5db;
}}
.cipher-dims {{
  font-size: 0.8rem;
  color: var(--text-secondary);
  margin-bottom: 0.75rem;
}}
.occ-btn {{
  background: transparent;
  border: 1px solid var(--border);
  color: var(--text-primary);
  padding: 0.4rem 0.75rem;
  border-radius: 6px;
  font-size: 0.85rem;
  cursor: pointer;
  margin-top: auto;
  transition: background 0.15s ease;
}}
.occ-btn:hover {{
  background: var(--badge-bg);
  border-color: var(--accent);
}}
.occ-list {{
  display: none;
  margin-top: 0.75rem;
  padding-top: 0.75rem;
  border-top: 1px solid var(--border);
  font-size: 0.8rem;
  max-height: 180px;
  overflow-y: auto;
}}
.occ-item {{
  padding: 0.25rem 0;
  display: flex;
  justify-content: space-between;
  gap: 0.5rem;
}}
.occ-link {{
  color: var(--accent-light);
  text-decoration: none;
  text-overflow: ellipsis;
  overflow: hidden;
  white-space: nowrap;
}}
.occ-link:hover {{ text-decoration: underline; }}
.occ-page {{ color: var(--text-secondary); }}
</style>
</head>
<body>
<header>
  <h1>Lerab Lingpa Collected Works</h1>
  <p class="subtitle">Dakini Script (མཁའ་འགྲོའི་བརྡ་རིས) & Terma Cipher Catalog</p>
  <div class="stats-bar">
    <div class="stat-box">
      <div class="stat-number" id="total-unique">0</div>
      <div class="stat-label">Unique Symbols</div>
    </div>
    <div class="stat-box">
      <div class="stat-number" id="total-occurrences">0</div>
      <div class="stat-label">Total Occurrences</div>
    </div>
    <div class="stat-box">
      <div class="stat-number" id="total-texts">0</div>
      <div class="stat-label">Texts with Graphics</div>
    </div>
  </div>
</header>
<div class="controls">
  <input type="text" id="search" class="search-input" placeholder="Search by cipher ID, volume name, or text..."/>
</div>
<div class="grid" id="catalog-grid"></div>

<script>
const data = {json_data};
const ciphers = Object.values(data).sort((a, b) => b.occurrences.length - a.occurrences.length);

let totalOccurrences = 0;
const textSet = new Set();
for (const c of ciphers) {{
  totalOccurrences += c.occurrences.length;
  for (const occ of c.occurrences) textSet.add(occ.file);
}}

document.getElementById("total-unique").textContent = ciphers.length.toLocaleString();
document.getElementById("total-occurrences").textContent = totalOccurrences.toLocaleString();
document.getElementById("total-texts").textContent = textSet.size.toLocaleString();

const grid = document.getElementById("catalog-grid");

function renderCards(filterText = "") {{
  grid.innerHTML = "";
  const query = filterText.toLowerCase();
  
  for (const c of ciphers) {{
    const matchesId = c.hash_id.toLowerCase().includes(query);
    const matchesOcc = c.occurrences.some(o => o.file.toLowerCase().includes(query) || o.volume.toLowerCase().includes(query));
    if (query && !matchesId && !matchesOcc) continue;

    const card = document.createElement("div");
    card.className = "card";
    
    const occHtml = c.occurrences.map(o => `
      <div class="occ-item">
        <a class="occ-link" href="../texts/${{o.file}}" target="_blank" title="${{o.file}}">${{o.file}}</a>
        <span class="occ-page">p. ${{o.page}}</span>
      </div>
    `).join("");

    card.innerHTML = `
      <div class="image-container">
        <img src="../${{c.image_file}}" alt="Cipher ${{c.hash_id}}" loading="lazy"/>
      </div>
      <div class="card-header">
        <span class="cipher-id">dakini_${{c.hash_id}}</span>
        <span class="cipher-badge">${{c.occurrences.length}} ${{c.occurrences.length === 1 ? 'use' : 'uses'}}</span>
      </div>
      <div class="cipher-dims">Size: ${{c.width}} × ${{c.height}} px</div>
      <button class="occ-btn" onclick="toggleOcc(this)">View Occurrences (${{c.occurrences.length}})</button>
      <div class="occ-list">${{occHtml}}</div>
    `;
    grid.appendChild(card);
  }}
}}

window.toggleOcc = function(btn) {{
  const list = btn.nextElementSibling;
  if (list.style.display === "block") {{
    list.style.display = "none";
    btn.textContent = btn.textContent.replace("Hide", "View");
  }} else {{
    list.style.display = "block";
    btn.textContent = btn.textContent.replace("View", "Hide");
  }}
}};

document.getElementById("search").addEventListener("input", (e) => {{
  renderCards(e.target.value);
}});

renderCards();
</script>
</body>
</html>
"""
    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(html_content, encoding="utf-8")


def _resolve_cfg_path(base: Path, value: str | None) -> Path | None:
    if not value:
        return None
    p = Path(value)
    return (p if p.is_absolute() else (base / p)).resolve()


def main() -> None:
    parser = argparse.ArgumentParser(description="Convert legacy Tibetan PDF/DOC collection to Unicode Markdown")
    parser.add_argument("--corpus", type=Path, default=None, help="Path to corpus.toml recipe file")
    parser.add_argument("--pdf-dir", type=Path, default=None, help="Directory of legacy PDFs")
    parser.add_argument("--doc-dir", type=Path, default=None, help="Directory of DOC/WP fallback sources")
    parser.add_argument("--output-dir", type=Path, default=None, help="Output directory for converted markdown, images, and catalog")
    parser.add_argument("--volume", type=str, default=None, help="Optional specific volume number or name to convert (e.g. '01' or 'Ka')")
    parser.add_argument("--workers", type=int, default=os.cpu_count() or 4)
    args = parser.parse_args()

    cfg: dict[str, Any] = {}
    cfg_dir = Path.cwd()
    if args.corpus:
        corpus_toml = args.corpus.resolve()
        cfg_dir = corpus_toml.parent
        with open(corpus_toml, "rb") as f:
            cfg = tomllib.load(f)
    paths_sec = cfg.get("paths", {})

    pdf_base = (
        args.pdf_dir.resolve()
        if args.pdf_dir
        else _resolve_cfg_path(cfg_dir, paths_sec.get("pdf_dir")) or Path("pdf_digital").resolve()
    )
    doc_base = (
        args.doc_dir.resolve()
        if args.doc_dir
        else _resolve_cfg_path(cfg_dir, paths_sec.get("doc_dir")) or Path("doc_sources").resolve()
    )
    output_dir = (
        args.output_dir.resolve()
        if args.output_dir
        else _resolve_cfg_path(cfg_dir, paths_sec.get("markdown_dir")) or Path("converted_markdown").resolve()
    )

    images_dir = output_dir / "images"
    texts_dir = output_dir / "texts"
    catalog_dir = output_dir / "catalog"
    images_dir.mkdir(parents=True, exist_ok=True)
    texts_dir.mkdir(parents=True, exist_ok=True)
    catalog_dir.mkdir(parents=True, exist_ok=True)

    logging.info("Scanning document tasks...")
    all_tasks = build_doc_tasks(pdf_base, doc_base)
    logging.info("Found %d total document tasks.", len(all_tasks))

    if args.volume:
        vol_filter = args.volume.lower()
        all_tasks = [t for t in all_tasks if vol_filter in t.volume_name.lower()]
        logging.info("Filtered to %d tasks for volume '%s'.", len(all_tasks), args.volume)

    glyph_db = str(get_glyph_db_path())
    logging.info("Using glyph DB at: %s", glyph_db)

    # Process documents in parallel
    catalog_data: dict[str, Any] = {}
    completed = 0
    total = len(all_tasks)
    errors = 0

    logging.info("Starting conversion with %d worker processes...", args.workers)
    with ProcessPoolExecutor(
        max_workers=args.workers,
        initializer=init_worker,
        initargs=(glyph_db,),
    ) as executor:
        futures = {
            executor.submit(convert_single_doc, task, output_dir): task
            for task in all_tasks
        }

        for future in as_completed(futures):
            res: TaskResult = future.result()
            completed += 1
            if res.success:
                for occ in res.occurrences:
                    hid = occ["hash_id"]
                    if hid not in catalog_data:
                        catalog_data[hid] = {
                            "hash_id": hid,
                            "image_file": f"images/dakini_{hid}.png",
                            "width": occ["width"],
                            "height": occ["height"],
                            "occurrences": [],
                        }
                    catalog_data[hid]["occurrences"].append({
                        "file": occ["file"],
                        "volume": occ["volume"],
                        "page": occ["page"],
                        "pdf_page": occ["pdf_page"],
                        "band": occ["band"],
                        "rect": occ["rect"],
                    })
                if completed % 25 == 0 or completed == total:
                    logging.info("Progress: %d/%d documents converted (%.1f%%)", completed, total, (completed / total) * 100)
            else:
                errors += 1
                logging.error("Failed doc %s: %s", res.rel_doc_path, res.error_message)

    logging.info("Conversion finished: %d succeeded, %d failed.", total - errors, errors)

    # Sort catalog entries and occurrences deterministically
    for entry in catalog_data.values():
        entry["occurrences"].sort(key=lambda o: (o["volume"], o["file"], o["page"], o["rect"]))
    catalog_data = dict(sorted(catalog_data.items()))

    # Save structured catalog JSON
    catalog_json_path = output_dir / "dakini_catalog.json"
    catalog_json_path.write_text(json.dumps(catalog_data, indent=2, ensure_ascii=False), encoding="utf-8")
    logging.info("Saved catalog JSON to: %s", catalog_json_path)

    # Generate visual HTML catalog
    catalog_html_path = output_dir / "catalog" / "index.html"
    generate_html_catalog(catalog_data, catalog_html_path)
    logging.info("Saved visual catalog HTML to: %s", catalog_html_path)


if __name__ == "__main__":
    main()
