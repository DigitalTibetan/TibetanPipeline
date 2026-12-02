# TibetanPipeline

A modular, author-agnostic pipeline for Tibetan textual scholarship: converting legacy Sambhota/Dedris PDFs and WordPerfect/DOC archives into Unicode Markdown, building woodblock concordances, generating OpenType epigraphic fonts, and typesetting publication-grade woodblock *pecha* and modern book PDFs.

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
│   └── pechatools/            # Stage 5: Typst woodblock pecha & A4 book typesetting (pecha-typeset, pecha-corpus)
│
├── fonts/                     # [PUBLIC / SIL OFL 1.1]
│   └── dakini-script/         # DakiniScript-Regular.otf + potrace vectorization builder & PNG glyphs
│
├── corpora/                   # [RECIPES] Author/collection manifests (corpus.toml) & manual overrides
│   └── lerab-lingpa/          # Lerab Lingpa pipeline recipe
│
├── research/                  # [PRIVATE / GITIGNORED] Epigraphic monograph & plates
└── outputs/                   # [GENERATED / GITIGNORED] Reproducible stage outputs (case-by-case license)
    └── <corpus_id>/
        ├── 01_markdown/       # Converted Unicode Markdown, extracted cipher PNGs, dakini_catalog.json
        ├── 02_concordance/    # concordance.json & concordance_summary.md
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

---

## Quick Start

From the `TibetanPipeline` root:

```bash
# Install workspace packages and Python dependencies
uv sync

# Verify CLI tools
uv run tiblegenc-convert --help
uv run tibetan-concordance --help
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
- **Corpora Inputs & Outputs (`inputs/*`, `outputs/*`, `research/*`):** Gitignored; governed by per-source archival and lineage restrictions.
