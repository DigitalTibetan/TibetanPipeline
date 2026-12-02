"""Stage 3 CLI (`tibetan-ocr`) for author-agnostic woodblock and pecha OCR."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import tomllib
from typing import Any

import pymupdf

from .backends import create_backend
from .backends.base import LineOcrResult, PageOcrResult
from .layout import extract_pecha_margins, format_line_markdown, split_multiup_bands
from .pagexml import write_page_xml
from .raster import classify_page, get_pdf_median_aspect_ratio, render_pdf_page


def _resolve_cfg_path(base: Path, value: str | None) -> Path | None:
    if not value:
        return None
    p = Path(value).expanduser()
    return (p if p.is_absolute() else (base / p)).resolve()


def _parse_pages_spec(spec: str | None, total_pages: int) -> list[int]:
    if not spec:
        return list(range(total_pages))
    pages: set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            lo_s, hi_s = part.split("-", 1)
            lo = max(0, int(lo_s.strip()))
            hi = min(total_pages - 1, int(hi_s.strip()))
            for p in range(lo, hi + 1):
                pages.add(p)
        else:
            p = int(part)
            if 0 <= p < total_pages:
                pages.add(p)
    return sorted(pages)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def _find_volume_pdfs(woodblock_dir: Path, volume_filter: str | None, volume_pattern: str) -> list[Path]:
    pdfs = sorted(woodblock_dir.glob("*.pdf"))
    if not volume_filter:
        return pdfs
    vol_clean = volume_filter.strip()
    if vol_clean.isdigit():
        vol_num = str(int(vol_clean))
        glob_pat = volume_pattern.replace("{num}", vol_num)
        matched = sorted(woodblock_dir.glob(glob_pat))
        if matched:
            return [p for p in matched if p.suffix.lower() == ".pdf"]
        regex = re.compile(rf"(?:vol(?:ume)?\s*0*{re.escape(vol_num)}\b|\b0*{re.escape(vol_num)}\b)", re.IGNORECASE)
        return [p for p in pdfs if regex.search(p.stem)]
    low = vol_clean.lower()
    return [p for p in pdfs if low in p.stem.lower()]


def _serialize_page_result(res: PageOcrResult) -> dict[str, Any]:
    return {
        "backend": res.backend,
        "text": res.text,
        "elapsed_s": res.elapsed_s,
        "peak_vram_mb": res.peak_vram_mb,
        "meta": res.meta,
        "lines": [
            {
                "text": ln.text,
                "bbox": list(ln.bbox) if ln.bbox is not None else None,
                "confidence": ln.confidence,
                "raw_wylie": ln.raw_wylie,
                "role": ln.role,
            }
            for ln in res.lines
        ],
    }


def _deserialize_lines(raw_lines: list[dict[str, Any]]) -> list[LineOcrResult]:
    return [
        LineOcrResult(
            text=item["text"],
            bbox=tuple(item["bbox"]) if item.get("bbox") else None,  # type: ignore[arg-type]
            confidence=item.get("confidence"),
            raw_wylie=item.get("raw_wylie"),
            role=item.get("role", "body"),
        )
        for item in raw_lines
    ]


def _load_existing_pages(pages_jsonl: Path, expected_sha: str) -> dict[tuple[int, int], dict[str, Any]]:
    cached: dict[tuple[int, int], dict[str, Any]] = {}
    if not pages_jsonl.exists():
        return cached
    for raw in pages_jsonl.read_text(encoding="utf-8").splitlines():
        if not raw.strip():
            continue
        rec = json.loads(raw)
        if rec.get("pdf_sha256") and rec["pdf_sha256"] != expected_sha:
            continue
        cached[(int(rec["page_index"]), int(rec.get("band_index", 0)))] = rec
    return cached


def _write_pages_jsonl(pages_jsonl: Path, records_map: dict[tuple[int, int], dict[str, Any]]) -> None:
    ordered = [records_map[k] for k in sorted(records_map.keys())]
    tmp = pages_jsonl.with_suffix(".jsonl.tmp")
    with tmp.open("w", encoding="utf-8") as f:
        for rec in ordered:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    tmp.replace(pages_jsonl)


def _assemble_witness_md(
    pdf_stem: str,
    records_map: dict[tuple[int, int], dict[str, Any]],
    preferred_backend: str,
) -> str:
    parts: list[str] = [f"# {pdf_stem}", ""]
    for key in sorted(records_map.keys()):
        rec = records_map[key]
        ocr = rec.get("ocr", {})
        if not ocr:
            continue
        chosen = preferred_backend if preferred_backend in ocr else next(iter(ocr.keys()))
        data = ocr[chosen]
        if not data.get("text"):
            continue
        p_idx = rec["page_index"]
        b_idx = rec.get("band_index", 0)
        reprint_p = rec.get("margins", {}).get("reprint_page")
        r_str = str(reprint_p) if reprint_p is not None else "?"
        parts.append(f"<!-- witness:{pdf_stem} pdf_page:{p_idx} band:{b_idx} reprint_page:{r_str} backend:{chosen} -->")
        lines = _deserialize_lines(data.get("lines", []))
        if lines:
            for ln in lines:
                formatted = format_line_markdown(ln)
                if formatted:
                    parts.append(formatted)
        else:
            parts.append(data["text"])
        parts.append("")
    return "\n".join(parts)


def process_pdf(
    pdf_path: Path,
    out_dir: Path,
    backend_names: list[str],
    pages_spec: str | None = None,
    dpi: int = 300,
    resume: bool = True,
    backends_cache: dict[str, Any] | None = None,
) -> Path:
    """Runs OCR on a single woodblock/pecha PDF with resumable pages.jsonl caching, PAGE-XML, and witness.md."""
    out_dir.mkdir(parents=True, exist_ok=True)
    pagexml_dir = out_dir / "pagexml"
    pagexml_dir.mkdir(parents=True, exist_ok=True)

    doc = pymupdf.open(pdf_path)
    total_pages = len(doc)
    doc.close()

    pdf_sha = _sha256_file(pdf_path)
    target_pages = _parse_pages_spec(pages_spec, total_pages)
    median_ar = get_pdf_median_aspect_ratio(pdf_path)

    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "pdf": str(pdf_path),
                "pdf_stem": pdf_path.stem,
                "pdf_sha256": pdf_sha,
                "total_pages": total_pages,
                "dpi": dpi,
                "backends": backend_names,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    pages_jsonl = out_dir / "pages.jsonl"
    records_map = _load_existing_pages(pages_jsonl, pdf_sha) if resume else {}

    if backends_cache is None:
        backends_cache = {}
    for name in backend_names:
        if name not in backends_cache:
            backends_cache[name] = create_backend(name)

    for page_idx in target_pages:
        img = render_pdf_page(pdf_path, page_idx, dpi=dpi)
        cls = classify_page(img, volume_median_ar=median_ar)

        if cls.kind in ("blank_verso", "cover_or_colophon"):
            key = (page_idx, 0)
            if key not in records_map or not resume:
                records_map[key] = {
                    "pdf_sha256": pdf_sha,
                    "page_index": page_idx,
                    "band_index": 0,
                    "band_bbox": [0, 0, cls.width, cls.height],
                    "classification": {
                        "kind": cls.kind,
                        "width": cls.width,
                        "height": cls.height,
                        "aspect_ratio": cls.aspect_ratio,
                        "central_ink_ratio": cls.central_ink_ratio,
                    },
                    "margins": extract_pecha_margins(img) if cls.kind == "blank_verso" and cls.aspect_ratio >= 2.2 else {},
                    "ocr": {},
                }
                _write_pages_jsonl(pages_jsonl, records_map)
            print(f"[{pdf_path.stem} p.{page_idx}] {cls.kind} [skipped]")
            continue

        if cls.kind == "pecha_multiup":
            bands = split_multiup_bands(img)
        else:
            bands = [(0, img, (0, 0, img.width, img.height))]

        for band_idx, band_img, band_bbox in bands:
            key = (page_idx, band_idx)
            rec = records_map.get(key)
            if rec is None or not resume:
                margins = extract_pecha_margins(band_img) if (band_img.width / max(1, band_img.height)) >= 2.2 else {}
                rec = {
                    "pdf_sha256": pdf_sha,
                    "page_index": page_idx,
                    "band_index": band_idx,
                    "band_bbox": list(band_bbox),
                    "classification": {
                        "kind": cls.kind,
                        "width": band_img.width,
                        "height": band_img.height,
                        "aspect_ratio": round(band_img.width / max(1, band_img.height), 3),
                        "central_ink_ratio": cls.central_ink_ratio,
                    },
                    "margins": margins,
                    "ocr": {},
                }
                records_map[key] = rec

            missing_backends = [b for b in backend_names if b not in rec["ocr"]]
            if not missing_backends:
                print(f"[{pdf_path.stem} p.{page_idx} b.{band_idx}] cached ({', '.join(rec['ocr'].keys())})")
                continue

            for b_name in missing_backends:
                res = backends_cache[b_name].recognize_page(band_img)
                rec["ocr"][b_name] = _serialize_page_result(res)

            # Write PAGE-XML preferring yigdzin text when available, attaching bdrc-onnx line boxes if line counts align.
            xml_lines: list[LineOcrResult] = []
            if "yigdzin" in rec["ocr"]:
                y_lines = _deserialize_lines(rec["ocr"]["yigdzin"].get("lines", []))
                if "bdrc-onnx" in rec["ocr"]:
                    o_lines = _deserialize_lines(rec["ocr"]["bdrc-onnx"].get("lines", []))
                    if len(o_lines) == len(y_lines):
                        for yl, ol in zip(y_lines, o_lines):
                            yl.bbox = ol.bbox
                            yl.role = ol.role
                xml_lines = y_lines
            elif "bdrc-onnx" in rec["ocr"]:
                xml_lines = _deserialize_lines(rec["ocr"]["bdrc-onnx"].get("lines", []))

            if xml_lines:
                write_page_xml(
                    pagexml_dir / f"p{page_idx:04d}_b{band_idx}.xml",
                    image_filename=f"{pdf_path.stem}_p{page_idx:04d}_b{band_idx}.png",
                    width=band_img.width,
                    height=band_img.height,
                    lines=xml_lines,
                )

            _write_pages_jsonl(pages_jsonl, records_map)
            summary = " | ".join(
                f"{b}: {rec['ocr'][b]['elapsed_s']:.2f}s ({len(rec['ocr'][b]['lines'])}L)"
                for b in backend_names
                if b in rec["ocr"]
            )
            rp = rec.get("margins", {}).get("reprint_page")
            print(f"[{pdf_path.stem} p.{page_idx} b.{band_idx}] {cls.kind} rp={rp} | {summary}")

    preferred = "yigdzin" if "yigdzin" in backend_names else backend_names[0]
    witness_md = _assemble_witness_md(pdf_path.stem, records_map, preferred_backend=preferred)
    (out_dir / "witness.md").write_text(witness_md, encoding="utf-8")
    return out_dir


def main() -> None:
    parser = argparse.ArgumentParser(description="Stage 3 Tibetan OCR runner for TibetanPipeline.")
    parser.add_argument("--corpus", type=Path, default=None, help="Path to corpus.toml recipe")
    parser.add_argument("--pdf", type=Path, default=None, help="Direct path to woodblock/pecha PDF")
    parser.add_argument("--output-dir", type=Path, default=None, help="Output directory for 03_ocr")
    parser.add_argument("--volume", type=str, default=None, help="Volume number or filter substring (e.g. '14')")
    parser.add_argument("--pages", type=str, default=None, help="0-based page spec (e.g. '438-475' or '11,12')")
    parser.add_argument(
        "--backend",
        type=str,
        default=None,
        choices=["yigdzin", "bdrc-onnx", "both"],
        help="OCR backend(s) to run",
    )
    parser.add_argument("--dpi", type=int, default=None, help="PDF rasterization DPI (default: 300)")
    parser.add_argument("--no-resume", action="store_true", help="Ignore existing pages.jsonl cache")
    args = parser.parse_args()

    cfg: dict[str, Any] = {}
    cfg_dir = Path.cwd()
    if args.corpus:
        corpus_path = args.corpus.resolve()
        cfg_dir = corpus_path.parent
        cfg = tomllib.loads(corpus_path.read_text(encoding="utf-8"))

    paths_sec = cfg.get("paths", {})
    witness_sec = cfg.get("witness", {})
    ocr_sec = cfg.get("ocr", {})

    dpi = args.dpi or int(ocr_sec.get("render_dpi", 300))
    backend_arg = args.backend or ocr_sec.get("primary_backend", "yigdzin")
    backend_names = ["bdrc-onnx", "yigdzin"] if backend_arg == "both" else [backend_arg]

    backends_cache: dict[str, Any] = {}
    if args.pdf:
        pdf_path = args.pdf.expanduser().resolve()
        out_root = args.output_dir.resolve() if args.output_dir else Path("03_ocr").resolve()
        vol_out = out_root / pdf_path.stem
        process_pdf(
            pdf_path,
            vol_out,
            backend_names,
            pages_spec=args.pages,
            dpi=dpi,
            resume=not args.no_resume,
            backends_cache=backends_cache,
        )
        return

    woodblock_dir = _resolve_cfg_path(cfg_dir, paths_sec.get("woodblock_dir"))
    if woodblock_dir is None or not woodblock_dir.exists():
        raise SystemExit("Provide --pdf or a corpus.toml with an existing [paths].woodblock_dir")

    ocr_root = (
        args.output_dir.resolve()
        if args.output_dir
        else _resolve_cfg_path(cfg_dir, paths_sec.get("ocr_dir")) or Path("03_ocr").resolve()
    )
    vol_pattern = witness_sec.get("volume_pattern", "Volume {num} - *")
    pdfs = _find_volume_pdfs(woodblock_dir, args.volume, vol_pattern)
    if not pdfs:
        raise SystemExit(f"No matching PDFs in {woodblock_dir} for --volume={args.volume!r}")

    for pdf_path in pdfs:
        process_pdf(
            pdf_path,
            ocr_root / pdf_path.stem,
            backend_names,
            pages_spec=args.pages,
            dpi=dpi,
            resume=not args.no_resume,
            backends_cache=backends_cache,
        )


if __name__ == "__main__":
    main()
