# Lerab Lingpa Corpus Recipe (`lerab-lingpa`)

**Lineage & Access Status:** Strictly private archival corpus. Raw inputs live in `../../inputs/lerab-lingpa` (symlinked to `LerabLingpaSourceMaterial`) and are never modified or committed here. Generated outputs live in `../../outputs/lerab-lingpa/`.

## Running the Pipeline

From the `TibetanPipeline` workspace root:

```bash
# 1. Convert legacy Sambhota PDFs/DOCs to Unicode Markdown + extract Dakini ciphers
uv run tiblegenc-convert --corpus corpora/lerab-lingpa/corpus.toml

# 2. Build concordance & abbreviated margin titles (bsdus ming)
uv run tibetan-concordance --corpus corpora/lerab-lingpa/corpus.toml

# 3. Typeset Volume 01 (Ka) in authentic 4-phase woodblock pecha or modern A4 book mode
uv run pecha-corpus --corpus corpora/lerab-lingpa/corpus.toml --volume "01 - Ka" --mode pecha
uv run pecha-corpus --corpus corpora/lerab-lingpa/corpus.toml --volume "01 - Ka" --mode book
```
