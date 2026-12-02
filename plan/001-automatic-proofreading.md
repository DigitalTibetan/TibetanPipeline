# Plan 001: Automatic Woodblock OCR & Scholarly Proofreading Pipeline

- **Status:** Proposed
- **Scope:** Pipeline Stages 3 (`03_ocr/`) and 4 (`04_proofread/`) — new workspace tools `tools/tibetan-ocr/` and `tools/tibetan-proofread/`
- **First Target Corpus:** Tertön Sogyal Lerab Lingpa (`corpora/lerab-lingpa/`, comparing TBRC W21810 woodblocks against Stage 1 Unicode Markdown)
- **Long-Term Scope:** All future author collections spanning `~/Syncthing/TibetanLibrary/Pechas (PDF, sorted)` (5,218 PDFs across 119 authors) and `~/Syncthing/TibetanLibrary/TibetanTexts/` (~31 author/collection directories of existing typings), supporting both corpora **with** existing typings (Mode A: proofreading) and corpora **without** existing typings (Mode B: OCR-first transcription)

---

## 1. Executive Summary & The Custom OCR Question

> **Should we build a custom OCR engine from scratch (e.g., in PyTorch)?**
> **No — do not build an OCR engine from scratch.** Build a **pluggable OCR and proofreading architecture** anchored on BDRC's open-source pretrained Tibetan models, paired with **dual-engine cross-verification** and an optional **PyTorch/LoRA domain-adaptation flywheel** for stubborn scripts or regional carving hands.

### Why Pretrained BDRC Models + Pluggable Backends Beat From-Scratch PyTorch

| Criterion | Custom PyTorch OCR from Scratch | Pretrained BDRC Models + Pluggable Backends (Recommended) |
| :--- | :--- | :--- |
| **Time to first useful proofreading on Lerab Lingpa** | Months (line-segmentation, synthetic data, training, tuning) | Days (benchmark immediately on local RTX 4070 Ti) |
| **Generalization to 119 future authors** | Poor without massive multi-script training data (Derge, Nyag-rong, Narthang, Bhutanese, *dbu med*, manuscripts) | Strong out-of-the-box: BDRC models are trained across woodblocks, modern prints, *dbu can*, and *dbu med* manuscripts |
| **Baseline Accuracy** | Uncertain; hard to match curated multi-script benchmarks | **BDRC `Yigdzin 1`** (`BDRC/tibetan-ocr`, Apache-2.0): ~1.4% median page CER (~4.0% clean-page mean CER) on BDRC's 1,070-page benchmark |
| **Geometry & Confidence Scores** | Must build layout + line segmentation from scratch | **BDRC ONNX Pipeline** (`buda-base/tibetan-ocr-app`, MIT/Apache-2.0): YOLO/layout + line segmentation + Easter2/CRNN CTC models with exact bounding boxes, PageXML, and per-character confidences |
| **Local Hardware Fit** | High GPU training time | Ideal on local **NVIDIA RTX 4070 Ti (12 GB VRAM)** + 20-thread CPU + 125 GB RAM (`Yigdzin 1` is 810M params ≈ 1.6 GB BF16) |
| **Licensing Alignment** | MIT | Compatible with `TibetanPipeline`'s MIT `tools/` boundary (Apache-2.0 / MIT weights downloaded to external model cache, never committed) |

### Where PyTorch *Does* Belong: The Domain-Adaptation Flywheel

Instead of training from scratch, PyTorch earns its keep in **targeted fine-tuning** when a specific woodblock workshop or manuscript hand yields unusually high OCR error rates:

1. **Free multi-workshop training data from aligned corpora:** Across Lerab Lingpa (17 woodblock volumes / 10,750 pages) and the ~30 additional authors with paired typings in `~/Syncthing/TibetanLibrary/TibetanTexts/` (e.g., Dilgo Khyentse, Jamgon Kongtrul, Jamyang Khyentse Wangpo, Jigme Lingpa, Longchen Rabjam, Mipham, Khenpo Shenga, Rinchen Terdzö, Nyingma Kama), aligning Stage 1 Unicode Markdown to woodblock line crops and keeping high-agreement lines (e.g. OCR vs. typed CER < 2%) automatically harvests tens to hundreds of thousands of clean `(line_image, ground_truth_unicode)` pairs spanning multiple regional carving styles.
2. **Fast local adaptation:** Fine-tuning `Yigdzin 1` via PyTorch LoRA or adapting BDRC's Easter2/CRNN weights (`buda-base/tibetan-ocr-training`) on the RTX 4070 Ti takes hours rather than months and slots into the exact same pluggable `OcrBackend` interface.

### Dual-Engine Cross-Verification (Works With *and* Without Typings)

A single OCR engine cannot reliably distinguish its own misreads from genuine typist errors. Combining two architecturally distinct models solves both corpus modes cleanly:

- **Mode A — Proofreading Mode (Woodblocks + Existing Typed Text — ~30 authors in `TibetanTexts/`, starting with Lerab Lingpa):**
  Run a fast primary pass (yielding page/line geometry and text), align against `01_markdown/texts/`, and **escalate only the ~2–5% discrepancy spans** by cropping the exact woodblock line region and running a second independent OCR model (e.g. CNN-CTC Easter2 + ViT-decoder `Yigdzin 1`, plus optional VLM adjudication for damaged/ambiguous glyphs). When two unrelated vision architectures agree on reading $W$ while the typed text has $T$, error detection precision rises dramatically without spending heavy compute on the ~95% matching text.
- **Mode B — OCR-First Mode (Woodblocks *Without* Existing Typed Text — ~90 remaining authors in `Pechas (PDF, sorted)`):**
  Run both engines (or primary engine + confidence-triggered secondary pass), align their two OCR transcripts against each other, and route **only inter-model disagreements and low-confidence lines** into the exact same Stage 4 resolution engine and visual review dashboard.

---

## 2. Empirical Corpus & Library Findings

Inspection of the Lerab Lingpa archive, `~/Syncthing/TibetanLibrary/Pechas (PDF, sorted)`, and `~/Syncthing/TibetanLibrary/TibetanTexts/` revealed several concrete characteristics that must shape the pipeline design from day one.

### 2.1 Lerab Lingpa (`corpora/lerab-lingpa/`)

- **Primary woodblock witness (`TBRC W21810`):** 17 volumes (`Volume 1 - ka` through `Volume 17 - tsa`), **10,750 total pages** (`inputs/lerab-lingpa/Lerab Lingpa woodblock terdzö  - las rab gling pa'i gter chos - TBRC W21810/`).
- **Scan characteristics:**
  - Opening pages (`0`–`1`+) are portrait TBRC/Bylakuppe cover and publication sheets (`2544×3300`, 1-bit monochrome).
  - Body pages are ~300 DPI single-folio-side landscape 1-bit monochrome scans (`~4200–4350 × 864–1168` px, aspect ratio `3.6–5.0`).
  - Rectangular outer pecha border frames enclose the text area.
  - **Left vertical margin box:** 90°-rotated volume letter + Tibetan folio number (e.g., `ཀ` + `གཅིག`).
  - **Right vertical margin box:** 90°-rotated Bylakuppe reprint Arabic page number (e.g., `1`, `2`), which corresponds directly to the `pp.` ranges in `LLoutline.txt` and `concordance.json`.
  - **Blank verso pages:** Contain only the rotated right-margin reprint page number and must be skipped cleanly.
  - **Special epigraphic/textual features:** Hand-carved Nyag-rong *dbu can* with *bskungs yig* (woodblock contractions), *gter-tsheg* (`༔`), interlinear small-font annotations (*mchan bu* / *yig chung*), Sanskrit mantra stacks (`ཤྲཱི`, `བཛྲ`, `པདྨ`, `གུཧྱ`), and **Dakini script banners/cartouches** (which correspond to `![dakini](...)` tags in Stage 1 Markdown and should be flagged as epigraphic banners rather than forced through Tibetan OCR).
- **Witness coverage gap:** The legacy typed digital archive spans **21 volumes** (`01 - Ka` through `21 - Karchak`), whereas TBRC W21810 spans **17 volumes** (`ka`–`tsa`, plus front-matter notes on Tendrel Nyesel). Stage 4 must explicitly report unmatched digital volumes/texts (no woodblock witness available) as well as woodblock sections missing from the typed archive.

### 2.2 Broader Pecha Scan Library (`~/Syncthing/TibetanLibrary/Pechas (PDF, sorted)`)

A survey across all **131 directories / 119 authors / 5,218 PDFs** (including `_Collections`: Rinchen Terdzö, Derge Tengyur, Nyingma Gyubum, Nyingma Kama, Tsibri Parma, Kanjur, Seventeen Dzogchen Tantras) revealed **five distinct PDF/scan archetypes**:

1. **Single-folio-side landscape pechas** (dominant; aspect ratio `3.5–5.6`, 1-bit b&w or 8-bit grayscale, e.g., W21810, Chandrakirti, Khenchen Shenga, Longchen Rabjam).
2. **Multi-strip tiled PDFs** (critical pitfall!): Several TBRC scans store each page as dozens of thin horizontal raster strips (e.g., Dudjom Lingpa `n_imgs=19` strips of `4352×58`; Je Tsongkapa `n_imgs=63` strips of `8416×30`). **Ingestion must always rasterize pages via PyMuPDF (`page.get_pixmap(...)`), never extract `get_images()[0]`.**
3. **Multi-up / multi-folio pages** (e.g., Rigdzin Godem `ar=1.31`, `3600×2750`, multiple pecha strips per scanned sheet) — requires horizontal strip detection/splitting before line OCR.
4. **Portrait modern books & cursive manuscripts** (e.g., Gendün Chöpel `ar=0.70` 8-bit JPEG; Jamyang Druppa'i Lodru `ar=0.66`).
5. **Non-body front/back matter** (TBRC cover sheets, English colophons, blank versos, decorative plates). Virtually all 5,218 PDFs have zero embedded text (`txt=0`).

### 2.3 Existing Typings Archive (`~/Syncthing/TibetanLibrary/TibetanTexts/`)

A survey of `~/Syncthing/TibetanLibrary/TibetanTexts/` shows **~31 top-level author and collection directories** (~25% of the authors in `Pechas (PDF, sorted)`), including Lerab Lingpa, Dilgo Khyentse Rinpoche, Jamgon Kongtrul, Jamyang Khyentse Wangpo, Jamyang Khyentse Chökyi Lodrö, Jigme Lingpa, Longchen Rabjam, Mipham Rinpoche, Patrul Rinpoche, Khenpo Shenga, Tsele Natsok Rangdrol, Gampopa, Gorampa, `_Collections` (Rinchen Terdzö, Nyingma Kama, Seventeen Dzogchen Tantras, ACIP/Kangyur, 13 Great Texts), and `_Historical typings`.

**Crucial format & encoding finding:** Most existing typings are **not** yet UTF-8 Tibetan Markdown:
- **8,474 `.rtf`** (26 directories — mix of legacy-font RTF such as Sambhota/TibetanMachineWeb/Dedris and Unicode RTF)
- **3,471 `.txt`** (includes **ACIP / Wylie** plain-text eTexts with embedded folio markers like `@01a @#/ /rgya gar skad du/...`)
- **3,360 `.doc`** + **174 `.docx`** + **12 `.odt`**
- **1,238 `.html`**, **1,034 `.md`**, **1,005 `.pdf`** (legacy-encoded PDFs)
- **819 `.dct`** + **264 `.dcp`** (legacy PechaMaker/DTP files) + **86 `.ttf`** (legacy fonts)

**Architectural contract:**
- **Stage 1 (`tools/tiblegenc` and future Stage 1 format adapters)** remains solely responsible for converting each author's heterogeneous typings (legacy PDF/DOC/RTF/PechaMaker/ACIP-Wylie) into clean **UTF-8 Unicode Markdown** in `outputs/<corpus_id>/01_markdown/texts/`.
- **Stage 4 (`tools/tibetan-proofread`)** strictly consumes normalized UTF-8 Unicode Markdown (`01_markdown/texts/`), keeping proofreading completely format-agnostic. Where Stage 1 preserves inline folio anchors (e.g., ACIP `@01a` markers converted to `<!-- folio:1a -->`), Stage 4 automatically leverages them as high-precision alignment priors alongside `concordance.json`.

---

## 3. Pipeline Integration Architecture

`TibetanPipeline` already reserves Stages 3 and 4 between Stage 2 (`02_concordance/`) and Stage 5 (`05_editions/`). Adding `tools/tibetan-ocr/` and `tools/tibetan-proofread/` slots directly into the existing architecture without breaking any existing stage or licensing boundary.

```mermaid
flowchart TD
    subgraph Inputs["Immutable Inputs (inputs/)"]
        WB["Woodblock / Pecha PDFs (Pechas PDF sorted)"]
        LEG["Existing Typings: PDF/DOC/RTF/ACIP (TibetanTexts, optional)"]
        OUT["Woodblock Outline (optional)"]
    end

    subgraph Existing["Existing Stages 1 & 2"]
        S1["Stage 1: tiblegenc (+ future RTF/ACIP adapters) -> 01_markdown/texts/"]
        S2["Stage 2: tibetan-concordance -> 02_concordance/concordance.json"]
    end

    subgraph Stage3["Stage 3: tools/tibetan-ocr -> 03_ocr/"]
        ING["3.1 PyMuPDF Rasterizer & Page Classifier"]
        LAY["3.2 Pecha Frame, Margin & Line Segmentation"]
        OCR1["3.3 Primary OCR Backend (bdrc-onnx / yigdzin)"]
        CACHE["3.4 Per-Page Provenance Cache (pages.jsonl + PageXML + witness.md)"]
    end

    subgraph Stage4["Stage 4: tools/tibetan-proofread -> 04_proofread/"]
        ALN["4.1 Hierarchical 3-Level Alignment (Mode A: vs 01_markdown | Mode B: Dual-OCR)"]
        ESC["4.2 Targeted Second-Opinion Crop OCR & Optional VLM Adjudicator"]
        RES["4.3 Discrepancy Classifier & Multi-Signal Resolution Engine"]
        UI["4.4 Interactive HTML Visual Review Dashboard"]
        DEC["Versioned Human Decisions (corpora/author/proofread_decisions.jsonl)"]
        PATCH["4.5 Deterministic Non-Destructive Patcher -> 04_proofread/texts/"]
    end

    subgraph Stage5["Existing Stage 5"]
        S5["Stage 5: pechatools -> 05_editions/ (Pecha & Book PDFs)"]
    end

    LEG --> S1
    S1 --> S2
    OUT --> S2
    WB --> ING --> LAY --> OCR1 --> CACHE
    CACHE --> ALN
    S1 -. "Mode A: existing UTF-8 typing" .-> ALN
    S2 -. "folio/page prior" .-> ALN
    ALN --> ESC --> RES --> UI
    UI <--> DEC
    DEC --> PATCH
    S1 -. "base text (Mode A)" .-> PATCH
    CACHE -. "base text (Mode B)" .-> PATCH
    PATCH --> S5
```

### 3.1 Workspace Package Layout & Dependency Isolation

```text
TibetanPipeline/
├── plan/
│   └── 001-automatic-proofreading.md
├── tools/
│   ├── tiblegenc/                # Stage 1 (existing, MIT)
│   ├── tibetan-concordance/      # Stage 2 (existing, MIT)
│   ├── tibetan-ocr/              # Stage 3 (NEW, MIT) — CLI: tibetan-ocr
│   ├── tibetan-proofread/        # Stage 4 (NEW, MIT) — CLI: tibetan-proofread, tibetan-proofread-apply
│   └── pechatools/               # Stage 5 (existing, MIT)
├── corpora/
│   └── <corpus_id>/
│       ├── corpus.toml           # Extended with [witness], [ocr], [proofread]
│       ├── bskungs_yig.toml      # Optional author/workshop contraction table overrides
│       └── proofread_decisions.jsonl  # Committed human accept/reject/edit decisions
└── outputs/
    └── <corpus_id>/              # [GITIGNORED / REPRODUCIBLE]
        ├── 01_markdown/
        ├── 02_concordance/
        ├── 03_ocr/
        │   └── <volume_id>/
        │       ├── manifest.json
        │       ├── pages.jsonl   # Page classification, margins, lines, bboxes, OCR, confidences
        │       ├── pagexml/      # Standard PAGE-XML per folio side (interoperable with BDRC/Transkribus)
        │       └── witness.md    # Assembled witness transcript with <!-- page:N folio:X --> markers
        ├── 04_proofread/
        │   ├── alignment/        # Per-text alignment & witness-coverage JSON
        │   ├── discrepancies/    # Classified discrepancies + resolution suggestions JSONL
        │   ├── crops/            # Cropped PNG line images for discrepancy sites only
        │   ├── review/           # Self-contained HTML review dashboard(s) + summary.md
        │   └── texts/            # Clean, patched Unicode Markdown (drop-in input for Stage 5)
        └── 05_editions/
```

**Dependency strategy (protecting the lean core environment):**
- Keep `tiblegenc`, `tibetan-concordance`, and `pechatools` lightweight.
- Place heavy ML dependencies (`torch`, `transformers`, `vllm`, `onnxruntime-gpu`, `opencv-python-headless`, `botok`, `rapidfuzz`) under optional dependency groups in `tools/tibetan-ocr/pyproject.toml` and `tools/tibetan-proofread/pyproject.toml` (e.g., `uv sync --extra ocr-onnx`, `uv sync --extra ocr-vlm`, `uv sync --extra train`).
- Store downloaded Hugging Face / BDRC model weights in XDG cache (`~/.cache/tibetan-pipeline/models/` or `HF_HOME`), pinned by revision hash in config, never committed to git.
- Note: `.venv` currently runs Python `3.13.15` (`onnxruntime` is already installed). Verify `torch` / `vllm` wheel support on Python 3.13 during Phase 0; if any VLM runtime lags behind 3.13, isolate the `yigdzin` runner as an optional subprocess/uv-tool (`uvx --python 3.12`) behind the same `OcrBackend` interface so the main workspace remains on Python 3.13 cleanly.

### 3.2 `corpus.toml` Schema Extensions

Extend `corpora/<author>/corpus.toml` with backwards-compatible optional sections:

```toml
[paths]
# Existing paths remain unchanged...
woodblock_dir = "../../inputs/lerab-lingpa/Lerab Lingpa woodblock terdzö  - las rab gling pa'i gter chos - TBRC W21810"
ocr_dir = "../../outputs/lerab-lingpa/03_ocr"
proofread_dir = "../../outputs/lerab-lingpa/04_proofread"
proofread_texts = "../../outputs/lerab-lingpa/04_proofread/texts"
proofread_decisions = "proofread_decisions.jsonl"

[witness]
script = "uchen-woodblock"         # uchen-woodblock | uchen-modern | umed | mixed
layout = "auto"                    # auto | pecha-1up | pecha-multiup | book-portrait
volume_pattern = "Volume {num} - *" # Maps volume numbers to woodblock PDFs
reprint_margin = "right"           # Location of reprint Arabic page numbers (none | left | right)
folio_margin = "left"              # Location of Tibetan folio label (none | left | right)

[ocr]
primary_backend = "bdrc-onnx"      # bdrc-onnx | yigdzin | custom-lora
secondary_backend = "yigdzin"      # Used for discrepancy escalation (Mode A) or consensus (Mode B)
model_profile = "woodblock"        # woodblock | uchen | drutsa | petsug | yigdzin-1
render_dpi = 300
skip_cover_pages = true

[proofread]
mode = "compare"                   # compare (Mode A: woodblock vs 01_markdown) | transcribe (Mode B: dual-OCR)
expand_bskungs_yig = true          # Apply reversible woodblock contraction table during alignment
escalate_secondary_ocr = true      # Crop & run secondary_backend on disagreements
vlm_adjudicator = "none"           # none | local-vlm | api-vlm (only called on ambiguous spans)
auto_accept_threshold = 0.0        # 0.0 = never auto-patch without human review (recommended default)
```

### 3.3 Markdown Convention for *Yig chung* (`<small>`)

Small-print ritual instructions/rubrics (*yig chung*, `ཡིག་ཆུང་`) and interlinear glosses (*mchan bu*, `མཆན་བུ`) are represented in pipeline Markdown using standard inline HTML **`<small>`** tags (valid CommonMark/GFM, renders smaller in GitHub/VS Code/Obsidian without altering Tibetan Unicode codepoints):

- **Inline *yig chung*:** `<small>རྡོ་རྗེ་ཕག་མོར་གསལ་བཏབ་ལ།</small>`
- **Multi-paragraph *yig chung*:** Wrap **each paragraph** individually in `<small>...</small>` (do not span blank lines), keeping paragraphs self-contained for line-oriented diffs, patching, and `pechatools`'s `\n\n` chunker.
- **Interlinear glosses (*mchan bu*):** When structurally distinguishable from linear rubrics, annotate with `<small class="mchan">...</small>` (degrades cleanly to `<small>` in standard Markdown viewers).
- **Stage-by-stage contract:**
  - **Stage 1 (`tiblegenc`):** Keep `<fs:xx>` (`pdfminer_text_converter.py` + `font_size_utils.py`) strictly as an internal intermediate. Compute each document's character-weighted modal body font size (`body_fs`), convert runs with `fs <= 0.80 * body_fs` to `<small>...</small>`, and strip `<fs:xx>` from normal body text.
  - **Stage 3 (`tibetan-ocr`):** Tag lines/spans with x-height `<= ~0.72x` the page's median body x-height as `yig_chung` (or `mchan_bu` when interlinear) in `pages.jsonl`, emitting `<small>` / `<small class="mchan">` in `witness.md`.
  - **Stage 4 (`tibetan-proofread`):** Strip `<small>` tags when constructing the Level 2 alignment view (retaining span metadata) so font-size disagreements never derail text alignment; classify pure size mismatches separately (`style_yigchung_mismatch`) and flag omitted/extra `<small class="mchan">` glosses cleanly.
  - **Stage 5 (`pechatools` / Typst):** Map `<small>...</small>` -> `#yigchung[...]` (e.g. `0.72em` in `pecha_template.typ` and `book_template.typ`), ensuring `chunk_pecha_text` / `find_split_point` closes and reopens `#yigchung[...]` cleanly across leaf boundaries.

---

## 4. Detailed Technical Design

### 4.1 Stage 3 — `tools/tibetan-ocr`

#### 4.1.1 PDF Ingestion & Page Classification
- **Safe rasterization:** Always render via `pymupdf` (`page.get_pixmap(dpi=render_dpi, colorspace=cs)`), handling tiled multi-strip PDFs identically to single-image scans. Preserve 8-bit grayscale for grayscale/JPEG scans; render 1-bit scans cleanly without introducing resampling blur when native DPI is already ~300.
- **Page type classifier:** Classify every rendered page before OCR:
  - `cover_or_colophon` (portrait page inside a landscape pecha volume, or Latin/English publication notice such as Bylakuppe cover sheets)
  - `blank_verso` (foreground ink ratio inside the main text area < threshold, even if a rotated reprint number sits in the margin)
  - `pecha_1up` (aspect ratio ≥ 2.2)
  - `pecha_multiup` (multiple horizontal bordered pecha bands stacked vertically on one sheet -> auto-split into virtual folio sides `(page, band_idx)`)
  - `book_portrait` (aspect ratio < 1.5 with body text -> standard multi-line page layout)
- **Light preprocessing:** Deskew (projection-profile or Hough angle within ±5°), despeckle isolated 1–2 px scan noise on 1-bit images without eroding thin `gi gu` / `zhabs kyu` strokes.

#### 4.1.2 Pecha Layout, Margin & Special-Region Segmentation
- **Frame & margin separation:** Detect the outer pecha border lines and isolate:
  - `left_margin_box`: Rotate 90° clockwise/counter-clockwise to horizontal, OCR volume letter + Tibetan folio label (`ཀ གཅིག`, `བྱོན`, etc.).
  - `right_margin_box`: Rotate 90° to horizontal, OCR reprint Arabic page number (`1`, `2`, ..., `940`). Cross-check monotonicity across the volume to auto-correct misread digits.
  - `body_box`: Inner text rectangle stripped of border strokes.
- **Line segmentation & region tagging:**
  - Use BDRC's pretrained line/layout segmentation model (from `buda-base/tibetan-ocr-app`) to extract ordered polygon/bbox text lines, gracefully handling gently curved or tightly packed woodblock lines and fused stacks.
  - Detect and tag non-standard regions so they do not pollute diffs:
    - `yig_chung` / `mchan_bu` (small-height rubric/interlinear lines, <= ~72% of median body line x-height; emitted as `<small>` / `<small class="mchan">` in `witness.md` per Section 3.3)
    - `dakini_banner` (framed cartouche or non-Tibetan banner glyph region matching known epigraphic aspect/density heuristics)
    - `illustration` (woodblock deity/mandala plates)

#### 4.1.3 Pluggable OCR Backend Interface
Define a clean Python protocol (`OcrBackend`) in `tools/tibetan-ocr/tibetan_ocr/backends/base.py`:

```python
class OcrBackend(Protocol):
    name: str
    def recognize_page(self, image: Image.Image, layout: PageLayout) -> PageOcrResult: ...
    def recognize_line(self, line_crop: Image.Image) -> LineOcrResult: ...
```

Initial backends:
1. **`bdrc-onnx` (`buda-base/tibetan-ocr-app` ONNX models):** Fast line-level recognizer (Woodblock / Uchen / Umed profiles) producing per-line text, bounding boxes, and calibrated CTC character confidences. Runs smoothly on CPU or CUDA via `onnxruntime`.
2. **`yigdzin` (`BDRC/tibetan-ocr`, Yigdzin 1):** Vision-first 810M-parameter VLM running locally on the RTX 4070 Ti (BF16). Used either as full-page primary backend (especially strong on degraded woodblocks, *mchan bu*, and cursive *dbu med* manuscripts) or as targeted high-accuracy crop recognizer during Stage 4 escalation.
3. **Future backends:** `custom-lora` (locally fine-tuned PyTorch checkpoint) and optional `vlm-api` (frontier multimodal model strictly for tiny ambiguous crop batches).

#### 4.1.4 Resumable Caching & Outputs
- Cache results per `(pdf_sha256, page_index, backend_name, model_revision)` into `outputs/<id>/03_ocr/<vol>/pages.jsonl` so re-runs are idempotent and interruptible (essential for 10,750+ pages).
- Export standard **PAGE-XML** (`pagexml/`) alongside `pages.jsonl` and assembled `witness.md` (embedding `<!-- witness:W21810 vol:01 pdf_page:12 reprint_page:7 folio:ཀ-4a -->` provenance anchors).

---

### 4.2 Stage 4 — `tools/tibetan-proofread`

#### 4.2.1 Hierarchical 3-Level Alignment (Solving Long-Text & Edition-Boundary Drift)
Because Stage 1 produces hundreds of per-text Markdown files while woodblocks are monolithic 400–1,000 page volume PDFs, alignment operates in three levels:

1. **Level 1 — Document-to-Page-Range Anchoring:**
   - Use `concordance.json` (`woodblock_pages`), inline folio markers from Stage 1 (e.g. ACIP `@01a`), and right-margin reprint page numbers as **priors** (accounting for cover/blank-page offsets).
   - Verify or discover exact `(woodblock_pdf, start_page, end_page)` via **Tibetan syllable 4-gram fingerprinting** against the volume's OCR stream. This guarantees alignment works even when a corpus has no `LLoutline.txt` / concordance at all.
   - Emit a **Witness Coverage Report** listing: (a) matched texts with page spans, (b) typed texts with no woodblock witness (e.g. Lerab Lingpa Vols. 18–21), and (c) woodblock page ranges with no corresponding typed file.
2. **Level 2 — Anchor-Based Banded Syllable (*Tsheg-bar*) Alignment:**
   - **Never align on raw UTF-8 characters with `difflib`** (it splits multi-codepoint Tibetan stacks mid-glyph and degrades quadratically on long texts).
   - Construct a reversible alignment view that:
     - Normalizes Unicode to NFC / canonical Tibetan stack order.
     - Tokenizes into **Tibetan syllables (*tsheg-bar*)** while tracking punctuation tokens separately.
     - Applies a **reversible *bskungs yig* expansion table** (e.g., woodblock `ཐམད` ↔ `ཐམས་ཅད`, `སངསྒྱས` ↔ `སངས་རྒྱས`, plus author-specific entries in `corpora/<id>/bskungs_yig.toml`).
     - Maps Stage 1 `![dakini](...)` tags to `dakini_banner` tokens.
     - Strips `<small>` / `</small>` markup during sequence alignment while preserving span metadata for separate `style_yigchung_mismatch` reporting.
   - Find unique high-confidence syllable n-gram anchors across the text, then run banded Needleman-Wunsch / Hirschberg alignment between consecutive anchors. Handles large insertions/omissions (skipped lines, missing *mchan bu*, duplicated verses) in $O(N)$ memory.
3. **Level 3 — Grapheme-Stack Diffing & Provenance Binding:**
   - Inside each mismatched window, diff by **Tibetan visual grapheme stacks** (base + prefix/superscribed/subjoined + vowels + suffixes) so a single vowel discrepancy (`སྒྲུབ` vs `སྒྲབ`) is localized cleanly.
   - Bind every discrepancy to exact coordinates:
     - Typed side: `(markdown_file, line_no, char_start, char_end, surrounding_context)`
     - Woodblock side: `(pdf_file, pdf_page, reprint_page, folio_label, line_idx, bbox_xyxy)` + cropped PNG snippet saved in `04_proofread/crops/`.

#### 4.2.2 Targeted Escalation (Second-Opinion OCR & Optional VLM)
- On every non-noise discrepancy window (typically ~2–5% of syllables), crop the woodblock line (with slight vertical padding for tall vowel signs/stacks) and run `secondary_backend` (`yigdzin` if primary was `bdrc-onnx`, or vice versa).
- If the secondary engine agrees with the typed text (`OCR2 == Typed`), downgrade the span to `likely_ocr_error` immediately.
- If **both** independent OCR engines agree on reading $W \neq T$, promote confidence strongly toward `likely_typing_error` or `textual_variant`.
- For the small remaining fraction of damaged/ambiguous high-impact spans, an optional Vision-Language adjudicator can inspect `(line_crop_png, primary_ocr, secondary_ocr, typed_text, context_window)` to propose a reasoned resolution.

#### 4.2.3 Discrepancy Taxonomy & Multi-Signal Resolution Engine

Every discrepancy is classified into one of five actionable buckets with a calibrated confidence score (`0.0–1.0`) and human-readable rationale:

| Category | Meaning | Typical Signals | Default Suggestion |
| :--- | :--- | :--- | :--- |
| **`suppress_noise`** | Non-substantive encoding, spacing, or *bskungs yig* normalization | Punctuation/tsheg spacing (`།` vs `། །`), *gter-tsheg* formatting, known *bskungs yig* contraction expanded in typing, Dakini cipher banner | `suppress` (hidden by default in review UI) |
| **`likely_ocr_error`** | Woodblock scan/OCR misread; typed text is almost certainly right | Visually confusable 1-bit pairs (`ང`/`ད`, `པ`/`བ`, `ག`/`བ`, `ཙ`/`ཅ`, broken `gi gu`/`zhabs kyu`), low OCR confidence, `OCR2 == Typed`, or `Typed` is valid Classical Tibetan while `OCR1` is an illegal syllable | `keep_typed` |
| **`likely_typing_error`** | High-confidence typo, homophone, or grammatical particle error in typed text | `OCR1 == OCR2 == W` (high visual confidence), `T` is an invalid Tibetan syllable or violates Classical Tibetan particle agreement (`གི/ཀྱི/གྱི/འི/ཡི`, `ཏུ/དུ/རུ/སུ`, `སྟེ/ཏེ/དེ`, `ཞིང་/ཅིང་/ཤིང་`), whereas `W` is valid and contextual | `accept_woodblock` |
| **`omission_or_duplication`** | Eyeskip (*homoioteleuton*), dropped line/folio, or duplicated phrase | Multi-syllable insertion/deletion (≥ 3 syllables) confirmed by dual-OCR on clean woodblock lines | `accept_woodblock` / `manual_review` (high priority) |
| **`textual_variant_or_ambiguous`** | Both readings are valid Tibetan, or damaged blockprint, or Sanskrit mantra / *mchan bu* | Archaic/regional spelling variant, editorial emendation, blurred ink, Sanskrit *dhāraṇī* stack (flagged by Sanskrit transliteration detector) | `manual_review` |

**Upstream feedback diagnostic (`tiblegenc` bug detector):**
Aggregate identical `(Typed -> Woodblock)` substitutions across the entire corpus. Any pattern recurring with high frequency (e.g., a mis-mapped Sambhota glyph or an A3 3-up folio order swap) is surfaced in `04_proofread/review/systematic_patterns.md` so Stage 1 (`tools/tiblegenc/`) can be fixed at the root rather than patched thousands of times.

#### 4.2.4 Mode B — Supporting Future Authors Without Existing Typings
When `[proofread] mode = "transcribe"` (no `01_markdown/` exists):
1. Stage 3 generates the baseline transcript using `primary_backend` (recommended: `yigdzin` for highest single-model accuracy on diverse scripts/*dbu med*).
2. Stage 4 runs `secondary_backend` (`bdrc-onnx` or a second checkpoint/profile) and aligns the two transcripts using the **exact same Level 2–3 Tibetan syllable/grapheme aligner**.
3. Everywhere both engines agree with high confidence and valid Classical Tibetan orthography -> accepted into the draft Markdown.
4. Everywhere the two engines disagree, confidence is low, or an illegal Tibetan syllable appears -> emitted as a review item with its woodblock line crop into the **exact same HTML Review UI**.

#### 4.2.5 Interactive HTML Review Dashboard & Non-Destructive Patching
- **Zero-server self-contained HTML UI (`04_proofread/review/<vol>_review.html`):**
  - Displays each discrepancy card with:
    1. Cropped woodblock line image (with word/span highlight box) + clickable full-page zoom.
    2. Side-by-side diff: **Typed (`01_markdown`)** vs. **Primary OCR** vs. **Secondary OCR** vs. **Suggested Resolution**.
    3. Category badge, confidence score, grammatical/linguistic rationale, and folio/page citation (`W21810 Vol.1 p.17 / ཀ-9a`).
  - Filters by category (`likely_typing_error`, `omission_or_duplication`, `textual_variant`, `likely_ocr_error`), confidence band, and text file.
  - Keyboard-driven triage (`a` = accept suggestion, `k` = keep typed, `e` = custom edit, `s` = skip/flag for scholar, `j`/`k` = next/prev) with `localStorage` auto-save and one-click export to `corpora/<id>/proofread_decisions.jsonl`.
- **Deterministic Non-Destructive Patcher (`tibetan-proofread-apply`):**
  - Never mutates `01_markdown/` or `inputs/`.
  - Reads `01_markdown/texts/` (Mode A) or `03_ocr/` (Mode B) + `corpora/<id>/proofread_decisions.jsonl` (verifying context hashes before patching so stale patches fail safely rather than corrupting text).
  - Emits clean, proofread Markdown into `outputs/<id>/04_proofread/texts/` plus an optional scholarly **critical apparatus / changelog** (`apparatus.md`).
  - Stage 5 (`pechatools`) consumes `04_proofread/texts/` directly via `corpus.toml` (falling back to `01_markdown/texts/` if Stage 4 has not been run).

---

## 5. Phased Implementation Roadmap

### Phase 0: Empirical Benchmark & Feasibility Pilot (Before Building Infrastructure)
**Goal:** Measure real accuracy, speed, and VRAM on our actual hardware (RTX 4070 Ti) and real scans before locking in defaults.
- Select a 30-page benchmark sample:
  - 15 diverse pages from **Lerab Lingpa W21810 Vol. 1 (`ka`)** (title/dkar-chag, dense body prose, sadhana with *mchan bu* & mantras, Dakini cartouche, blank verso).
  - 15 diverse pages across **5 other authors** from `~/Syncthing/TibetanLibrary/Pechas (PDF, sorted)` (including a multi-strip tiled PDF like Je Tsongkapa/Dudjom Lingpa, a multi-up scan like Rigdzin Godem, a portrait book like Gendün Chöpel, and a cursive/older print).
- Benchmark `buda-base/tibetan-ocr-app` (ONNX Woodblock/Uchen) vs. `BDRC/tibetan-ocr` (`Yigdzin 1`) on:
  - Character Error Rate (CER) against verified ground-truth transcriptions
  - Throughput (pages/sec on RTX 4070 Ti -> extrapolate runtime for Lerab Lingpa's 10,750 pages)
  - Peak VRAM & Python 3.13 runtime compatibility
- **Exit gate:** Confirm primary + secondary backend choice, expected throughput (target: ≤ 2–4 hours unattended for all 10,750 Lerab Lingpa pages), and baseline CER (target: ≤ 3% on clean W21810 body pages).

### Phase 1: Stage 3 — `tools/tibetan-ocr`
- Scaffold `tools/tibetan-ocr/` as an MIT `uv` workspace package with CLI `tibetan-ocr --corpus <corpus.toml> [--volume ...]`.
- Implement PyMuPDF safe rasterizer, page classifier (cover/blank/1-up/multi-up/portrait), frame/margin extractor (reading left Tibetan folio & right Bylakuppe reprint numbers), and line segmentation.
- Implement `bdrc-onnx` and `yigdzin` backends behind `OcrBackend` with resumable `pages.jsonl` caching, PAGE-XML export, and `witness.md` assembly.
- Verify on **Lerab Lingpa Vol. 1 (`ka`, 946 pages)**.

### Phase 2: Stage 4 Core — `tools/tibetan-proofread` (Alignment & Diffing)
- Scaffold `tools/tibetan-proofread/` as an MIT `uv` workspace package with CLI `tibetan-proofread --corpus <corpus.toml> [--volume ...]`.
- Implement 3-level hierarchical alignment (concordance + ACIP folio + 4-gram document anchoring, reversible *bskungs yig* normalization, banded *tsheg-bar* sequence alignment, grapheme-stack diffing).
- Implement witness-coverage reporting (clearly separating W21810 Vols. 1–17 from uncovered Vols. 18–21).
- Implement crop extraction (`04_proofread/crops/`) and targeted secondary-OCR escalation on disagreement windows.

### Phase 3: Resolution Engine, Review UI & End-to-End Lerab Lingpa Run
- Implement the 5-category discrepancy classifier, Classical Tibetan syllable/particle validator (`botok`/grammar rules), Sanskrit mantra detector, and `tiblegenc` systematic-pattern diagnostic report.
- Build the self-contained HTML Visual Review Dashboard and `tibetan-proofread-apply` deterministic patcher.
- Wire `pechatools` (`tools/pechatools/pechatools/corpus.py`, `engine.py`, templates) to read `proofread_texts` when present (with `--source raw|proofread`) and render `<small>` / `<small class="mchan">` via `#yigchung[...]` safely across leaf splits.
- Complete end-to-end validation on **Lerab Lingpa Vol. 1 (`ka`)**, review real discrepancies with a human spot-check, fix any systematic `tiblegenc` bugs discovered, then scale to **all 17 W21810 volumes (`ka`–`tsa`)**.

### Phase 4: Generalization to Multi-Author Library & Mode B (No Existing Typing)
- Implement `[proofread] mode = "transcribe"` (dual-OCR consensus alignment feeding the same review UI and patcher).
- Harden multi-up folio splitting, portrait book layout, and *dbu med* backend profile selection against 3–5 new author recipes spanning both `Pechas (PDF, sorted)` and `TibetanTexts/` (including at least one Mode B author without typings and one Mode A author sourced from RTF/ACIP typings once Stage 1 converts them to `01_markdown/`).
- *(Separate follow-up plan, e.g. `plan/002-stage1-format-adapters.md`)*: Extend Stage 1 (`tools/tiblegenc`) to convert the remaining legacy formats in `TibetanTexts/` (`.rtf`, `.doc`/`.docx`, ACIP/Wylie `.txt`, PechaMaker `.dct`/`.dcp`) into uniform `01_markdown/texts/`.

### Phase 5 (Optional / On-Demand): PyTorch Domain-Adaptation Flywheel
- Triggered **only if** a target collection shows > 5% CER after Phase 0/4 with pretrained BDRC models (e.g., an unusual regional woodblock hand or cursive *dbu med* lineage).
- Export high-agreement aligned `(line_crop, text)` pairs from Mode A corpora (Lerab Lingpa + other `TibetanTexts/` authors) or human-reviewed pages from Mode B in BDRC training format.
- Run PyTorch LoRA fine-tuning on `Yigdzin 1` (or Easter2 fine-tuning via `buda-base/tibetan-ocr-training`) locally on the RTX 4070 Ti, validating strictly against a held-out gold set and `BDRC/tibetan-ocr-benchmark` to prevent overfitting/catastrophic forgetting.

---

## 6. Verification Metrics & Key Pitfalls

### Verification Gates
1. **OCR Quality:** Baseline CER ≤ 3% on clean W21810 body lines; margin page-number extraction accuracy ≥ 98% (with monotonic sequence repair).
2. **Alignment Integrity:** 100% of W21810-covered texts in Vol. 1 (`ka`) anchored to verified `(pdf_page, reprint_page)` spans; zero mid-stack UTF-8 corruption in diffs.
3. **Proofreading Signal-to-Noise:** Seed a synthetic validation set with 100 known injected errors (single-character typos, particle errors, dropped lines, duplicated lines) on real Vol. 1 Markdown -> target **≥ 95% recall** on injected typos/omissions while suppressing ≥ 85% of pure punctuation/spacing/*bskungs yig* noise.
4. **Non-Destructive Safety:** Re-running Stage 3 and Stage 4 is fully idempotent; `inputs/` and `01_markdown/` checksums remain bit-for-bit unchanged; Stage 5 `pecha-corpus` compiles proofread Vol. 1 (`ka`) cleanly into both pecha and book PDFs.

### Known Pitfalls & Mitigations
- **Multi-strip tiled TBRC PDFs:** Always rasterize via `pymupdf` (`get_pixmap`), never extract raw embedded images directly.
- **Edition mismatches (e.g., W21810 17 vols vs. digital 21 vols):** Never assume 1:1 volume or text correspondence; always run Level 1 anchoring + emit an explicit coverage report.
- **Heterogeneous legacy formats in `TibetanTexts/` (`.rtf`, `.doc`, `.dct`, ACIP `.txt`):** Keep Stage 4 strictly coupled to UTF-8 `01_markdown/texts/` and isolate legacy format conversion inside Stage 1 so proofreading stays clean and reusable.
- **Woodblock contractions (*bskungs yig*) causing false alarms:** Maintain a reversible, corpus-extensible contraction table (`bskungs_yig.toml`) applied during alignment/classification so standard woodblock shorthands are recognized rather than flagged as typos.
- **Sanskrit mantras & *dhāraṇī*:** Standard Tibetan spellcheckers reject valid Sanskrit stacks (`ཤྲཱི`, `ཧཱུྃ`, `བཛྲ`, `པདྨ`). Detect mantra contexts explicitly and rely on dual-OCR visual agreement + Sanskrit transliteration rules instead of Tibetan lexicon penalties.
- **Dakini script banners & *mchan bu* glosses:** Segment and tag cartouches and interlinear small-font annotations in Stage 3 so they align cleanly with Stage 1 `![dakini](...)` placeholders and editorial notes rather than generating noisy text diffs.
- **Over-trusting automated edits:** Keep `auto_accept_threshold = 0.0` by default — scholarly Tibetan editions should never silently overwrite canonical text without explicit human sign-off recorded in `proofread_decisions.jsonl`.
