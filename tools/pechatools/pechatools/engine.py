"""Core typesetting engine for traditional Tibetan pechas and modern books via Typst."""

from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

TEMPLATES_DIR = Path(__file__).parent / "templates"


@dataclass
class PechaDocument:
    """Represents a discrete text to be typeset."""
    title_tibetan: str
    body_paragraphs: list[str]
    text_id: str = ""
    bsdus_ming: str = ""
    volume_letter: str = "ཀ"
    cipher_text: str | None = None
    extra_metadata: dict[str, str] = field(default_factory=dict)


class PechaEngine:
    """Orchestrates Tibetan text chunking, Typst document generation, and compilation."""

    def __init__(self, templates_dir: Path | None = None) -> None:
        self.templates_dir = templates_dir or TEMPLATES_DIR

    @staticmethod
    def find_split_point(text: str, target_len: int) -> int:
        """Finds the best sentence or clause boundary (shad / tsheg) near target_len."""
        if len(text) <= target_len:
            return len(text)

        window_start = max(0, target_len - 60)
        window_end = min(len(text), target_len + 60)
        window = text[window_start:window_end]

        delimiters = ["༔", "། །", "།", "་ "]
        for delim in delimiters:
            matches = [m.end() for m in re.finditer(re.escape(delim), window)]
            if matches:
                # Find match closest to target offset
                best = min(matches, key=lambda pos: abs((window_start + pos) - target_len))
                return window_start + best

        # Fallback to nearest tsheg
        tsheg_pos = text.rfind("་", window_start, window_end)
        if tsheg_pos != -1:
            return tsheg_pos + 1

        return target_len

    def chunk_pecha_text(
        self,
        paragraphs: list[str],
        target_intro_4: int = 330,
        target_intro_5: int = 420,
    ) -> tuple[str, str, list[str]]:
        """Partitions body text into:
        1. intro_4 (strictly 4 lines for Leaf 2a, ~330 chars)
        2. intro_5 (strictly 5 lines for Leaf 2b, ~420 chars)
        3. rest_paras (standard 6-line leaves, Leaf 3a+)
        """
        full_text = "\n\n".join(p.strip() for p in paragraphs if p.strip())
        if not full_text:
            return "", "", []

        # Split 1: Intro 4 lines (Leaf 2a)
        split1 = self.find_split_point(full_text, target_intro_4)
        intro_4 = full_text[:split1].strip()
        remaining = full_text[split1:].strip()

        # Split 2: Intro 5 lines (Leaf 2b)
        if remaining:
            split2 = self.find_split_point(remaining, target_intro_5)
            intro_5 = remaining[:split2].strip()
            rest_text = remaining[split2:].strip()
        else:
            intro_5 = ""
            rest_text = ""

        rest_paras = [p.strip() for p in rest_text.split("\n\n") if p.strip()]
        return intro_4, intro_5, rest_paras

    def get_common_root(self, other_path: Path) -> Path:
        """Finds the deepest common ancestor directory between templates_dir and other_path."""
        tpl_parts = self.templates_dir.resolve().parts
        other_parts = other_path.resolve().parts
        common: list[str] = []
        for a, b in zip(tpl_parts, other_parts):
            if a == b:
                common.append(a)
            else:
                break
        return Path(*common) if common else Path("/")

    def render_pecha_typst(
        self,
        documents: list[PechaDocument],
        volume_title: str = "Tibetan Pecha Edition",
        volume_letter: str = "ཀ",
        root_dir: Path | None = None,
    ) -> str:
        """Generates a complete Typst source code conforming to authentic 19th-century woodblock pechas."""
        pecha_template_path = (self.templates_dir / "pecha_template.typ").resolve()
        if root_dir:
            try:
                rel = pecha_template_path.relative_to(root_dir.resolve())
                import_str = "/" + str(rel).replace("\\", "/")
            except ValueError:
                import_str = str(pecha_template_path).replace("\\", "/")
        else:
            import_str = str(pecha_template_path).replace("\\", "/")

        lines: list[str] = [
            f'#import "{import_str}": *',
            "",
            f'#show: pecha_edition.with(volume_letter: "{volume_letter}", volume_title: "{volume_title}")',
            "",
        ]

        for doc in documents:
            title_escaped = doc.title_tibetan.replace('"', '\\"')
            bsdus_escaped = doc.bsdus_ming.replace('"', '\\"')
            cipher_arg = f'dakini_text: "{doc.cipher_text}"' if doc.cipher_text else ""

            # 1. Leaf 1b (Title Leaf)
            if cipher_arg:
                lines.append(
                    f'#pecha_title_leaf(title_text: "{title_escaped}", bsdus_ming: "{bsdus_escaped}", {cipher_arg})'
                )
            else:
                lines.append(
                    f'#pecha_title_leaf(title_text: "{title_escaped}", bsdus_ming: "{bsdus_escaped}")'
                )
            lines.append("")

            # Chunk paragraphs for 4-phase woodblock leaf calibration
            intro_4, intro_5, rest_paras = self.chunk_pecha_text(doc.body_paragraphs)

            # 2. Leaf 2a (Introductory 4 lines)
            if intro_4:
                lines.append(
                    f'#pecha_intro_leaf_4(bsdus_ming: "{bsdus_escaped}")[\n{intro_4}\n]'
                )
                lines.append("")

            # 3. Leaf 2b (Introductory 5 lines)
            if intro_5:
                lines.append(
                    f'#pecha_intro_leaf_5(bsdus_ming: "{bsdus_escaped}")[\n{intro_5}\n]'
                )
                lines.append("")

            # 4. Leaf 3a onwards (Standard 6-line leaves)
            for para in rest_paras:
                lines.append(para)
                lines.append("")

        return "\n".join(lines)

    def render_book_typst(
        self,
        documents: list[PechaDocument],
        volume_title: str = "Tibetan Book Edition",
        volume_letter: str = "ཀ",
        root_dir: Path | None = None,
    ) -> str:
        """Generates a modern Western A4 / tablet reading edition source code in Typst."""
        book_template_path = (self.templates_dir / "book_template.typ").resolve()
        if root_dir:
            try:
                rel = book_template_path.relative_to(root_dir.resolve())
                import_str = "/" + str(rel).replace("\\", "/")
            except ValueError:
                import_str = str(book_template_path).replace("\\", "/")
        else:
            import_str = str(book_template_path).replace("\\", "/")

        lines: list[str] = [
            f'#import "{import_str}": *',
            "",
            f'#show: book_edition.with(volume_letter: "{volume_letter}", volume_title: "{volume_title}")',
            "",
        ]

        for i, doc in enumerate(documents):
            title_escaped = doc.title_tibetan.replace('"', '\\"')
            bsdus_escaped = doc.bsdus_ming.replace('"', '\\"')
            cipher_arg = f'dakini_text: "{doc.cipher_text}"' if doc.cipher_text else ""

            if i > 0:
                lines.append("#pagebreak()")
                lines.append("")

            if cipher_arg:
                lines.append(
                    f'#book_heading(title_text: "{title_escaped}", text_id: "{doc.text_id}", bsdus_ming: "{bsdus_escaped}", {cipher_arg})'
                )
            else:
                lines.append(
                    f'#book_heading(title_text: "{title_escaped}", text_id: "{doc.text_id}", bsdus_ming: "{bsdus_escaped}")'
                )
            lines.append("")

            for para in doc.body_paragraphs:
                lines.append(para)
                lines.append("")

        return "\n".join(lines)

    def compile(
        self,
        typst_source_path: Path,
        output_pdf_path: Path,
        root_dir: Path | None = None,
    ) -> bool:
        """Compiles a Typst source file to PDF."""
        typst_bin = shutil.which("typst")
        if not typst_bin:
            raise RuntimeError("typst binary not found on PATH. Please install Typst.")

        output_pdf_path.parent.mkdir(parents=True, exist_ok=True)
        effective_root = root_dir or self.get_common_root(typst_source_path)

        cmd = [
            typst_bin,
            "compile",
            "--root",
            str(effective_root.resolve()),
            str(typst_source_path.resolve()),
            str(output_pdf_path.resolve()),
        ]

        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            print(f"Typst compilation failed:\n{proc.stderr}")
            return False
        return True
