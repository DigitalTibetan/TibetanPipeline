"""Corpus Typesetting Engine for Tertön Sogyal Lerab Lingpa's Collected Works.

Converts Unicode Tibetan Markdown texts into publication-grade PDFs via Typst.
Supports:
1. Traditional Oblong Pecha Format (380mm x 105mm pothi leaves with vermilion borders and Tibetan foliation).
2. Modern Western Book / Tablet Edition (A4 portrait format with Tibetan running headers and numerals).
3. Scalable OpenType rendering of authentic Dakini script ciphers (via DakiniScript-Regular.otf).
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

TEMPLATES_DIR = (Path(__file__).parent / "templates").resolve()


def load_concordance(concordance_path: Path | None) -> dict[str, dict[str, str]]:
    """Loads concordance.json and returns a mapping from (volume_dir/filename) -> metadata."""
    if not concordance_path or not concordance_path.exists():
        return {}
    try:
        data = json.loads(concordance_path.read_text(encoding="utf-8"))
        mapping: dict[str, dict[str, str]] = {}
        for vol_key, vol_data in data.get("volumes", {}).items():
            for text_info in vol_data.get("texts", []):
                fn = text_info.get("filename", "")
                key = f"{vol_key}/{fn}"
                mapping[key] = {
                    "bsdus_ming_tibetan": text_info.get("bsdus_ming_tibetan", ""),
                    "bsdus_ming_wylie": text_info.get("bsdus_ming_wylie", ""),
                    "woodblock_pages": text_info.get("woodblock_pages", ""),
                }
        return mapping
    except Exception:
        return {}

# Volume directory name -> Tibetan volume letter
VOLUME_TIBETAN_LETTERS: dict[str, str] = {
    "01 - Ka": "ཀ",
    "02 - Kha": "ཁ",
    "03 - Ga": "ག",
    "04 - Nga": "ང",
    "05 - Ca": "ཅ",
    "06 - Cha": "ཆ",
    "07 - Ja": "ཇ",
    "08 - Nya": "ཉ",
    "09 - Ta": "ཏ",
    "10 - Tha": "ཐ",
    "11 - Da": "ད",
    "12 - Na": "ན",
    "13 - Pa": "པ",
    "14 - Pha": "ཕ",
    "15 - Ba": "བ",
    "16 - Ma": "མ",
    "17 - Tsa": "ཙ",
    "18 - Tsha": "ཚ",
    "19 - Dza": "ཛ",
    "20 - Wa": "ཝ",
    "21 - Karchak": "དཀར་ཆག",
}

# Deciphered multi-syllable banner ciphers with authentic PUA vector sequences
DECIPHERED_CIPHERS: dict[str, dict[str, str]] = {
    "63db4477195a": {
        "pua": "\\u{E010}\\u{E001}\\u{E012}\\u{E011}",
        "tibetan": "བླ་མ་དངོས་གྲུབ",
        "wylie": "bla ma dngos grub",
    },
    "747513e88f86": {
        "pua": "\\u{E010}\\u{E001}\\u{E012}\\u{E011}\\u{E000}",
        "tibetan": "བླ་མ་དངོས་གྲུབ༔",
        "wylie": "bla ma dngos grub:",
    },
    "d7c7aa16e79d": {
        "pua": "\\u{E013}\\u{E014}\\u{E02A}\\u{E02B}\\u{E02C}\\u{E000}",
        "tibetan": "ཤྲཱི་བཛྲ་པཱ་ཎི་ཡེ༔",
        "wylie": "śrī vajra pā ṇi ye:",
    },
    "8d81c99d3003": {
        "pua": "\\u{E013}\\u{E014}\\u{E02A}\\u{E02D}\\u{E000}",
        "tibetan": "ཤྲཱི་བཛྲ་པཱ་ཎི་ཡེ༔",
        "wylie": "śrī vajra pā ṇiye:",
    },
    "e5704d2703ae": {
        "pua": "\\u{E018}\\u{E019}\\u{E01A}\\u{E01E}\\u{E01B}",
        "tibetan": "གུ་རུ་སྤྲུལ་པའི་སྐུ",
        "wylie": "gu ru sprul pa'i sku",
    },
    "8c2cd8606f6d": {
        "pua": "\\u{E018}\\u{E019}\\u{E01A}\\u{E01E}\\u{E01B}",
        "tibetan": "གུ་རུ་སྤྲུལ་པའི་སྐུ",
        "wylie": "gu ru sprul pa'i sku",
    },
    "7dbfc4c4a6e5": {
        "pua": "\\u{E013}\\u{E015}\\u{E016}\\u{E017}\\u{E014}\\u{E009}\\u{E000}",
        "tibetan": "ཤྲཱི་པདྨ་ཀྲོ་དྷཱ་བཛྲ་ཡ༔",
        "wylie": "śrī padma kro dhā vajra ya:",
    },
    "190fe0376348": {
        "pua": "\\u{E029}\\u{E000} \\u{E010}\\u{E001}\\u{E02E}\\u{E02F} \\u{E01C}\\u{E01D}\\u{E01E} \\u{E01F}\\u{E020}\\u{E021}\\u{E022} \\u{E023}\\u{E024}\\u{E025}\\u{E026} \\u{E000} \\u{E027}\\u{E000}",
        "tibetan": "ཨོཾ༔ བླ་མ་ཡི་དམ་དབྱེར་མེད་པའི་ཟབ་ཏིག་ཉམས་ལེན་གྱི་མཐིལ་བཞུགས་སོ༔ གུཧྱ༔",
        "wylie": "oṃ: bla ma yi dam dbyer med pa'i zab tig nyams len gyi mthil bzhugs so: guhya:",
    },
    "fe9d0cefcbe9": {
        "pua": "\\u{E028} \\u{E013}\\u{E014}\\u{E02A}\\u{E02B}\\u{E02C}\\u{E000}",
        "tibetan": "ན་མ་ཤྲཱི་བཛྲ་པཱ་ཎི་ཡེ༔",
        "wylie": "nama śrī vajra pā ṇi ye:",
    },
}


def load_catalog_punctuation(catalog_path: Path | None) -> set[str]:
    """Loads image catalog and returns set of image hashes corresponding to punctuation/delimiters."""
    if not catalog_path or not catalog_path.exists():
        return set()
    with open(catalog_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    punct_hashes = set()
    for hid, info in data.items():
        w = info.get("width", 0)
        h = info.get("height", 0)
        # Small glyphs are legacy font glyphs for tsheg, gter-tsheg, or shad
        if w <= 95 and h <= 95:
            punct_hashes.add(hid)
    return punct_hashes


class TextDocument:
    """Represents a single parsed Tibetan text from the collection."""

    def __init__(
        self,
        file_path: Path,
        punct_hashes: set[str],
        concordance_map: dict[str, dict[str, str]] | None = None,
        workspace_root: Path | None = None,
    ) -> None:
        self.file_path = file_path
        self.workspace_root = workspace_root
        self.text_id = file_path.stem
        self.volume_name = file_path.parent.name
        self.punct_hashes = punct_hashes
        self.title_tibetan = ""
        self.bsdus_ming = ""
        self.woodblock_pages = ""

        if concordance_map:
            key = f"{self.volume_name}/{file_path.name}"
            if key in concordance_map:
                self.bsdus_ming = concordance_map[key].get("bsdus_ming_tibetan", "")
                self.woodblock_pages = concordance_map[key].get("woodblock_pages", "")

        self.banner_dakini_code: str | None = None
        self.banner_dakini_tibetan: str = ""
        self.banner_image_path: str | None = None
        self.body_paragraphs: list[str] = []
        self._parse()

    def _parse(self) -> None:
        raw = self.file_path.read_text(encoding="utf-8")
        lines = raw.splitlines()

        content_lines: list[str] = []
        in_frontmatter = True
        found_heading_banner = False

        img_pattern = re.compile(r"!\[dakini\]\((.*?dakini_([a-f0-9]+)\.png)\)")

        for line in lines:
            stripped = line.strip()
            # Skip initial metadata headers: # A-01, **Volume:** ..., ---
            if in_frontmatter:
                if stripped.startswith("#") or stripped.startswith("**Volume") or stripped == "---":
                    continue
                if not stripped:
                    continue
                in_frontmatter = False

            if not stripped:
                content_lines.append("")
                continue

            # Check for Dakini banner image at top of text
            m_img = img_pattern.search(stripped)
            if m_img and not found_heading_banner and len(content_lines) < 8:
                img_rel, hid = m_img.group(1), m_img.group(2)
                if hid in DECIPHERED_CIPHERS:
                    self.banner_dakini_code = DECIPHERED_CIPHERS[hid]["pua"]
                    self.banner_dakini_tibetan = DECIPHERED_CIPHERS[hid].get("tibetan", "")
                    found_heading_banner = True
                    continue
                elif hid not in self.punct_hashes:
                    # Wide or distinctive banner image
                    abs_img_path = (self.file_path.parent / img_rel).resolve()
                    if abs_img_path.exists():
                        if self.workspace_root and abs_img_path.is_relative_to(self.workspace_root):
                            rel_path = abs_img_path.relative_to(self.workspace_root)
                            self.banner_image_path = f"/{rel_path.as_posix()}"
                        else:
                            self.banner_image_path = abs_img_path.as_posix()
                        found_heading_banner = True
                        continue

            # Normalize inline punctuation images to Unicode gter-tsheg
            def _sub_img(match: re.Match[str]) -> str:
                h = match.group(2)
                if h in self.punct_hashes:
                    return "༔ "
                if h in DECIPHERED_CIPHERS:
                    tib_text = DECIPHERED_CIPHERS[h].get("tibetan", "")
                    if tib_text:
                        return f' #text(font: "Dakini Script")[{tib_text}] '
                    pua_code = DECIPHERED_CIPHERS[h]["pua"]
                    return f' #text(font: "Dakini Script")[{pua_code}] '
                return ""

            cleaned_line = img_pattern.sub(_sub_img, stripped)
            # Remove redundant repeated delimiters
            cleaned_line = re.sub(r"༔\s*༔+", "༔", cleaned_line)
            cleaned_line = re.sub(r"([༔།])\s*([༔།])", r"\1", cleaned_line)
            cleaned_line = cleaned_line.strip()
            if cleaned_line:
                content_lines.append(cleaned_line)

        # Identify Title: Find the first substantial Tibetan line (len > 8, not just delimiters)
        body_start_idx = 0
        for idx, line in enumerate(content_lines):
            l_clean = re.sub(r"[\s༔།༎༴]", "", line)
            if len(l_clean) < 4:
                continue
            if not self.title_tibetan:
                if any(w in line for w in ("བཞུགས་སོ", "བཞུགས", "དབུའོ", "གསུངས", "རྒྱ་རྒྱ་རྒྱ")):
                    self.title_tibetan = line
                    body_start_idx = idx + 1
                    break
                elif len(l_clean) >= 6:
                    self.title_tibetan = line
                    body_start_idx = idx + 1
                    break

        if not self.title_tibetan:
            self.title_tibetan = f"Text {self.text_id}"

        # Clean title text
        self.title_tibetan = re.sub(r"^[༔\s]+", "", self.title_tibetan)
        self.title_tibetan = re.sub(r"[༔\s]+$", "", self.title_tibetan)
        if not self.title_tibetan.endswith(("།", "༎")):
            self.title_tibetan += "༔"

        # Collect body paragraphs, filtering isolated delimiters
        cur_para: list[str] = []
        for line in content_lines[body_start_idx:]:
            l_clean = re.sub(r"[\s༔།༎༴]", "", line)
            # If line is purely a delimiter mark, attach it to current paragraph or skip
            if len(l_clean) == 0:
                if cur_para and not cur_para[-1].endswith(("༔", "།", "༎")):
                    cur_para[-1] += "༔"
                continue

            cur_para.append(line)
            # Paragraph chunking if line ends with terminal punctuation and is reasonably long
            if line.endswith(("།", "༎", "༔")) and len(" ".join(cur_para)) > 280:
                self.body_paragraphs.append(" ".join(cur_para))
                cur_para = []

        if cur_para:
            self.body_paragraphs.append(" ".join(cur_para))


def find_split_point(text: str, target: int, min_pos: int, max_pos: int) -> int:
    """Finds natural Tibetan sentence boundary (gter-tsheg, shad, tsheg) closest to target."""
    best_idx = -1
    best_dist = 999999
    delimiters = ("༔", "༎", "།")
    for i in range(min(len(text), max_pos), max(0, min_pos) - 1, -1):
        if text[i - 1] in delimiters:
            dist = abs(i - target)
            if dist < best_dist:
                best_dist = dist
                best_idx = i
    if best_idx != -1:
        return best_idx
    for i in range(min(len(text), max_pos), max(0, min_pos) - 1, -1):
        if text[i - 1] in ("་", " "):
            dist = abs(i - target)
            if dist < best_dist:
                best_dist = dist
                best_idx = i
    return best_idx if best_idx != -1 else min(target, len(text))


def chunk_pecha_text(paragraphs: list[str]) -> tuple[str, str, list[str]]:
    """Chunks text according to authentic 19th-century Tibetan woodblock layout:

    - intro_4: 4 lines inside framed compartment (~300-350 chars)
    - intro_5: 5 lines inside framed compartment (~400-450 chars)
    - rest_paragraphs: remainder of text formatted into paragraphs for 6-line standard leaves
    """
    full_text = " ".join(paragraphs).strip()
    if not full_text:
        return "", "", []

    if len(full_text) < 300:
        return full_text, "", []
    elif len(full_text) < 700:
        idx = find_split_point(full_text, target=len(full_text) // 2, min_pos=150, max_pos=len(full_text) - 50)
        return full_text[:idx].strip(), full_text[idx:].strip(), []

    # Leaf 2a: target ~330 chars
    idx1 = find_split_point(full_text, target=330, min_pos=260, max_pos=380)
    intro_4 = full_text[:idx1].strip()

    remainder1 = full_text[idx1:].strip()
    # Leaf 2b: target ~420 chars
    idx2 = find_split_point(remainder1, target=420, min_pos=340, max_pos=480)
    intro_5 = remainder1[:idx2].strip()

    rest_raw = remainder1[idx2:].strip()
    # Chunk remaining text into clean paragraphs around 350-500 chars on terminal punctuation
    rest_paragraphs: list[str] = []
    cur_pos = 0
    while cur_pos < len(rest_raw):
        rem_len = len(rest_raw) - cur_pos
        if rem_len <= 500:
            rest_paragraphs.append(rest_raw[cur_pos:].strip())
            break
        split_len = find_split_point(rest_raw[cur_pos:], target=420, min_pos=300, max_pos=550)
        chunk = rest_raw[cur_pos : cur_pos + split_len].strip()
        if chunk:
            rest_paragraphs.append(chunk)
        cur_pos += split_len

    return intro_4, intro_5, rest_paragraphs


def generate_volume_typst(
    volume_name: str,
    text_docs: list[TextDocument],
    mode: str = "pecha",
    workspace_root: Path | None = None,
) -> str:
    """Generates complete Typst source code for a volume or collection of texts."""
    vol_letter = VOLUME_TIBETAN_LETTERS.get(volume_name, "ཀ")

    # Paths relative to workspace_root when inside it
    if workspace_root and TEMPLATES_DIR.is_relative_to(workspace_root):
        templates_rel = f"/{TEMPLATES_DIR.relative_to(workspace_root).as_posix()}"
    else:
        templates_rel = TEMPLATES_DIR.as_posix()
    if mode == "pecha":
        typst_lines = [
            f'#import "{templates_rel}/pecha_template.typ": pecha_edition, pecha_title_leaf, pecha_intro_leaf_4, pecha_intro_leaf_5, pecha_heading, dakini',
            f'#show: pecha_edition.with(volume_letter: "{vol_letter}", volume_title: "{volume_name}")',
            "",
        ]
    else:
        typst_lines = [
            f'#import "{templates_rel}/book_template.typ": book_edition, book_heading, dakini',
            f'#show: book_edition.with(volume_letter: "{vol_letter}", volume_title: "{volume_name}")',
            "",
        ]

    for idx, doc in enumerate(text_docs):
        # Heading parameters
        d_tibetan = f'"{doc.banner_dakini_tibetan}"' if doc.banner_dakini_tibetan else '""'
        d_code = f'"{doc.banner_dakini_code}"' if doc.banner_dakini_code else "none"
        img_path = f'"{doc.banner_image_path}"' if doc.banner_image_path else "none"
        title_escaped = doc.title_tibetan.replace('"', '\\"')
        bsdus_escaped = doc.bsdus_ming.replace('"', '\\"')

        if mode == "pecha":
            intro_4, intro_5, rest_paras = chunk_pecha_text(doc.body_paragraphs)
            typst_lines.append(
                f'#pecha_title_leaf(dakini_text: {d_tibetan}, dakini_code: {d_code}, image_path: {img_path}, title_text: "{title_escaped}", bsdus_ming: "{bsdus_escaped}")'
            )
            typst_lines.append("")
            if intro_4:
                intro_4_esc = intro_4.replace("\\", "\\\\").replace("$", "\\$")
                typst_lines.append(f'#pecha_intro_leaf_4(bsdus_ming: "{bsdus_escaped}")[\n{intro_4_esc}\n]')
                typst_lines.append("")
            if intro_5:
                intro_5_esc = intro_5.replace("\\", "\\\\").replace("$", "\\$")
                typst_lines.append(f'#pecha_intro_leaf_5(bsdus_ming: "{bsdus_escaped}")[\n{intro_5_esc}\n]')
                typst_lines.append("")
            for para in rest_paras:
                para_escaped = para.replace("\\", "\\\\").replace("$", "\\$")
                typst_lines.append(para_escaped)
                typst_lines.append("")
        else:
            if idx > 0:
                typst_lines.append("#pagebreak()")
                typst_lines.append("")
            typst_lines.append(
                f'#book_heading(dakini_code: {d_code}, dakini_text: {d_tibetan}, image_path: {img_path}, title_text: "{title_escaped}", text_id: "{doc.text_id}", bsdus_ming: "{bsdus_escaped}")'
            )
            typst_lines.append("")
            for para in doc.body_paragraphs:
                para_escaped = para.replace("\\", "\\\\").replace("$", "\\$")
                typst_lines.append(para_escaped)
                typst_lines.append("")

    return "\n".join(typst_lines)


def compile_typst(typst_file: Path, pdf_file: Path, workspace_root: Path, font_dir: Path | None = None) -> bool:
    """Invokes typst compiler with root and font-path arguments."""
    cmd = [
        "typst",
        "compile",
        "--root",
        str(workspace_root),
    ]
    if font_dir and font_dir.exists():
        cmd.extend(["--font-path", str(font_dir)])
    cmd.extend([str(typst_file), str(pdf_file)])
    try:
        subprocess.run(cmd, capture_output=True, text=True, check=True)
        return True
    except subprocess.CalledProcessError as e:
        print(f"Typst compilation error for {typst_file.name}:", file=sys.stderr)
        print(e.stderr, file=sys.stderr)
        return False


def _resolve_cfg_path(base: Path, value: str | None) -> Path | None:
    if not value:
        return None
    p = Path(value)
    return (p if p.is_absolute() else (base / p)).resolve()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Typesets a Tibetan corpus into Typst pecha or book PDFs."
    )
    parser.add_argument("--corpus", type=Path, default=None, help="Path to corpus.toml recipe file")
    parser.add_argument("--texts-dir", type=Path, default=None, help="Directory of converted markdown volume folders")
    parser.add_argument("--concordance", type=Path, default=None, help="Path to concordance.json")
    parser.add_argument("--catalog", type=Path, default=None, help="Path to dakini_catalog.json")
    parser.add_argument("--font-dir", type=Path, default=None, help="Directory containing OpenType fonts (e.g. DakiniScript-Regular.otf)")
    parser.add_argument("--output-dir", type=Path, default=None, help="Directory for generated .typ and .pdf editions")
    parser.add_argument("--root", type=Path, default=None, help="Typst --root directory (defaults to workspace root)")
    parser.add_argument("--text", type=str, help="Path to single markdown text (e.g. 01 - Ka/A-36.md)")
    parser.add_argument("--volume", type=str, default="01 - Ka", help="Volume name (e.g. '01 - Ka' or '02 - Kha')")
    parser.add_argument("--mode", choices=["pecha", "book"], default="pecha", help="Typesetting layout mode")
    parser.add_argument("--limit", type=int, default=None, help="Limit number of texts in volume (for rapid preview)")
    parser.add_argument("--output", type=str, default=None, help="Custom output PDF path")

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

    workspace_root = (
        args.root.resolve()
        if args.root
        else _resolve_cfg_path(cfg_dir, corpus_sec.get("workspace_root")) or Path.cwd().resolve()
    )
    texts_dir = (
        args.texts_dir.resolve()
        if args.texts_dir
        else _resolve_cfg_path(cfg_dir, paths_sec.get("markdown_texts")) or (Path.cwd() / "texts")
    )
    concordance_path = (
        args.concordance.resolve()
        if args.concordance
        else _resolve_cfg_path(cfg_dir, paths_sec.get("concordance_json"))
    )
    catalog_path = (
        args.catalog.resolve()
        if args.catalog
        else _resolve_cfg_path(cfg_dir, paths_sec.get("dakini_catalog"))
    )
    font_dir = (
        args.font_dir.resolve()
        if args.font_dir
        else _resolve_cfg_path(cfg_dir, corpus_sec.get("font_dir"))
    )
    output_dir = (
        args.output_dir.resolve()
        if args.output_dir
        else _resolve_cfg_path(cfg_dir, paths_sec.get("editions_dir")) or (Path.cwd() / "editions")
    )
    output_dir.mkdir(parents=True, exist_ok=True)

    punct_hashes = load_catalog_punctuation(catalog_path)
    print(f"Loaded {len(punct_hashes)} punctuation/delimiter symbols from catalog.")
    concordance_map = load_concordance(concordance_path)
    print(f"Loaded {len(concordance_map)} concordance entries.")

    if args.text:
        raw_path = Path(args.text)
        if raw_path.is_absolute() and raw_path.exists():
            text_path = raw_path
        elif (Path.cwd() / raw_path).exists():
            text_path = (Path.cwd() / raw_path).resolve()
        elif (texts_dir / raw_path).exists():
            text_path = (texts_dir / raw_path).resolve()
        else:
            print(f"Error: Text file not found: {raw_path}", file=sys.stderr)
            sys.exit(1)

        doc = TextDocument(text_path, punct_hashes, concordance_map=concordance_map, workspace_root=workspace_root)
        vol_name = doc.volume_name
        docs = [doc]
        default_out_name = f"{doc.text_id}_{args.mode}.pdf"
    else:
        vol_name = args.volume
        vol_dir = texts_dir / vol_name
        if not vol_dir.exists():
            print(f"Error: Volume directory not found: {vol_dir}", file=sys.stderr)
            sys.exit(1)

        md_files = sorted(vol_dir.glob("*.md"))
        if args.limit:
            md_files = md_files[: args.limit]

        print(f"Processing {len(md_files)} texts in volume '{vol_name}'...")
        docs = [
            TextDocument(p, punct_hashes, concordance_map=concordance_map, workspace_root=workspace_root)
            for p in md_files
        ]
        clean_vol_name = vol_name.replace(" - ", "_").replace(" ", "_")
        default_out_name = f"Volume_{clean_vol_name}_{args.mode}.pdf"

    # Count deciphered ciphers
    deciphered_count = sum(1 for d in docs if d.banner_dakini_code is not None)
    print(f"Parsed {len(docs)} text(s). Found {deciphered_count} authentic deciphered Dakini script cipher banner(s).")

    typst_code = generate_volume_typst(vol_name, docs, mode=args.mode, workspace_root=workspace_root)
    typ_filename = default_out_name.replace(".pdf", ".typ")
    typ_path = output_dir / typ_filename
    typ_path.write_text(typst_code, encoding="utf-8")
    print(f"Generated Typst source at: {typ_path}")

    pdf_path = Path(args.output) if args.output else output_dir / default_out_name
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    print(f"Compiling PDF via Typst ({args.mode} mode)...")
    ok = compile_typst(typ_path, pdf_path, workspace_root=workspace_root, font_dir=font_dir)
    if ok:
        size_kb = pdf_path.stat().st_size / 1024
        print(f"SUCCESS: Generated {pdf_path} ({size_kb:.1f} KB)")
    else:
        print(f"FAILED to compile {pdf_path}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
