"""Dual-OCR vs. typed Unicode Markdown comparison & monastery proofreading report generator."""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
from difflib import SequenceMatcher
import html
import json
from pathlib import Path
import re
import unicodedata
from typing import Any

from PIL import Image
from rapidfuzz import fuzz

from .layout import crop_box_with_midpoints
from .raster import render_pdf_page
from .sanskrit import adjudicate_sanskrit_diff

_TIB_SYL_RE = re.compile(r"[\u0F40-\u0FBC\u0F35\u0F37\u0F39\u0F71-\u0F84\u0F86-\u0F8B\u0FC6]+")
_MD_IMAGE_RE = re.compile(r"!\[[^\]]*\]\([^)]+\)")
_SMALL_TAG_RE = re.compile(r"</?small(?:\s+[^>]*)?>", re.IGNORECASE)

# Common classical Tibetan woodblock contractions (bskungs yig) -> canonical syllable tuple.
BSKUNGS_YIG_MAP: dict[str, tuple[str, ...]] = {
    "ཐམད": ("ཐམས", "ཅད"),
    "སངསྒྱས": ("སངས", "རྒྱས"),
    "བཅོམྡན": ("བཅོམ", "ལྡན"),
    "སེམསྤའ": ("སེམས", "དཔའ"),
    "སེམསྤ": ("སེམས", "དཔའ"),
    "རྡོརྗེ": ("རྡོ", "རྗེ"),
    "རིནྕེན": ("རིན", "ཆེན"),
    "བྱངྪུབ": ("བྱང", "ཆུབ"),
    "དཀོནྕོག": ("དཀོན", "མཆོག"),
    "སྤྱནྲས": ("སྤྱན", "རས"),
    "གསོལྡེབས": ("གསོལ", "འདེབས"),
    "ཕྱགཚལ": ("ཕྱག", "འཚལ"),
}

_SANSKRIT_MARKS_RE = re.compile(r"[\u0F71\u0F73\u0F75\u0F7E\u0F7F\u0F4A-\u0F4E\u0F65\u0F9A-\u0F9E\u0FB5\u0FB9]")
_SANSKRIT_SYLS = {
    "ཨོཾ",
    "ཨཱཿ",
    "ཧཱུྃ",
    "ཧཱུཾ",
    "བཛྲ",
    "པདྨ",
    "ཀཱི",
    "ལ",
    "ཡ",
    "ཕཊ",
    "སྭཱ",
    "ཧཱ",
    "ཧོཿ",
    "ཛཿ",
    "བྃ",
    "ཧེ",
    "རུ",
    "ཀ",
    "རཀྵ",
    "སརྦ",
    "མ",
    "ཧཱ",
    "ཀྲོ",
    "དྷ",
    "ཏ",
    "ཐཱ",
    "ག",
    "ཏ",
    "ཧ",
    "ན",
    "ད",
    "པ",
    "ཙ",
    "ཤྲཱི",
    "ཨ",
    "མྲྀ",
    "བ",
    "ལིངྟ",
    "རཀྟ",
    "བོ",
    "དྷི",
    "ཙིཏྟ",
    "ག",
    "ཎ",
    "པཱུ",
    "ཛ",
    "ཨརྒྷཾ",
    "ཨརྑྷཾ",
    "ཤཔྟ",
    "པྲ",
    "བེ",
    "ཤ",
    "ཨཱ",
    "བྷི",
    "ཥིཉྩ",
}


@dataclass
class SylToken:
    """Single Tibetan syllable token with source provenance."""

    norm: str
    raw: str
    line_no: int
    char_start: int
    char_end: int
    pdf_page: int | None = None
    band_index: int = 0
    reprint_page: int | None = None
    ocr_line_idx: int | None = None
    page_frac: float = 0.5
    expanded_from: str | None = None


def _canon_syl(s: str) -> str:
    s = unicodedata.normalize("NFC", s).strip()
    # Fold Sanskrit-style halanta/archaic trailing virama differences only when comparing canonical tokens?
    # Keep actual Tibetan letters intact so real typos (like རྡིག vs སྡིག, ཁྱེད vs ཁྱེར) are preserved!
    return s


def _tokenize_line(
    text: str,
    line_no: int,
    pdf_page: int | None = None,
    band_index: int = 0,
    reprint_page: int | None = None,
    ocr_line_idx: int | None = None,
) -> list[SylToken]:
    tokens: list[SylToken] = []
    for m in _TIB_SYL_RE.finditer(text):
        raw = m.group(0)
        norm = _canon_syl(raw)
        if not norm:
            continue
        expanded = BSKUNGS_YIG_MAP.get(norm)
        if expanded:
            for sub in expanded:
                tokens.append(
                    SylToken(
                        norm=sub,
                        raw=raw,
                        line_no=line_no,
                        char_start=m.start(),
                        char_end=m.end(),
                        pdf_page=pdf_page,
                        band_index=band_index,
                        reprint_page=reprint_page,
                        ocr_line_idx=ocr_line_idx,
                        expanded_from=raw,
                    )
                )
        else:
            tokens.append(
                SylToken(
                    norm=norm,
                    raw=raw,
                    line_no=line_no,
                    char_start=m.start(),
                    char_end=m.end(),
                    pdf_page=pdf_page,
                    band_index=band_index,
                    reprint_page=reprint_page,
                    ocr_line_idx=ocr_line_idx,
                )
            )
    return tokens


def tokenize_typed_markdown(md_path: Path) -> tuple[list[SylToken], list[str]]:
    """Parses Stage 1 Unicode Markdown into syllable tokens with line numbers."""
    raw_lines = md_path.read_text(encoding="utf-8").splitlines()
    tokens: list[SylToken] = []
    in_frontmatter = True

    for idx, raw_line in enumerate(raw_lines, start=1):
        stripped = raw_line.strip()
        if in_frontmatter:
            if stripped.startswith("#") or stripped.startswith("**Volume") or stripped == "---" or not stripped:
                continue
            in_frontmatter = False
        if not stripped or stripped.startswith("!["):
            continue
        cleaned = _MD_IMAGE_RE.sub("", raw_line)
        cleaned = _SMALL_TAG_RE.sub("", cleaned)
        tokens.extend(_tokenize_line(cleaned, line_no=idx))
    return tokens, raw_lines


def load_ocr_pages(ocr_dir: Path) -> list[dict[str, Any]]:
    """Loads sorted page records from <ocr_dir>/pages.jsonl."""
    pages_path = ocr_dir / "pages.jsonl"
    if not pages_path.exists():
        raise FileNotFoundError(f"Missing pages.jsonl at {pages_path}")
    records: list[dict[str, Any]] = []
    for raw in pages_path.read_text(encoding="utf-8").splitlines():
        if raw.strip():
            records.append(json.loads(raw))
    records.sort(key=lambda r: (int(r["page_index"]), int(r.get("band_index", 0))))
    return records


def _page_yigdzin_tokens(rec: dict[str, Any]) -> list[SylToken]:
    y_data = rec.get("ocr", {}).get("yigdzin")
    if not y_data:
        return []
    p_idx = int(rec["page_index"])
    b_idx = int(rec.get("band_index", 0))
    rp = rec.get("margins", {}).get("reprint_page")
    tokens: list[SylToken] = []
    for l_idx, ln in enumerate(y_data.get("lines", [])):
        tokens.extend(
            _tokenize_line(
                ln.get("text", ""),
                line_no=l_idx + 1,
                pdf_page=p_idx,
                band_index=b_idx,
                reprint_page=rp,
                ocr_line_idx=l_idx,
            )
        )
    total_toks = max(1, len(tokens))
    for i, tok in enumerate(tokens):
        tok.page_frac = (i + 0.5) / total_toks
    return tokens


def find_matching_page_span(
    typed_tokens: list[SylToken],
    page_records: list[dict[str, Any]],
) -> tuple[int, int]:
    """Anchors a typed document's start and end pages inside a volume's OCR records via 4-gram matching."""
    typed_syls = [t.norm for t in typed_tokens]
    if len(typed_syls) < 8:
        return (0, len(page_records) - 1)

    head_grams = {tuple(typed_syls[i : i + 4]) for i in range(0, min(60, len(typed_syls) - 3))}
    tail_start = max(0, len(typed_syls) - 60)
    tail_grams = {tuple(typed_syls[i : i + 4]) for i in range(tail_start, max(tail_start + 1, len(typed_syls) - 3))}
    all_grams = {tuple(typed_syls[i : i + 4]) for i in range(0, len(typed_syls) - 3)}

    page_scores: list[tuple[int, int, int, int]] = []
    for idx, rec in enumerate(page_records):
        toks = [t.norm for t in _page_yigdzin_tokens(rec)]
        if len(toks) < 4:
            page_scores.append((idx, 0, 0, 0))
            continue
        p_grams = {tuple(toks[i : i + 4]) for i in range(len(toks) - 3)}
        h_hit = len(p_grams & head_grams)
        t_hit = len(p_grams & tail_grams)
        a_hit = len(p_grams & all_grams)
        page_scores.append((idx, h_hit, t_hit, a_hit))

    matched_indices = [idx for idx, _, _, a in page_scores if a >= 2]
    if not matched_indices:
        return (0, len(page_records) - 1)

    head_candidates = [idx for idx, h, _, _ in page_scores if h >= 2]
    tail_candidates = [idx for idx, _, t, _ in page_scores if t >= 2]
    start_idx = min(head_candidates) if head_candidates else min(matched_indices)
    end_idx = max(tail_candidates) if tail_candidates else max(matched_indices)
    if end_idx < start_idx:
        start_idx, end_idx = min(matched_indices), max(matched_indices)
    return start_idx, end_idx


def _is_sanskrit_context(span_syls: list[str], neighbor_syls: list[str] | None = None) -> bool:
    if not span_syls:
        return False
    joined_span = "་".join(span_syls)
    if _SANSKRIT_MARKS_RE.search(joined_span):
        return True
    span_hits = sum(1 for s in span_syls if s in _SANSKRIT_SYLS)
    if span_hits >= max(1, (len(span_syls) + 1) // 2):
        return True
    # Only promote 1-syllable Tibetan-looking particles (e.g. 'བ' vs 'པ' in 'བ་ལིངྟ') if an adjacent neighbor is Sanskrit.
    if len(span_syls) <= 2 and neighbor_syls:
        n_joined = "་".join(neighbor_syls)
        if _SANSKRIT_MARKS_RE.search(n_joined) or any(s in _SANSKRIT_SYLS for s in neighbor_syls):
            # Exclude common pure Tibetan words like ནང་/ནད་/ཕྱི་/མཆོད་.
            if all(len(s) <= 2 for s in span_syls) and any(s in {"བ", "པ", "མ", "ལ", "ཧི", "རཾ", "ན", "ཏ", "ཡ", "ས", "དུ", "ཏུ"} for s in span_syls):
                return True
    return False


def _match_onnx_line(
    rec: dict[str, Any],
    yig_line_idx: int,
    yig_line_text: str,
    probe_syls: list[str] | None = None,
    alt_probe_syls: list[str] | None = None,
    token_page_frac: float = 0.5,
) -> tuple[str, tuple[int, int, int, int] | None, float | None, int, list[tuple[int, int, int, int]], int]:
    """Finds the corresponding BDRC-ONNX line, bbox, confidence, 1-based line no, page boxes, and matched index."""
    o_data = rec.get("ocr", {}).get("bdrc-onnx")
    if not o_data:
        return "", None, None, yig_line_idx + 1, [], 0
    o_lines = o_data.get("lines", [])
    if not o_lines:
        return "", None, None, yig_line_idx + 1, [], 0

    page_boxes = [tuple(ol["bbox"]) for ol in o_lines if ol.get("bbox")]
    y_data = rec.get("ocr", {}).get("yigdzin", {})
    y_lines = y_data.get("lines", [])

    if len(o_lines) == len(y_lines) and 0 <= yig_line_idx < len(o_lines):
        ol = o_lines[yig_line_idx]
        bbox = tuple(ol["bbox"]) if ol.get("bbox") else None
        b_idx = page_boxes.index(bbox) if bbox in page_boxes else 0
        return ol.get("text", ""), bbox, ol.get("confidence"), yig_line_idx + 1, page_boxes, b_idx  # type: ignore[return-value]

    p1 = "".join(probe_syls or [])
    p2 = "".join(alt_probe_syls or [])
    o_norms = ["".join(t.norm for t in _tokenize_line(ol.get("text", ""), line_no=1)) for ol in o_lines]
    has_body = any(len(n) >= 6 for n in o_norms)

    def _dir_sim(p: str, target: str) -> float:
        if not p or not target:
            return 0.0
        sim = float(fuzz.partial_ratio(p, target))
        if len(target) < len(p):
            sim *= len(target) / len(p)
        return sim

    def _score(idx: int) -> float:
        o_norm = o_norms[idx]
        if not o_norm:
            return -100.0
        if has_body and len(o_norm) < 6:
            return -50.0
        line_frac = (idx + 0.5) / max(1, len(o_lines))
        pos_penalty = 20.0 * abs(line_frac - token_page_frac)
        if p1 or p2:
            return max(_dir_sim(p1, o_norm), _dir_sim(p2, o_norm)) - pos_penalty
        return float(fuzz.ratio(yig_line_text, o_lines[idx].get("text", ""))) - pos_penalty

    best_idx = max(range(len(o_lines)), key=_score)
    best_ol = o_lines[best_idx]
    bbox = tuple(best_ol["bbox"]) if best_ol.get("bbox") else None
    b_idx = page_boxes.index(bbox) if bbox in page_boxes else 0
    return best_ol.get("text", ""), bbox, best_ol.get("confidence"), best_idx + 1, page_boxes, b_idx  # type: ignore[return-value]


def _onnx_supports(onnx_line_text: str, candidate_syls: list[str], ctx_left: list[str], ctx_right: list[str]) -> bool:
    if not onnx_line_text or not candidate_syls:
        return False
    onnx_norm = "".join(t.norm for t in _tokenize_line(onnx_line_text, line_no=1))
    target = "".join(candidate_syls)
    if not target:
        return False
    # Check with narrow context when available to avoid false matches on common 1-syllable particles.
    l_ctx = "".join(ctx_left[-2:])
    r_ctx = "".join(ctx_right[:2])
    probe = f"{l_ctx}{target}{r_ctx}" if (l_ctx or r_ctx) else target
    if probe in onnx_norm:
        return True
    # Allow a 1-char fuzz in neighboring context while requiring the target span itself to match closely.
    if len(target) >= 4 and target in onnx_norm:
        return True
    return fuzz.partial_ratio(probe, onnx_norm) >= 92.0


def run_compare(
    typed_md: Path,
    ocr_dir: Path,
    output_dir: Path,
    pdf_path: Path | None = None,
    dpi: int = 300,
) -> dict[str, Any]:
    """Aligns Stage 1 Unicode Markdown against Stage 3 dual-OCR witness and builds proofreading outputs."""
    output_dir.mkdir(parents=True, exist_ok=True)
    crops_dir = output_dir / "crops"
    crops_dir.mkdir(parents=True, exist_ok=True)

    if pdf_path is None:
        manifest_path = ocr_dir / "manifest.json"
        if manifest_path.exists():
            pdf_raw = json.loads(manifest_path.read_text(encoding="utf-8")).get("pdf")
            if pdf_raw:
                pdf_path = Path(pdf_raw)

    typed_tokens, typed_raw_lines = tokenize_typed_markdown(typed_md)
    page_records = load_ocr_pages(ocr_dir)
    start_rec_idx, end_rec_idx = find_matching_page_span(typed_tokens, page_records)
    span_records = page_records[start_rec_idx : end_rec_idx + 1]

    ocr_tokens: list[SylToken] = []
    rec_by_page_band: dict[tuple[int, int], dict[str, Any]] = {}
    for rec in span_records:
        rec_by_page_band[(int(rec["page_index"]), int(rec.get("band_index", 0)))] = rec
        ocr_tokens.extend(_page_yigdzin_tokens(rec))

    typed_keys = [t.norm for t in typed_tokens]
    ocr_keys = [t.norm for t in ocr_tokens]

    sm = SequenceMatcher(None, typed_keys, ocr_keys, autojunk=False)
    opcodes = sm.get_opcodes()

    # Trim unmatched leading/trailing OCR tokens outside the first and last equal anchors.
    first_eq = next((op for op in opcodes if op[0] == "equal" and (op[2] - op[1]) >= 4), None)
    last_eq = next((op for op in reversed(opcodes) if op[0] == "equal" and (op[2] - op[1]) >= 4), None)
    if first_eq and last_eq:
        ocr_lo, ocr_hi = first_eq[3], last_eq[4]
        # Keep any prefix/suffix of typed_tokens, trim OCR tokens outside the matched text boundaries.
        ocr_tokens = ocr_tokens[ocr_lo:ocr_hi]
        ocr_keys = [t.norm for t in ocr_tokens]
        sm = SequenceMatcher(None, typed_keys, ocr_keys, autojunk=False)
        opcodes = sm.get_opcodes()

    # Merge tiny equal islands (<= 2 syllables) between nearby edits into unified discrepancy cards.
    grouped_ops: list[tuple[str, int, int, int, int]] = []
    for tag, i1, i2, j1, j2 in opcodes:
        if (
            grouped_ops
            and tag == "equal"
            and (i2 - i1) <= 2
            and grouped_ops[-1][0] != "equal"
        ):
            pt, pi1, _, pj1, _ = grouped_ops[-1]
            grouped_ops[-1] = ("replace", pi1, i2, pj1, j2)
        elif (
            grouped_ops
            and tag != "equal"
            and grouped_ops[-1][0] != "equal"
        ):
            _, pi1, _, pj1, _ = grouped_ops[-1]
            grouped_ops[-1] = ("replace", pi1, i2, pj1, j2)
        else:
            grouped_ops.append((tag, i1, i2, j1, j2))

    # Render page cache lazily for line cropping.
    rendered_pages: dict[int, Image.Image] = {}
    discrepancies: list[dict[str, Any]] = []
    disc_id = 0

    for tag, i1, i2, j1, j2 in grouped_ops:
        if tag == "equal":
            continue
        t_span = typed_tokens[i1:i2]
        o_span = ocr_tokens[j1:j2]

        # Determine woodblock anchor from OCR span (or neighboring OCR token for pure omissions).
        anchor_tok = o_span[0] if o_span else (ocr_tokens[j1] if j1 < len(ocr_tokens) else ocr_tokens[max(0, j1 - 1)])
        p_idx = anchor_tok.pdf_page
        b_idx = anchor_tok.band_index
        o_line_idx = anchor_tok.ocr_line_idx or 0
        rp = anchor_tok.reprint_page

        ctx_l = [t.raw for t in typed_tokens[max(0, i1 - 4) : i1]]
        ctx_r = [t.raw for t in typed_tokens[i2 : min(len(typed_tokens), i2 + 4)]]
        t_raw_syls = [t.raw for t in t_span]
        o_raw_syls = [t.raw for t in o_span]
        t_norm_syls = [t.norm for t in t_span]
        o_norm_syls = [t.norm for t in o_span]

        # Skip pure bskungs_yig expansions that happened to split differently.
        if "".join(t_norm_syls) == "".join(o_norm_syls):
            continue

        rec = rec_by_page_band.get((p_idx, b_idx)) if p_idx is not None else None
        y_line_text = ""
        o_line_text = ""
        bbox: tuple[int, int, int, int] | None = None
        onnx_conf: float | None = None
        wb_line_no = o_line_idx + 1
        page_boxes: list[tuple[int, int, int, int]] = []
        box_idx = 0

        if rec is not None:
            y_lines = rec.get("ocr", {}).get("yigdzin", {}).get("lines", [])
            if 0 <= o_line_idx < len(y_lines):
                y_line_text = y_lines[o_line_idx].get("text", "")
            o_line_text, bbox, onnx_conf, wb_line_no, page_boxes, box_idx = _match_onnx_line(
                rec,
                o_line_idx,
                y_line_text,
                probe_syls=ctx_l[-3:] + o_norm_syls + ctx_r[:3],
                alt_probe_syls=ctx_l[-3:] + t_norm_syls + ctx_r[:3],
                token_page_frac=anchor_tok.page_frac,
            )

        disc_id += 1
        typed_line_no = t_span[0].line_no if t_span else (typed_tokens[i1].line_no if i1 < len(typed_tokens) else typed_tokens[-1].line_no)

        crop_rel = ""
        if pdf_path is not None and pdf_path.exists() and p_idx is not None:
            if p_idx not in rendered_pages:
                rendered_pages[p_idx] = render_pdf_page(pdf_path, p_idx, dpi=dpi)
            page_img = rendered_pages[p_idx]
            pw, ph = page_img.size
            if bbox is not None and page_boxes:
                cx0, cy0, cx1, cy1 = crop_box_with_midpoints(page_boxes, box_idx, pw, ph, pad_x=18)
                crop = page_img.crop((cx0, cy0, cx1, cy1))
            else:
                n_y = max(1, len(rec.get("ocr", {}).get("yigdzin", {}).get("lines", [])) if rec else 6)
                band_h = ph / n_y
                cy0 = max(0, int(o_line_idx * band_h - 18))
                cy1 = min(ph, int((o_line_idx + 1) * band_h + 18))
                crop = page_img.crop((0, cy0, pw, cy1))
            crop_name = f"disc_{disc_id:04d}_p{p_idx:04d}_l{wb_line_no:02d}.png"
            crop.save(crops_dir / crop_name, optimize=True)
            crop_rel = f"crops/{crop_name}"

        onnx_agrees_yig = _onnx_supports(o_line_text, o_norm_syls, ctx_l, ctx_r)
        onnx_agrees_typed = _onnx_supports(o_line_text, t_norm_syls, ctx_l, ctx_r)
        is_skt = _is_sanskrit_context(t_norm_syls + o_norm_syls, neighbor_syls=ctx_l[-1:] + ctx_r[:1])

        typed_str = "་".join(t_raw_syls) if t_raw_syls else "∅ (omitted)"
        yig_str = "་".join(o_raw_syls) if o_raw_syls else "∅ (extra in typed)"
        ctx_l_str = "་".join(ctx_l)
        ctx_r_str = "་".join(ctx_r)

        skt_adj: dict[str, str] | None = None
        if is_skt:
            category = "sanskrit_mantra_diff"
            skt_adj = adjudicate_sanskrit_diff(
                "་".join(t_raw_syls),
                "་".join(o_raw_syls),
                ctx_l_str,
                ctx_r_str,
            )
        elif onnx_agrees_typed and not onnx_agrees_yig:
            category = "likely_ocr_artifact"
        elif onnx_agrees_yig and not onnx_agrees_typed:
            category = "high_confidence_typo"
        elif abs(len(t_norm_syls) - len(o_norm_syls)) >= 3:
            category = "high_confidence_typo"
        else:
            category = "likely_typing_error_or_variant"

        discrepancies.append(
            {
                "id": disc_id,
                "category": category,
                "typed_line": typed_line_no,
                "typed_raw_line": typed_raw_lines[typed_line_no - 1].strip() if 1 <= typed_line_no <= len(typed_raw_lines) else "",
                "pdf_page": p_idx,
                "reprint_page": rp,
                "woodblock_line": wb_line_no,
                "typed_text": typed_str,
                "yigdzin_text": yig_str,
                "onnx_line_text": o_line_text,
                "onnx_conf": onnx_conf,
                "onnx_agrees_yigdzin": onnx_agrees_yig,
                "onnx_agrees_typed": onnx_agrees_typed,
                "sanskrit_adjudication": skt_adj,
                "context_left": ctx_l_str,
                "context_right": ctx_r_str,
                "crop_rel": crop_rel,
            }
        )

    disc_jsonl = output_dir / "discrepancies.jsonl"
    with disc_jsonl.open("w", encoding="utf-8") as f:
        for d in discrepancies:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")

    span_info = {
        "typed_md": str(typed_md),
        "ocr_dir": str(ocr_dir),
        "typed_syllables": len(typed_tokens),
        "ocr_syllables": len(ocr_tokens),
        "start_pdf_page": span_records[0]["page_index"] if span_records else None,
        "end_pdf_page": span_records[-1]["page_index"] if span_records else None,
        "start_reprint_page": span_records[0].get("margins", {}).get("reprint_page") if span_records else None,
        "end_reprint_page": span_records[-1].get("margins", {}).get("reprint_page") if span_records else None,
    }

    report_md = _build_proofread_markdown(span_info, discrepancies)
    (output_dir / "proofread_report.md").write_text(report_md, encoding="utf-8")

    review_html = _build_review_html(span_info, discrepancies)
    (output_dir / "review.html").write_text(review_html, encoding="utf-8")

    return {"span": span_info, "discrepancies": discrepancies}


def _compute_stats(span_info: dict[str, Any], discrepancies: list[dict[str, Any]]) -> dict[str, Any]:
    total_syls = max(1, int(span_info.get("typed_syllables", 0)))
    counts = Counter(d["category"] for d in discrepancies)
    skt_verdicts = Counter(
        d["sanskrit_adjudication"]["verdict"]
        for d in discrepancies
        if d.get("sanskrit_adjudication")
    )
    affected_all = sum(0 if d["typed_text"].startswith("∅") else len(d["typed_text"].split("་")) for d in discrepancies)
    non_skt = [d for d in discrepancies if d["category"] != "sanskrit_mantra_diff"]
    affected_non_skt = sum(0 if d["typed_text"].startswith("∅") else len(d["typed_text"].split("་")) for d in non_skt)
    pats = Counter((d["typed_text"], d["yigdzin_text"]) for d in discrepancies)
    recurring = [(t, y, c) for (t, y), c in pats.most_common(12) if c >= 2]
    return {
        "counts": counts,
        "skt_verdicts": skt_verdicts,
        "all_pct": round(100.0 * affected_all / total_syls, 2),
        "non_skt_pct": round(100.0 * affected_non_skt / total_syls, 2),
        "recurring": recurring,
    }


def _build_proofread_markdown(span_info: dict[str, Any], discrepancies: list[dict[str, Any]]) -> str:
    st = _compute_stats(span_info, discrepancies)
    counts = st["counts"]
    skt_v = st["skt_verdicts"]

    lines: list[str] = [
        f"# Proofreading Report: `{Path(span_info['typed_md']).name}`",
        "",
        f"- **Woodblock Witness Span:** PDF pages `{span_info['start_pdf_page']}–{span_info['end_pdf_page']}` "
        f"(reprint pages `{span_info['start_reprint_page']}–{span_info['end_reprint_page']}`)",
        f"- **Syllables Aligned:** Typed `{span_info['typed_syllables']}` vs. Woodblock OCR `{span_info['ocr_syllables']}`",
        f"- **Disagreement Rate:** `{st['all_pct']:.2f}%` overall (`{st['non_skt_pct']:.2f}%` excluding Sanskrit mantras)",
        f"- **Discrepancy Summary:** "
        f"`high_confidence_typo`: **{counts.get('high_confidence_typo', 0)}** | "
        f"`likely_typing_error_or_variant`: **{counts.get('likely_typing_error_or_variant', 0)}** | "
        f"`sanskrit_mantra_diff`: **{counts.get('sanskrit_mantra_diff', 0)}** | "
        f"`likely_ocr_artifact`: **{counts.get('likely_ocr_artifact', 0)}**",
        f"- **Sanskrit Mantra Adjudication:** "
        f"`keep_typed_woodblock_variant`: **{skt_v.get('keep_typed_woodblock_variant', 0)}** | "
        f"`prefer_woodblock_canonical`: **{skt_v.get('prefer_woodblock_canonical', 0)}** | "
        f"`encoding_variant`: **{skt_v.get('encoding_variant', 0)}** | "
        f"`check_mantra`: **{skt_v.get('check_mantra', 0)}**",
        "",
    ]
    if st["recurring"]:
        lines.append("- **Recurring Patterns (≥2×):** " + ", ".join(f"`{t} → {y}` ({c}×)" for t, y, c in st["recurring"]))
        lines.append("")

    sections = [
        ("1. High-Confidence Potential Typing Errors (Dual-OCR Consensus / Multi-Syllable)", "high_confidence_typo"),
        ("2. Single-Engine Variants & Substantive Tibetan Discrepancies to Check", "likely_typing_error_or_variant"),
        ("3. Sanskrit Mantra & Dhāraṇī Discrepancies (with Mantra Lexicon Adjudication)", "sanskrit_mantra_diff"),
        ("4. Likely OCR Artifacts (BDRC-ONNX Agrees with Typed)", "likely_ocr_artifact"),
    ]

    for title, cat in sections:
        items = [d for d in discrepancies if d["category"] == cat]
        lines.append(f"## {title} ({len(items)})")
        lines.append("")
        if not items:
            lines.append("_None._")
            lines.append("")
            continue
        if cat == "sanskrit_mantra_diff":
            lines.append("| # | Typed Line | Woodblock | Typed | Yigdzin OCR | Adjudication | Context (`left [T -> W] right`) | Crop |")
            lines.append("| ---: | ---: | :--- | :--- | :--- | :--- | :--- | :--- |")
        else:
            lines.append("| # | Typed Line | Woodblock (PDF p. / Reprint p. / Line) | Typed Text | Woodblock OCR (Yigdzin) | Context (`left [T -> W] right`) | Crop |")
            lines.append("| ---: | ---: | :--- | :--- | :--- | :--- | :--- |")
        for d in items:
            wb_loc = f"p.{d['pdf_page']} / rp.{d['reprint_page'] or '?'} / L{d['woodblock_line']}"
            ctx = f"{d['context_left']} [**{d['typed_text']}** → **{d['yigdzin_text']}**] {d['context_right']}"
            crop_link = f"[{Path(d['crop_rel']).name}]({d['crop_rel']})" if d["crop_rel"] else "-"
            if cat == "sanskrit_mantra_diff":
                adj = d.get("sanskrit_adjudication") or {}
                adj_txt = f"`{adj.get('verdict', '')}`" + (f" ({adj['iast']})" if adj.get("iast") else "")
                lines.append(
                    f"| {d['id']} | L{d['typed_line']} | {wb_loc} | {d['typed_text']} | {d['yigdzin_text']} | {adj_txt} | {ctx} | {crop_link} |"
                )
            else:
                lines.append(
                    f"| {d['id']} | L{d['typed_line']} | {wb_loc} | {d['typed_text']} | {d['yigdzin_text']} | {ctx} | {crop_link} |"
                )
        lines.append("")

    return "\n".join(lines)


def _build_review_html(span_info: dict[str, Any], discrepancies: list[dict[str, Any]]) -> str:
    st = _compute_stats(span_info, discrepancies)
    skt_v = st["skt_verdicts"]
    cards: list[str] = []
    for d in discrepancies:
        cat = d["category"]
        adj = d.get("sanskrit_adjudication")
        adj_html = ""
        if adj:
            v = adj.get("verdict", "")
            iast_s = f" ({html.escape(adj['iast'])})" if adj.get("iast") else ""
            adj_html = (
                f'<div class="adj adj-{html.escape(v)}">'
                f'<strong>{html.escape(v)}{iast_s}:</strong> {html.escape(adj.get("rationale", ""))}'
                f"</div>"
            )
        crop_html = (
            f'<img src="{html.escape(d["crop_rel"])}" alt="crop {d["id"]}" />'
            if d["crop_rel"]
            else '<div class="nocrop">No crop available</div>'
        )
        cards.append(
            f"""
            <article class="card cat-{html.escape(cat)}" data-cat="{html.escape(cat)}">
              <div class="meta">
                <span class="badge {html.escape(cat)}">{html.escape(cat)}</span>
                <span>#{d['id']}</span>
                <span>Typed L{d['typed_line']}</span>
                <span>Woodblock PDF p.{d['pdf_page']} (Reprint p.{d['reprint_page'] or '?'}) · Line {d['woodblock_line']}</span>
              </div>
              {adj_html}
              <div class="crop">{crop_html}</div>
              <div class="grid">
                <div><label>Typed (01_markdown)</label><div class="tib typed">{html.escape(d['typed_text'])}</div></div>
                <div><label>Yigdzin OCR</label><div class="tib ocr1">{html.escape(d['yigdzin_text'])}</div></div>
                <div><label>BDRC-ONNX Full Line</label><div class="tib ocr2">{html.escape(d['onnx_line_text'] or '(unavailable)')}</div></div>
              </div>
              <div class="ctx tib">
                {html.escape(d['context_left'])}
                <mark class="del">{html.escape(d['typed_text'])}</mark>
                →
                <mark class="ins">{html.escape(d['yigdzin_text'])}</mark>
                {html.escape(d['context_right'])}
              </div>
            </article>
            """
        )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>Proofreading Review — {html.escape(Path(span_info['typed_md']).name)}</title>
<style>
  body {{ font-family: system-ui, sans-serif; margin: 24px auto; max-width: 1120px; background: #f7f6f2; color: #222; padding: 0 16px; }}
  h1 {{ margin-bottom: 6px; }}
  .stats {{ background: #fff; border: 1px solid #ddd; border-radius: 8px; padding: 10px 14px; margin: 10px 0 16px; font-size: 13px; color: #444; }}
  .toolbar {{ display: flex; flex-wrap: wrap; gap: 8px; margin: 16px 0 24px; }}
  .toolbar button {{ padding: 6px 12px; border: 1px solid #bbb; background: #fff; border-radius: 6px; cursor: pointer; font-weight: 600; }}
  .toolbar button.active {{ background: #1e3a5f; color: #fff; border-color: #1e3a5f; }}
  .card {{ background: #fff; border: 1px solid #ddd; border-radius: 10px; padding: 16px; margin-bottom: 18px; box-shadow: 0 1px 3px rgba(0,0,0,0.05); }}
  .meta {{ display: flex; flex-wrap: wrap; gap: 12px; font-size: 13px; color: #555; margin-bottom: 10px; align-items: center; }}
  .badge {{ padding: 2px 8px; border-radius: 999px; font-size: 12px; font-weight: 700; color: #fff; }}
  .badge.high_confidence_typo {{ background: #b91c1c; }}
  .badge.likely_typing_error_or_variant {{ background: #b45309; }}
  .badge.sanskrit_mantra_diff {{ background: #6d28d9; }}
  .badge.likely_ocr_artifact {{ background: #4b5563; }}
  .adj {{ padding: 6px 10px; border-radius: 6px; font-size: 13px; margin-bottom: 10px; background: #f5f3ff; border-left: 3px solid #7c3aed; }}
  .adj.adj-keep_typed_woodblock_variant {{ background: #eff6ff; border-left-color: #2563eb; }}
  .adj.adj-prefer_woodblock_canonical {{ background: #fef2f2; border-left-color: #dc2626; }}
  .adj.adj-encoding_variant {{ background: #f3f4f6; border-left-color: #6b7280; }}
  .crop img {{ max-width: 100%; border: 1px solid #ccc; border-radius: 4px; background: #fff; margin: 6px 0 12px; }}
  .grid {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; margin-bottom: 10px; }}
  .grid label {{ display: block; font-size: 11px; text-transform: uppercase; color: #666; margin-bottom: 4px; }}
  .tib {{ font-family: "Noto Serif Tibetan", "Jomolhari", serif; font-size: 19px; line-height: 1.7; }}
  .typed {{ background: #fef2f2; padding: 6px 8px; border-radius: 6px; }}
  .ocr1 {{ background: #ecfdf5; padding: 6px 8px; border-radius: 6px; }}
  .ocr2 {{ background: #f3f4f6; padding: 6px 8px; border-radius: 6px; font-size: 16px; }}
  .ctx {{ background: #fafaf9; padding: 8px 10px; border-radius: 6px; border-left: 3px solid #cbd5e1; }}
  mark.del {{ background: #fecaca; padding: 0 4px; border-radius: 3px; }}
  mark.ins {{ background: #bbf7d0; padding: 0 4px; border-radius: 3px; }}
</style>
</head>
<body>
  <h1>Proofreading Review: {html.escape(Path(span_info['typed_md']).name)}</h1>
  <div>Woodblock PDF pages {span_info['start_pdf_page']}–{span_info['end_pdf_page']} (Reprint pp. {span_info['start_reprint_page']}–{span_info['end_reprint_page']}) · {span_info['typed_syllables']} syllables aligned · {len(discrepancies)} candidate items</div>
  <div class="stats">
    <strong>Disagreement Rate:</strong> {st['all_pct']:.2f}% overall ({st['non_skt_pct']:.2f}% excluding Sanskrit mantras) ·
    <strong>Sanskrit Adjudication:</strong> keep_typed={skt_v.get('keep_typed_woodblock_variant', 0)}, prefer_woodblock={skt_v.get('prefer_woodblock_canonical', 0)}, encoding_variant={skt_v.get('encoding_variant', 0)}, check={skt_v.get('check_mantra', 0)}
  </div>
  <div class="toolbar">
    <button class="active" onclick="filterCat('all', this)">All ({len(discrepancies)})</button>
    <button onclick="filterCat('high_confidence_typo', this)">High Confidence Typos ({sum(1 for d in discrepancies if d['category']=='high_confidence_typo')})</button>
    <button onclick="filterCat('likely_typing_error_or_variant', this)">Variants / Check ({sum(1 for d in discrepancies if d['category']=='likely_typing_error_or_variant')})</button>
    <button onclick="filterCat('sanskrit_mantra_diff', this)">Sanskrit Mantras ({sum(1 for d in discrepancies if d['category']=='sanskrit_mantra_diff')})</button>
    <button onclick="filterCat('likely_ocr_artifact', this)">Likely OCR Artifacts ({sum(1 for d in discrepancies if d['category']=='likely_ocr_artifact')})</button>
  </div>
  {"".join(cards)}
<script>
function filterCat(cat, btn) {{
  document.querySelectorAll('.toolbar button').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  document.querySelectorAll('.card').forEach(c => {{
    c.style.display = (cat === 'all' || c.dataset.cat === cat) ? 'block' : 'none';
  }});
}}
</script>
</body>
</html>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare typed Unicode Markdown against Stage 3 OCR witness.")
    parser.add_argument("--typed-md", type=Path, required=True, help="Path to Stage 1 Unicode Markdown file")
    parser.add_argument("--ocr-dir", type=Path, required=True, help="Path to Stage 3 volume OCR output dir (containing pages.jsonl)")
    parser.add_argument("--output-dir", type=Path, required=True, help="Output directory for report, HTML review, and crops")
    parser.add_argument("--pdf", type=Path, default=None, help="Optional override path to woodblock PDF for line cropping")
    parser.add_argument("--dpi", type=int, default=300, help="DPI for cropping line images")
    args = parser.parse_args()

    res = run_compare(
        typed_md=args.typed_md.resolve(),
        ocr_dir=args.ocr_dir.resolve(),
        output_dir=args.output_dir.resolve(),
        pdf_path=args.pdf.expanduser().resolve() if args.pdf else None,
        dpi=args.dpi,
    )
    print(f"Compared {res['span']['typed_syllables']} typed syllables vs {res['span']['ocr_syllables']} OCR syllables.")
    print(f"Found {len(res['discrepancies'])} discrepancy items. Report: {args.output_dir.resolve() / 'proofread_report.md'}")


if __name__ == "__main__":
    main()
