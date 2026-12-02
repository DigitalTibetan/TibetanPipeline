"""Author-agnostic Phase 0 OCR benchmark & comparison CLI."""

from __future__ import annotations

import argparse
import json
import re
import statistics
from pathlib import Path
from typing import Any

from rapidfuzz.distance import Levenshtein

from .backends import create_backend
from .raster import classify_page, get_pdf_median_aspect_ratio, render_pdf_page

_MD_IMAGE_RE = re.compile(r"!\[[^\]]*\]\([^)]+\)")
_WS_RE = re.compile(r"\s+")
_TIB_PUNCT_SPACE_RE = re.compile(r"[\s\u0f0b\u0f0d\u0f0e\u0f14]+")


def normalize_for_cer(text: str) -> str:
    """Normalizes Tibetan text for CER evaluation (strips Markdown headers/images, folds whitespace & tsheg/shad runs)."""
    cleaned_lines: list[str] = []
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("#") or s.startswith("**Volume") or s == "---":
            continue
        s = _MD_IMAGE_RE.sub("", s)
        if s.strip():
            cleaned_lines.append(s.strip())
    joined = "".join(cleaned_lines)
    # Collapse whitespace and fold tsheg/shad variants for fair architectural comparison.
    joined = _WS_RE.sub("", joined)
    joined = re.sub(r"[\u0f0d\u0f0e]+", "།", joined)
    return joined


def load_reference_corpus(ref_dir: Path) -> list[tuple[str, str, str]]:
    """Loads sorted Markdown reference files as (filename, raw_text, normalized_text)."""
    docs: list[tuple[str, str, str]] = []
    for md_path in sorted(ref_dir.glob("*.md")):
        raw = md_path.read_text(encoding="utf-8")
        norm = normalize_for_cer(raw)
        if norm:
            docs.append((md_path.name, raw, norm))
    return docs


def match_against_reference(
    ocr_text: str,
    ref_docs: list[tuple[str, str, str]],
) -> dict[str, Any] | None:
    """Finds the best-matching window in reference Markdown documents and computes CER."""
    ocr_norm = normalize_for_cer(ocr_text)
    if len(ocr_norm) < 20 or not ref_docs:
        return None

    # Strip leading margin/title prefix if OCR captured folio label at top; probe middle 60% anchor.
    probe_len = min(80, max(24, len(ocr_norm) // 3))
    mid_start = max(0, (len(ocr_norm) - probe_len) // 2)
    probe = ocr_norm[mid_start : mid_start + probe_len]

    best_doc: tuple[str, str, str] | None = None
    best_pos = 0
    best_anchor_dist = 10**9

    for doc in ref_docs:
        _, _, ref_norm = doc
        if len(ref_norm) < probe_len:
            continue
        step = max(8, probe_len // 4)
        for pos in range(0, len(ref_norm) - probe_len + 1, step):
            window = ref_norm[pos : pos + probe_len]
            d = Levenshtein.distance(probe, window)
            if d < best_anchor_dist:
                best_anchor_dist = d
                best_doc = doc
                best_pos = pos

    if best_doc is None:
        return None

    doc_name, _, ref_norm = best_doc
    est_start = max(0, best_pos - mid_start - 40)
    est_end = min(len(ref_norm), est_start + len(ocr_norm) + 80)
    candidate_region = ref_norm[est_start:est_end]

    # Refine start/end locally via edit-distance trimming over candidate sub-slices.
    best_cer = 1.0
    best_slice = candidate_region
    target_len = len(ocr_norm)
    for s_off in range(0, max(1, len(candidate_region) - int(target_len * 0.7)), 12):
        for l_mult in (0.9, 1.0, 1.1):
            e_off = min(len(candidate_region), s_off + int(target_len * l_mult))
            sub = candidate_region[s_off:e_off]
            if not sub:
                continue
            dist = Levenshtein.distance(ocr_norm, sub)
            cer = dist / max(1, len(sub))
            if cer < best_cer:
                best_cer = cer
                best_slice = sub

    return {
        "ref_file": doc_name,
        "cer": round(best_cer, 4),
        "ref_window": best_slice,
        "ocr_norm": ocr_norm,
    }


def extract_sample_disagreements(
    ref_window: str,
    yig_norm: str,
    onnx_norm: str,
    limit: int = 8,
) -> dict[str, list[dict[str, str]]]:
    """Finds concrete discrepancy snippets where yigdzin == bdrc-onnx != typed vs model disagreements."""
    from difflib import SequenceMatcher

    both_agree_vs_typed: list[dict[str, str]] = []
    ocr_disagree: list[dict[str, str]] = []

    if yig_norm and ref_window:
        sm = SequenceMatcher(None, ref_window, yig_norm, autojunk=False)
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                continue
            t_seg = ref_window[i1:i2]
            y_seg = yig_norm[j1:j2]
            if len(t_seg) > 40 or len(y_seg) > 40:
                continue
            ctx_l = ref_window[max(0, i1 - 12) : i1]
            ctx_r = ref_window[i2 : i2 + 12]
            # Check whether that same OCR reading appears in onnx_norm near the context.
            if y_seg and (ctx_l + y_seg + ctx_r) in onnx_norm:
                if len(both_agree_vs_typed) < limit:
                    both_agree_vs_typed.append({"context": f"{ctx_l}[{t_seg} -> {y_seg}]{ctx_r}"})
            elif len(ocr_disagree) < limit and onnx_norm:
                ocr_disagree.append({"typed": t_seg, "yigdzin": y_seg, "ctx": f"{ctx_l}...{ctx_r}"})

    return {
        "both_ocr_agree_vs_typed": both_agree_vs_typed,
        "ocr_disagree": ocr_disagree,
    }


def run_benchmark(
    manifest_path: Path,
    output_dir: Path,
    backend_names: list[str],
    dpi: int = 300,
) -> dict[str, Any]:
    """Runs the Phase 0 benchmark across all sources and pages defined in manifest.json."""
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    output_dir.mkdir(parents=True, exist_ok=True)
    previews_dir = output_dir / "previews"
    previews_dir.mkdir(parents=True, exist_ok=True)

    backends = {name: create_backend(name) for name in backend_names}
    results_path = output_dir / "results.jsonl"

    records: list[dict[str, Any]] = []
    ref_cache: dict[str, list[tuple[str, str, str]]] = {}

    with results_path.open("w", encoding="utf-8") as fout:
        for src in manifest.get("sources", []):
            src_id = src["id"]
            label = src.get("label", src_id)
            pdf_path = Path(src["pdf"]).expanduser().resolve()
            pages = [int(p) for p in src["pages"]]
            ref_dir_raw = src.get("reference_markdown_dir")
            ref_docs: list[tuple[str, str, str]] = []
            if ref_dir_raw:
                ref_dir = Path(ref_dir_raw).expanduser().resolve()
                if str(ref_dir) not in ref_cache:
                    ref_cache[str(ref_dir)] = load_reference_corpus(ref_dir)
                ref_docs = ref_cache[str(ref_dir)]

            median_ar = get_pdf_median_aspect_ratio(pdf_path)

            for page_idx in pages:
                img = render_pdf_page(pdf_path, page_idx, dpi=dpi)
                cls = classify_page(img, volume_median_ar=median_ar)

                preview_img = img.copy()
                preview_img.thumbnail((1400, 1400))
                preview_path = previews_dir / f"{src_id}_p{page_idx:04d}.png"
                preview_img.save(preview_path, optimize=True)

                rec: dict[str, Any] = {
                    "source_id": src_id,
                    "label": label,
                    "pdf": str(pdf_path),
                    "page_index": page_idx,
                    "classification": {
                        "kind": cls.kind,
                        "width": cls.width,
                        "height": cls.height,
                        "aspect_ratio": cls.aspect_ratio,
                        "central_ink_ratio": cls.central_ink_ratio,
                    },
                    "ocr": {},
                }

                if cls.kind not in ("blank_verso", "cover_or_colophon"):
                    for b_name, backend in backends.items():
                        res = backend.recognize_page(img)
                        ref_match = match_against_reference(res.text, ref_docs) if ref_docs else None
                        rec["ocr"][b_name] = {
                            "elapsed_s": res.elapsed_s,
                            "peak_vram_mb": res.peak_vram_mb,
                            "line_count": len(res.lines),
                            "char_count": len(normalize_for_cer(res.text)),
                            "text": res.text,
                            "meta": res.meta,
                            "ref_match": (
                                {
                                    "ref_file": ref_match["ref_file"],
                                    "cer": ref_match["cer"],
                                }
                                if ref_match
                                else None
                            ),
                            "_ref_window": ref_match["ref_window"] if ref_match else None,
                            "_ocr_norm": ref_match["ocr_norm"] if ref_match else normalize_for_cer(res.text),
                        }

                    if "yigdzin" in rec["ocr"] and "bdrc-onnx" in rec["ocr"]:
                        y_norm = rec["ocr"]["yigdzin"]["_ocr_norm"]
                        o_norm = rec["ocr"]["bdrc-onnx"]["_ocr_norm"]
                        denom = max(1, len(y_norm), len(o_norm))
                        rec["inter_model_cer"] = round(Levenshtein.distance(y_norm, o_norm) / denom, 4)
                        ref_w = rec["ocr"]["yigdzin"].get("_ref_window")
                        if ref_w:
                            rec["sample_disagreements"] = extract_sample_disagreements(ref_w, y_norm, o_norm)

                    # Strip internal helper keys before serializing JSONL.
                    for b_data in rec["ocr"].values():
                        b_data.pop("_ref_window", None)
                        b_data.pop("_ocr_norm", None)

                fout.write(json.dumps(rec, ensure_ascii=False) + "\n")
                records.append(rec)
                print(
                    f"[{src_id} p.{page_idx}] kind={cls.kind} ({cls.width}x{cls.height})"
                    + (
                        " | "
                        + " | ".join(
                            f"{b}: {d['elapsed_s']:.2f}s, {d['line_count']}L, {d['char_count']}c"
                            + (f", refCER={d['ref_match']['cer']:.3f}" if d["ref_match"] else "")
                            for b, d in rec["ocr"].items()
                        )
                        if rec["ocr"]
                        else " [skipped]"
                    )
                )

    report = build_markdown_report(records, backend_names)
    (output_dir / "benchmark_report.md").write_text(report, encoding="utf-8")
    return {"records": records, "report_path": str(output_dir / "benchmark_report.md")}


def build_markdown_report(records: list[dict[str, Any]], backend_names: list[str]) -> str:
    """Formats quantitative metrics and concrete samples into benchmark_report.md."""
    lines: list[str] = ["# Phase 0 OCR Benchmark Report", ""]

    active = [r for r in records if r["ocr"]]
    skipped = [r for r in records if not r["ocr"]]
    lines.append(f"- **Total pages evaluated:** {len(records)} ({len(active)} body pages OCR'd, {len(skipped)} skipped as blank/cover)")
    lines.append("")

    lines.append("## 1. Backend Throughput, VRAM & Accuracy Summary")
    lines.append("")
    lines.append("| Backend | Body Pages | Mean s/page | Median s/page | Extrapolated 10,750p | Peak VRAM (MB) | Mean Ref CER | Median Ref CER |")
    lines.append("| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")

    for b in backend_names:
        times = [r["ocr"][b]["elapsed_s"] for r in active if b in r["ocr"]]
        vrams = [r["ocr"][b]["peak_vram_mb"] for r in active if b in r["ocr"] and r["ocr"][b]["peak_vram_mb"] is not None]
        cers = [r["ocr"][b]["ref_match"]["cer"] for r in active if b in r["ocr"] and r["ocr"][b]["ref_match"] is not None]
        mean_t = statistics.mean(times) if times else 0.0
        med_t = statistics.median(times) if times else 0.0
        extrap_h = (mean_t * 10750) / 3600.0
        peak_v = f"{max(vrams):.1f}" if vrams else "N/A"
        mean_cer = f"{statistics.mean(cers):.4f}" if cers else "N/A"
        med_cer = f"{statistics.median(cers):.4f}" if cers else "N/A"
        lines.append(
            f"| `{b}` | {len(times)} | {mean_t:.2f} | {med_t:.2f} | ~{extrap_h:.2f} h | {peak_v} | {mean_cer} | {med_cer} |"
        )

    inter_cers = [r["inter_model_cer"] for r in active if "inter_model_cer" in r]
    if inter_cers:
        lines.append("")
        lines.append(
            f"- **Inter-model agreement (`yigdzin` vs `bdrc-onnx`):** "
            f"mean CER = `{statistics.mean(inter_cers):.4f}`, median CER = `{statistics.median(inter_cers):.4f}`"
        )

    lines.append("")
    lines.append("## 2. Per-Page Results")
    lines.append("")
    lines.append("| Source | Page | Kind | Size | Yigdzin (s / chars / refCER) | BDRC-ONNX (s / lines / chars / refCER) | Inter-CER |")
    lines.append("| :--- | ---: | :--- | :--- | :--- | :--- | ---: |")
    for r in records:
        cls = r["classification"]
        size_s = f"{cls['width']}x{cls['height']}"
        y = r["ocr"].get("yigdzin")
        o = r["ocr"].get("bdrc-onnx")
        y_s = (
            f"{y['elapsed_s']:.2f}s / {y['char_count']}c" + (f" / {y['ref_match']['cer']:.3f} ({y['ref_match']['ref_file']})" if y["ref_match"] else "")
            if y
            else "skipped"
        )
        o_s = (
            f"{o['elapsed_s']:.2f}s / {o['line_count']}L / {o['char_count']}c" + (f" / {o['ref_match']['cer']:.3f}" if o["ref_match"] else "")
            if o
            else "skipped"
        )
        ic = f"{r['inter_model_cer']:.4f}" if "inter_model_cer" in r else "-"
        lines.append(f"| `{r['source_id']}` | {r['page_index']} | `{cls['kind']}` | {size_s} | {y_s} | {o_s} | {ic} |")

    lines.append("")
    lines.append("## 3. Concrete Discrepancies Surfaced on Referenced Pages")
    lines.append("")
    shown = 0
    for r in active:
        sd = r.get("sample_disagreements")
        if not sd or not sd.get("both_ocr_agree_vs_typed"):
            continue
        lines.append(f"### `{r['source_id']}` page {r['page_index']}")
        for item in sd["both_ocr_agree_vs_typed"]:
            lines.append(f"- **Both OCR agree vs typed:** `{item['context']}`")
            shown += 1
        lines.append("")
    if shown == 0:
        lines.append("- No exact multi-context dual-OCR-vs-typed snippets matched the strict substring check (see `results.jsonl`).")

    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Phase 0 Tibetan OCR benchmark.")
    parser.add_argument("--manifest", type=Path, required=True, help="Path to benchmark manifest.json")
    parser.add_argument("--output-dir", type=Path, required=True, help="Directory to write results.jsonl and benchmark_report.md")
    parser.add_argument("--backends", type=str, default="yigdzin,bdrc-onnx", help="Comma-separated backends to benchmark")
    parser.add_argument("--dpi", type=int, default=300, help="PDF rasterization DPI")
    args = parser.parse_args()

    backend_names = [b.strip() for b in args.backends.split(",") if b.strip()]
    run_benchmark(args.manifest.resolve(), args.output_dir.resolve(), backend_names, dpi=args.dpi)


if __name__ == "__main__":
    main()
