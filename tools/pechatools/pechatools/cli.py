"""Command-line interface for pechatools."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .engine import PechaDocument, PechaEngine


def parse_markdown_file(file_path: Path) -> tuple[str, list[str]]:
    """Simple parser extracting the first heading as title and subsequent lines as paragraphs."""
    content = file_path.read_text(encoding="utf-8")
    lines = content.splitlines()

    title = ""
    paragraphs: list[str] = []
    current_para: list[str] = []

    for line in lines:
        stripped = line.strip()
        if not stripped:
            if current_para:
                paragraphs.append(" ".join(current_para))
                current_para = []
            continue

        if stripped.startswith("#") and not title:
            title = stripped.lstrip("#").strip()
            continue

        current_para.append(stripped)

    if current_para:
        paragraphs.append(" ".join(current_para))

    if not title and paragraphs:
        title = paragraphs.pop(0)

    return title, paragraphs


def main() -> None:
    parser = argparse.ArgumentParser(
        description="pechatools: Typeset Tibetan texts into traditional pechas or books via Typst."
    )
    parser.add_argument("input", type=Path, help="Input markdown text file")
    parser.add_argument("-o", "--output", type=Path, default=None, help="Output PDF path")
    parser.add_argument("--mode", choices=["pecha", "book"], default="pecha", help="Output layout format")
    parser.add_argument("--volume-letter", default="ཀ", help="Tibetan volume consonant (e.g. ཀ, ཁ, ག)")
    parser.add_argument("--volume-title", default="Tibetan Edition", help="Volume title string")
    parser.add_argument("--bsdus-ming", default="", help="Abbreviated margin title (bsdus ming)")
    parser.add_argument("--cipher-text", default=None, help="Optional cipher banner text")
    parser.add_argument("--root-dir", type=Path, default=None, help="Root directory for Typst imports")

    args = parser.parse_args()

    input_path = args.input.resolve()
    if not input_path.exists():
        sys.exit(f"Error: Input file '{input_path}' not found.")

    output_path = args.output
    if not output_path:
        output_path = input_path.with_name(f"{input_path.stem}_{args.mode}.pdf")
    output_path = output_path.resolve()

    title, paragraphs = parse_markdown_file(input_path)
    bsdus = args.bsdus_ming or (title[:8] if title else "གསུང་འབུམ")

    doc = PechaDocument(
        title_tibetan=title,
        body_paragraphs=paragraphs,
        text_id=input_path.stem,
        bsdus_ming=bsdus,
        volume_letter=args.volume_letter,
        cipher_text=args.cipher_text,
    )

    typ_file = output_path.with_suffix(".typ")

    engine = PechaEngine()
    root_dir = args.root_dir or engine.get_common_root(typ_file)

    if args.mode == "pecha":
        typst_src = engine.render_pecha_typst(
            [doc],
            volume_title=args.volume_title,
            volume_letter=args.volume_letter,
            root_dir=root_dir,
        )
    else:
        typst_src = engine.render_book_typst(
            [doc],
            volume_title=args.volume_title,
            volume_letter=args.volume_letter,
            root_dir=root_dir,
        )

    typ_file.write_text(typst_src, encoding="utf-8")
    print(f"Generated Typst source at: {typ_file}")

    print(f"Compiling PDF via Typst ({args.mode} mode)...")
    success = engine.compile(typ_file, output_path, root_dir=root_dir)
    if success:
        print(f"SUCCESS: Generated {output_path} ({output_path.stat().st_size / 1024:.1f} KB)")
    else:
        sys.exit(1)


if __name__ == "__main__":
    main()
