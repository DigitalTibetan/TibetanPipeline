"""Concordance and Bsdus Ming Extractor for Tertön Sogyal Lerab Lingpa's Works.

Parses LLoutline.txt and outline.txt from the TBRC W21810 woodblock archive,
converts Wylie abbreviated titles (bsdus ming) to Tibetan Unicode, and builds
a unified concordance mapping every converted text file to its authentic
woodblock folio metadata and margin title.
"""

from __future__ import annotations

import argparse
import json
import re
import tomllib
from pathlib import Path
from typing import Any

import pyewts


def create_ewts_converter() -> Any:
    return pyewts.pyewts() if hasattr(pyewts, "pyewts") else pyewts.EWTS()

TIBETAN_VOLUME_LETTERS: dict[int, tuple[str, str]] = {
    1: ("ka", "ཀ"),
    2: ("kha", "ཁ"),
    3: ("ga", "ག"),
    4: ("nga", "ང"),
    5: ("ca", "ཅ"),
    6: ("cha", "ཆ"),
    7: ("ja", "ཇ"),
    8: ("nya", "ཉ"),
    9: ("ta", "ཏ"),
    10: ("tha", "ཐ"),
    11: ("da", "ད"),
    12: ("na", "ན"),
    13: ("pa", "པ"),
    14: ("pha", "ཕ"),
    15: ("ba", "བ"),
    16: ("ma", "མ"),
    17: ("tsa", "ཙ"),
    18: ("tsha", "ཚ"),
    19: ("dza", "ཛ"),
    20: ("wa", "ཝ"),
    21: ("karchak", "དཀར་ཆག"),
}


def normalize_tibetan(text: str) -> str:
    """Removes spaces, shad, tsheg, and common punctuation for fuzzy matching."""
    return re.sub(r"[\s\u0f0b\u0f0d\u0f0e\u0f0f\u0f35\u0f37\u0f38\u0f39\u0f7f\u0f04\u0f05\u0f06\u0f07\u0f08\u0f14]+", "", text)


def parse_lloutline(file_path: Path) -> dict[int, list[dict[str, Any]]]:
    """Parses LLoutline.txt into structured entries grouped by volume number."""
    converter = create_ewts_converter()
    raw_text = file_path.read_text(encoding="utf-8")
    lines = raw_text.splitlines()

    volumes: dict[int, list[dict[str, Any]]] = {}
    current_vol = 0
    current_vol_letter = ""

    for line in lines:
        stripped = line.strip()
        m_vol = re.search(r"Volume\s+(\d+)\s*\((.*?)\)", stripped, re.IGNORECASE)
        if m_vol:
            current_vol = int(m_vol.group(1))
            current_vol_letter = m_vol.group(2).strip()
            if current_vol not in volumes:
                volumes[current_vol] = []
            continue

        m_entry = re.search(r"^\s*\(([^)]+)\)\s*(.*?)(?:/\s*pp\.\s*([\d\-/]+)|$)", stripped)
        if m_entry and current_vol > 0:
            bsdus_wylie = m_entry.group(1).strip()
            title_wylie = m_entry.group(2).strip()
            pages = m_entry.group(3) or ""

            if bsdus_wylie.lower() == current_vol_letter.lower():
                continue

            bsdus_tibetan = converter.toUnicode(bsdus_wylie).strip()
            title_tibetan = converter.toUnicode(title_wylie).strip()

            entry = {
                "volume_number": current_vol,
                "volume_letter": current_vol_letter,
                "bsdus_ming_wylie": bsdus_wylie,
                "bsdus_ming_tibetan": bsdus_tibetan,
                "title_wylie": title_wylie,
                "title_tibetan": title_tibetan,
                "pages": pages,
            }
            volumes[current_vol].append(entry)

    return volumes


def extract_file_title(file_path: Path) -> str:
    """Extracts first significant Tibetan text line as title candidate."""
    content = file_path.read_text(encoding="utf-8")
    lines = content.splitlines()
    for line in lines:
        stripped = line.strip()
        if stripped.startswith(("#", "**", "---", "![")):
            continue
        cleaned = re.sub(r"[\s\u0f0b\u0f0d\u0f0e\u0f0f\u0f35\u0f37\u0f38\u0f39\u0f7f\u0f04\u0f05\u0f06\u0f07\u0f08\u0f14]+", "", stripped)
        if len(cleaned) >= 4:
            return stripped
    return ""


def match_volume_files(
    vol_num: int,
    vol_dir: Path,
    outline_entries: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Matches text files in a volume directory to outline entries."""
    files = sorted(list(vol_dir.glob("*.md")))
    results: list[dict[str, Any]] = []

    last_bsdus_tibetan = ""
    last_bsdus_wylie = ""

    for f in files:
        f_title = extract_file_title(f)
        norm_f = normalize_tibetan(f_title)

        best_entry: dict[str, Any] | None = None
        best_score = 0

        for entry in outline_entries:
            norm_e = normalize_tibetan(entry["title_tibetan"])
            if not norm_e:
                continue
            score = 0
            for i in range(0, len(norm_e) - 3, 3):
                gram = norm_e[i : i + 4]
                if gram in norm_f:
                    score += 1
            if score > best_score:
                best_score = score
                best_entry = entry

        if best_entry and best_score >= 2:
            bsdus_tib = best_entry["bsdus_ming_tibetan"]
            bsdus_wy = best_entry["bsdus_ming_wylie"]
            pages = best_entry["pages"]
            matched_title = best_entry["title_tibetan"]
            last_bsdus_tibetan = bsdus_tib
            last_bsdus_wylie = bsdus_wy
        else:
            bsdus_tib = last_bsdus_tibetan
            bsdus_wy = last_bsdus_wylie
            pages = ""
            matched_title = ""

        results.append({
            "volume_number": vol_num,
            "volume_dir": vol_dir.name,
            "filename": f.name,
            "file_title": f_title,
            "bsdus_ming_tibetan": bsdus_tib,
            "bsdus_ming_wylie": bsdus_wy,
            "outline_matched_title": matched_title,
            "woodblock_pages": pages,
            "match_score": best_score,
        })

    return results


def _resolve_cfg_path(base: Path, value: str | None) -> Path | None:
    if not value:
        return None
    p = Path(value)
    return (p if p.is_absolute() else (base / p)).resolve()


def main() -> None:
    parser = argparse.ArgumentParser(description="Build concordance and bsdus ming index for a Tibetan corpus.")
    parser.add_argument("--corpus", type=Path, default=None, help="Path to corpus.toml recipe file")
    parser.add_argument("--outline", type=Path, default=None, help="Path to woodblock outline file (e.g. LLoutline.txt)")
    parser.add_argument("--texts-dir", type=Path, default=None, help="Path to converted markdown texts directory")
    parser.add_argument("--output-json", type=Path, default=None, help="Output path for concordance.json")
    parser.add_argument("--output-md", type=Path, default=None, help="Output path for concordance_summary.md")
    parser.add_argument("--title", type=str, default=None, help="Concordance title")
    parser.add_argument("--author", type=str, default=None, help="Author name")
    parser.add_argument("--witness", type=str, default=None, help="Primary woodblock witness description")
    args = parser.parse_args()

    cfg: dict[str, Any] = {}
    cfg_dir = Path.cwd()
    if args.corpus:
        corpus_toml = args.corpus.resolve()
        cfg_dir = corpus_toml.parent
        with open(corpus_toml, "rb") as f:
            cfg = tomllib.load(f)
    corpus_sec = cfg.get("corpus", {})
    paths_sec = cfg.get("paths", {})

    outline_file = (
        args.outline.resolve()
        if args.outline
        else _resolve_cfg_path(cfg_dir, paths_sec.get("outline")) or Path("LLoutline.txt").resolve()
    )
    texts_dir = (
        args.texts_dir.resolve()
        if args.texts_dir
        else _resolve_cfg_path(cfg_dir, paths_sec.get("markdown_texts")) or Path("texts").resolve()
    )
    output_json = (
        args.output_json.resolve()
        if args.output_json
        else _resolve_cfg_path(cfg_dir, paths_sec.get("concordance_json")) or Path("concordance.json").resolve()
    )
    output_md = (
        args.output_md.resolve()
        if args.output_md
        else _resolve_cfg_path(cfg_dir, paths_sec.get("concordance_md")) or Path("concordance_summary.md").resolve()
    )
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_md.parent.mkdir(parents=True, exist_ok=True)

    title = args.title or corpus_sec.get("concordance_title") or "Corpus Concordance"
    author = args.author or corpus_sec.get("author") or "Unknown"
    witness = args.witness or corpus_sec.get("primary_witness") or "Woodblock Edition"
    reprint = corpus_sec.get("reprint", "")

    print(f"Loading outline from: {outline_file}")
    vol_outline = parse_lloutline(outline_file)
    print(f"Parsed {len(vol_outline)} volume sections from {outline_file.name}.")

    master_concordance: dict[str, Any] = {
        "title": title,
        "primary_witness": witness,
        "reprint": reprint,
        "volumes": {},
    }

    vol_dirs = sorted([d for d in texts_dir.iterdir() if d.is_dir()])
    total_matched = 0
    total_files = 0

    summary_rows: list[str] = [
        "# Concordance & Epigraphic Abbreviation Index (*bsdus ming*)\n",
        f"**Primary Witness:** {witness}  ",
        f"**Author:** {author}  \n",
        "| Vol | Volume Name | Total Texts | Matched to Woodblock | Sample Authentic *bsdus ming* |",
        "|:---:|:---|:---:|:---:|:---|",
    ]

    for vol_dir in vol_dirs:
        m_num = re.match(r"^(\d+)", vol_dir.name)
        if not m_num:
            continue
        vol_num = int(m_num.group(1))
        outline_entries = vol_outline.get(vol_num, [])

        matches = match_volume_files(vol_num, vol_dir, outline_entries)
        matched_count = sum(1 for m in matches if m["match_score"] >= 2)
        total_matched += matched_count
        total_files += len(matches)

        sample_bsdus = [m["bsdus_ming_tibetan"] for m in matches if m["bsdus_ming_tibetan"]]
        sample_str = ", ".join(list(dict.fromkeys(sample_bsdus))[:4])

        summary_rows.append(
            f"| {vol_num:02d} | {vol_dir.name} | {len(matches)} | {matched_count} | {sample_str} |"
        )

        master_concordance["volumes"][vol_dir.name] = {
            "volume_number": vol_num,
            "tibetan_letter": TIBETAN_VOLUME_LETTERS.get(vol_num, ("", ""))[1],
            "total_texts": len(matches),
            "matched_texts": matched_count,
            "texts": matches,
        }

    output_json.write_text(json.dumps(master_concordance, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Master concordance written to: {output_json} ({output_json.stat().st_size} bytes)")

    summary_md_text = "\n".join(summary_rows) + f"\n\n**Total Analyzed:** {total_files} texts across {len(vol_dirs)} volumes ({total_matched} strong 1-to-1 matches to original woodblock titles).\n"
    output_md.write_text(summary_md_text, encoding="utf-8")
    print(f"Summary table written to: {output_md}")
    print(f"Done! {total_matched}/{total_files} texts matched.")


if __name__ == "__main__":
    main()
