# TibetanPipeline

A modular, author-agnostic pipeline for Tibetan textual scholarship: converting legacy Sambhota/Dedris PDFs and WordPerfect/DOC archives into Unicode Markdown, building woodblock concordances, running woodblock/pecha OCR and dual-OCR proofreading comparison, generating OpenType epigraphic fonts, and typesetting publication-grade woodblock *pecha* and modern book PDFs.

---

## Architecture & Design Decisions

The workspace separates **immutable inputs**, **public MIT tools**, **open fonts**, **corpus recipes**, and **reproducible outputs** so that licensing boundaries and author-specific data never leak into general-purpose tooling:

```text
TibetanPipeline/
├── inputs/                    # [IMMUTABLE / GITIGNORED] Per-source raw archives (unknown/private licenses)
│   └── lerab-lingpa/          # Symlink -> ../LerabLingpaSourceMaterial
│
├── tools/                     # [PUBLIC / MIT LICENSE] Author-agnostic uv workspace packages
│   ├── tiblegenc/             # Stage 1: Legacy Sambhota PDF/DOC -> Unicode Markdown + cipher extraction
│   ├── tibetan-concordance/   # Stage 2: Woodblock outline matching & bsdus ming concordance
│   ├── tibetan-ocr/           # Stage 3 (+ proofreading comparison): Woodblock/pecha OCR (BDRC Yigdzin & ONNX) & dual-OCR diff review
│   └── pechatools/            # Stage 5: Typst woodblock pecha & A4 book typesetting (pecha-typeset, pecha-corpus)
│
├── fonts/                     # [PUBLIC / SIL OFL 1.1]
│   └── dakini-script/         # DakiniScript-Regular.otf + potrace vectorization builder & PNG glyphs
│
├── corpora/                   # [RECIPES] Author/collection manifests (corpus.toml) & manual overrides
│   └── lerab-lingpa/          # Lerab Lingpa pipeline recipe
│
├── plan/                      # Architecture plans & pipeline roadmap (001-automatic-proofreading.md)
├── research/                  # [PRIVATE / GITIGNORED] Epigraphic monograph & plates
└── outputs/                   # [GENERATED / GITIGNORED] Reproducible stage outputs (case-by-case license)
    └── <corpus_id>/
        ├── 01_markdown/       # Converted Unicode Markdown, extracted cipher PNGs, dakini_catalog.json
        ├── 02_concordance/    # concordance.json & concordance_summary.md
        ├── 03_ocr/            # Resumable pages.jsonl, PAGE-XML, and witness.md (<small> yig chung)
        ├── 04_proofread/      # Syllable-aligned diff reports, HTML review dashboards, and line crops
        └── 05_editions/       # Compiled .typ and .pdf editions
```

### Key Design Decisions
1. **Immutable `inputs/`:** Raw woodblock scans, legacy PDFs, and DOC files are never modified or mixed with scripts. Each collection links or points to its external archive via `corpora/<author>/corpus.toml`.
2. **Author-agnostic `tools/`:** All tools accept `--corpus <corpus.toml>` (or explicit CLI flags) rather than hardcoding author paths, allowing new authors and future stages (e.g., woodblock OCR proofreading, summarization, translation) to plug in cleanly.
3. **Clear licensing boundaries:**
   - `tools/*`: **MIT** (public, reusable).
   - `fonts/dakini-script`: **SIL OFL 1.1** (public).
   - `inputs/*`: **Unpublished / per-source** (gitignored).
   - `outputs/*`: **Reproducible / case-by-case** (gitignored by default).
4. **Reproducible font build:** `fonts/dakini-script/src/build_dakini_font.py` deterministically rebuilds `fonts/dakini-script/DakiniScript-Regular.otf` from the 58 exemplar PNGs in `fonts/dakini-script/src/glyphs/`.

---

## External Dependencies

Ensure the following system binaries are installed and available on `PATH`:

| Dependency | Required By | Purpose |
| :--- | :--- | :--- |
| **`uv`** | Workspace | Python environment & workspace dependency management (`>=3.11`) |
| **`typst`** | `pechatools` (`pecha-typeset`, `pecha-corpus`) | Compiles generated `.typ` files into pecha and book PDFs |
| **`potrace`** | `fonts/dakini-script/src/build_dakini_font.py` | Vectorizes glyph PNGs into SVG paths for CFF OpenType compilation |
| **`Noto Serif Tibetan`** (or Tibetan system font) | `typst` | Base Tibetan script rendering in Typst templates |
| **`fontconfig` (`fc-cache`)** | `build_dakini_font.py --install` (optional) | Refreshes local font cache when installing to `~/.local/share/fonts` |
| **`tesseract`** | `tibetan-ocr` (optional) | OCR of rotated Arabic reprint page numbers in pecha margins |

> **Optional GPU / OCR extras:** Base `uv sync` installs lightweight workspace dependencies only. To enable Stage 3 OCR backends and proofreading comparison, install optional extras via `uv sync --extra ocr-all` (or individually with `--extra ocr-onnx` / `--extra ocr-yigdzin`). Pretrained BDRC weights are downloaded at runtime to local cache (`HF_HOME` / `~/.cache/tibetan-pipeline/onnx/`) and are never committed.

---

## Quick Start

From the `TibetanPipeline` root:

```bash
# Install workspace packages (add --extra ocr-all for Stage 3/4 OCR & proofreading)
uv sync
uv sync --extra ocr-all

# Verify CLI tools
uv run tiblegenc-convert --help
uv run tibetan-concordance --help
uv run tibetan-ocr --help
uv run tibetan-ocr-compare --help
uv run tibetan-ocr-bench --help
uv run pecha-corpus --help
uv run pecha-typeset --help
```

### Run the Lerab Lingpa Pipeline

Make sure `inputs/lerab-lingpa` points to `../LerabLingpaSourceMaterial` (symlinked or mounted), then run:

```bash
# Stage 1: Convert legacy PDFs/DOCs -> Unicode Markdown & Dakini cipher catalog
uv run tiblegenc-convert --corpus corpora/lerab-lingpa/corpus.toml

# Stage 2: Build concordance & bsdus ming index
uv run tibetan-concordance --corpus corpora/lerab-lingpa/corpus.toml

# Stage 3: OCR woodblock/pecha witness (dual BDRC Yigdzin + ONNX backends, resumable)
uv run tibetan-ocr --corpus corpora/lerab-lingpa/corpus.toml --volume 14 --pages 444-467 --backend both

# Stage 4 (preview): Compare Stage 1 typed Markdown against Stage 3 OCR witness
uv run tibetan-ocr-compare \
  --typed-md <stage1_md> \
  --ocr-dir outputs/lerab-lingpa/03_ocr/<volume> \
  --output-dir outputs/lerab-lingpa/04_proofread/<text>

# Stage 5: Typeset Volume 01 (Ka)
uv run pecha-corpus --corpus corpora/lerab-lingpa/corpus.toml --volume "01 - Ka" --mode pecha
uv run pecha-corpus --corpus corpora/lerab-lingpa/corpus.toml --volume "01 - Ka" --mode book
```

### Rebuild the Dakini Script Font

```bash
uv run python fonts/dakini-script/src/build_dakini_font.py
# Outputs: fonts/dakini-script/DakiniScript-Regular.otf
# Pass --install to also copy to ~/.local/share/fonts and run fc-cache
```

---

## License

- **Pipeline & Tools (`tools/*`):** Licensed under the [MIT License](LICENSE) (see also per-package `LICENSE` files in `tools/`).
- **Dakini Script Font (`fonts/dakini-script/*`):** Licensed under the [SIL Open Font License 1.1](fonts/dakini-script/OFL.txt).
- **Pretrained OCR Models (fetched at runtime):** Upstream BDRC weights follow their respective licenses (`BDRC/tibetan-ocr` Yigdzin 1: Apache-2.0; `BDRC/PhotiLines_v2` & `BDRC/Woodblock2b`: CC-BY-4.0).
- **Corpora Inputs & Outputs (`inputs/*`, `outputs/*`, `research/*`):** Gitignored; governed by per-source archival and lineage restrictions.
