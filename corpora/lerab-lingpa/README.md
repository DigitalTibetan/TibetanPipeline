# Lerab Lingpa Corpus Recipe (`lerab-lingpa`)

**Lineage & Access Status:** Strictly private archival corpus. Raw inputs live in `../../inputs/lerab-lingpa` (symlinked to `LerabLingpaSourceMaterial`) and are never modified or committed here. Generated outputs live in `../../outputs/lerab-lingpa/`.

## Running the Pipeline

From the `TibetanPipeline` workspace root (run `uv sync --extra ocr-all` once if using Stages 3–4):

```bash
# 1. Convert legacy Sambhota PDFs/DOCs to Unicode Markdown + extract Dakini ciphers
uv run tiblegenc-convert --corpus corpora/lerab-lingpa/corpus.toml

# 2. Build concordance & abbreviated margin titles (bsdus ming)
uv run tibetan-concordance --corpus corpora/lerab-lingpa/corpus.toml

# 3. Run Stage 3 dual-backend woodblock OCR (Yigdzin + BDRC-ONNX, resumable)
uv run tibetan-ocr --corpus corpora/lerab-lingpa/corpus.toml --volume 14 --pages 444-467 --backend both

# 4. Preview Stage 4 proofreading diff between Stage 1 typed Markdown and Stage 3 OCR
uv run tibetan-ocr-compare \
  --typed-md outputs/lerab-lingpa/01_markdown/texts/<volume>/<text>.md \
  --ocr-dir outputs/lerab-lingpa/03_ocr/<volume> \
  --output-dir outputs/lerab-lingpa/04_proofread/<text>

# 5. Typeset Volume 01 (Ka) in authentic 4-phase woodblock pecha or modern A4 book mode
uv run pecha-corpus --corpus corpora/lerab-lingpa/corpus.toml --volume "01 - Ka" --mode pecha
uv run pecha-corpus --corpus corpora/lerab-lingpa/corpus.toml --volume "01 - Ka" --mode book
```
