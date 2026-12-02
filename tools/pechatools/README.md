# pechatools

Publication-grade Tibetan woodblock pecha (*dpe cha*) and modern book typesetting engine via Typst.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

## Overview

`pechatools` provides an automated, authentic typesetting system implementing 19th-century Tibetan xylograph (*shing par*) woodblock layout rules as preserved in classic Derge and Nyag-rong block prints.

### Key Features

1. **Authentic 4-Phase Woodblock Geometry:**
   - **Leaf 1b (Title Leaf):** Double vermilion border rules, flanking lineage master niches (`སྐུ་བརྙན`), strictly 1 centered title line.
   - **Leaf 2a (Intro 1):** Flanking lineage niches, framed compartment, strictly 4 lines.
   - **Leaf 2b (Intro 2):** Flanking lineage niches, framed compartment, strictly 5 lines.
   - **Leaf 3a+ (Standard Leaves):** Niches vanish, text expands to full width ($302\text{ mm}$), strictly 6 lines filling the page from top to bottom.
2. **Rotated Vertical Spine Marginalia:**
   - Left margin ($-90^\circ$): Dynamic text-relative foliation resetting on new texts (`ཀ · [bsdus ming] · [leaf] གཡོན` / `[bsdus ming] · [leaf] གཡས`).
   - Right margin ($90^\circ$): Cumulative volume leaf numbers (`ཀ · [p_global]`).
3. **Strict 6-Line Cadence:**
   - Calibrated leading and inter-paragraph spacing prevents text crowding while eliminating blank bottom leaf margins.
4. **Modern Book Mode:**
   - Typesets Tibetan texts into modern Western A4 / tablet editions with running Tibetan headers and native Tibetan numerals.

## Installation

```bash
uv pip install -e .
```

Requires [Typst](https://typst.app/) installed on PATH.

## CLI Usage

### Typeset a Text in Authentic 4-Phase Pecha Mode:
```bash
pecha-typeset examples/shes_rab_snying_po.md -o output/heart_sutra_pecha.pdf --mode pecha --bsdus-ming "ཤེར་སྙིང་"
```

### Typeset a Text in Modern Book Mode:
```bash
pecha-typeset examples/shes_rab_snying_po.md -o output/heart_sutra_book.pdf --mode book --bsdus-ming "ཤེར་སྙིང་"
```

## Python API

```python
from pathlib import Path
from pechatools import PechaEngine, PechaDocument

doc = PechaDocument(
    title_tibetan="༄༅༅། །འཕགས་པ་ཤེས་རབ་ཀྱི་ཕ་རོལ་ཏུ་ཕྱིན་པའི་སྙིང་པོ་བཞུགས་སོ། །",
    body_paragraphs=["རྒྱ་གར་སྐད་དུ...", "འདི་སྐད་བདག་གིས་..."],
    bsdus_ming="ཤེར་སྙིང་",
    volume_letter="ཀ",
)

engine = PechaEngine()
typst_src = engine.render_pecha_typst([doc])
engine.compile(Path("output/doc.typ"), Path("output/doc.pdf"))
```

## License

MIT License. Copyright (c) 2026 pechatools contributors & Antigravity.
