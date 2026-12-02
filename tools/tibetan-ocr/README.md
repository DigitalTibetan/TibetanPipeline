# tibetan-ocr

Author-agnostic Stage 3 woodblock/pecha OCR and dual-OCR proofreading comparison package for `TibetanPipeline` (see [plan/001-automatic-proofreading.md](../../plan/001-automatic-proofreading.md)).

---

## Installation

From the `TibetanPipeline` workspace root, install the optional extras you need:

```bash
# Fast ONNX line segmentation + woodblock CTC recognition only
uv sync --extra ocr-onnx

# High-accuracy Qwen3.5-VL Yigdzin 1 backend only (CUDA GPU recommended)
uv sync --extra ocr-yigdzin

# Full suite: both OCR backends + rapidfuzz benchmark & comparison tools
uv sync --extra ocr-all
```

Optional system dependency:
- **`tesseract`**: used to OCR rotated Arabic reprint page numbers in pecha margins.

Pretrained BDRC model weights are fetched on demand at runtime into your local Hugging Face cache (`HF_HOME`) and `~/.cache/tibetan-pipeline/onnx/` — never committed to the repository.

---

## Backends & Architecture

| Backend | Upstream Models | License | Role & Key Details |
| :--- | :--- | :--- | :--- |
| **`yigdzin`** | `BDRC/tibetan-ocr` (*Yigdzin 1*, Qwen3.5-VL) | Apache-2.0 | Full-page VLM transcription with sequential 1-D M-RoPE (`mm_token_type_ids=0`), `use_cache=True` KV-cache override (~2.7× speedup over config default), BDRC DRY repetition guard, and early stopping on non-Tibetan (English/Latin) frontmatter pages. |
| **`bdrc-onnx`** | `BDRC/PhotiLines_v2` + `BDRC/Woodblock2b` | CC-BY-4.0 | Fast ONNX line detection + Wylie CTC recognition (`§` → *tsheg* decoding), ornament-blob filtering, broken-line merging, midpoint-clamped vertical line cropping, and local hardlink resolution in `~/.cache/tibetan-pipeline/onnx/` to satisfy ONNX Runtime external `.onnx.data` path checks. |

Running `--backend both` combines Yigdzin's high-accuracy full-page transcription with BDRC-ONNX's line bounding boxes and secondary witness text for cross-validated proofreading.

---

## Layout, Margins & Output Formats

- **Safe rasterization & page classification (`raster.py`):** Renders PDF pages cleanly via PyMuPDF `get_pixmap` and classifies each page as `blank_verso`, `cover_or_colophon`, `pecha_1up`, `pecha_multiup`, or `book_portrait`.
- **Multi-up & margin handling (`layout.py`):** Splits multi-up bands, extracts pecha left/right folio & reprint margins, and tags interlinear *yig chung* by line height (`<= 0.72 * median_h`) emitted as `<small>` / `<small class="mchan">` in `witness.md`.
- **Standardized outputs (`03_ocr/<volume>/`):**
  - `pages.jsonl`: resumable per-page/band cache keyed by PDF SHA-256.
  - `pagexml/`: standard PAGE-XML (`2019-07-15`) files with line coordinates and roles.
  - `witness.md`: assembled Unicode Markdown witness preserving `<small>` *yig chung* annotations.

---

## CLI Usage

### 1. Stage 3 OCR (`tibetan-ocr`)

```bash
# Run dual-backend OCR on specific 0-based PDF pages of a corpus volume
uv run tibetan-ocr \
  --corpus corpora/lerab-lingpa/corpus.toml \
  --volume 14 \
  --pages 444-467 \
  --backend both

# Or run directly on a standalone PDF
uv run tibetan-ocr \
  --pdf /path/to/woodblock.pdf \
  --output-dir outputs/custom/03_ocr \
  --backend yigdzin \
  --dpi 300
```

### 2. Dual-OCR Proofreading Comparison (`tibetan-ocr-compare`)

Compares Stage 1 typed Unicode Markdown against Stage 3 OCR output using 4-gram page anchoring, syllable-level alignment with *bskungs yig* normalization, Tibetan–Sanskrit Vajrayana mantra adjudication (`sanskrit.py`), and midpoint-clamped woodblock line crops:

```bash
uv run tibetan-ocr-compare \
  --typed-md outputs/lerab-lingpa/01_markdown/texts/<volume>/<text>.md \
  --ocr-dir outputs/lerab-lingpa/03_ocr/<volume> \
  --output-dir outputs/lerab-lingpa/04_proofread/<text>
```

Produces `proofread_report.md`, a self-contained interactive `review.html` dashboard with cropped woodblock line images, and agreement/error summary statistics.

### 3. OCR Benchmark (`tibetan-ocr-bench`)

```bash
uv run tibetan-ocr-bench \
  --manifest path/to/manifest.json \
  --output-dir outputs/benchmark \
  --backends yigdzin,bdrc-onnx
```

---

## License

Code in `tools/tibetan-ocr/` is licensed under the [MIT License](LICENSE). Upstream BDRC OCR weights are downloaded at runtime under their respective upstream licenses (`Apache-2.0` / `CC-BY-4.0`).
