# Dakini Script (*Mkha' 'gro'i Brda Yig*) OpenType Font

An authentic OpenType vector font for the Tibetan visionary treasure cipher script (*gter yig* / *mkha' 'gro'i brda yig*), reconstructed from 19th-century woodblock prints (TBRC W21810).

[![License: OFL-1.1](https://img.shields.io/badge/License-OFL--1.1-lightgrey.svg)](https://opensource.org/licenses/OFL-1.1)

## Overview

`DakiniScript-Regular.otf` is an open-source OpenType font engineered to render authentic horizontal Dakini ciphers without raster pixelation.

### Key Characteristics

- **Direct Unicode Toggling:**
  The font maps standard Tibetan consonants and punctuation (`U+0F40`–`U+0FDA`, `U+0F14`). Toggling between Classical Tibetan script and the visionary Dakini cipher script can be achieved simply by switching the active font:
  ```typst
  // Classical Tibetan:
  #text(font: "Noto Serif Tibetan")[བླ་མ་དངོས་གྲུབ]

  // Deciphered Dakini Script:
  #text(font: "Dakini Script")[བླ་མ་དངོས་གྲུབ]
  ```
- **OpenType `GSUB` Ligatures:**
  Multi-syllable phrases (e.g. `བླ་མ་དངོས་གྲུབ`, `ཤྲཱི་བཛྲ་པཱ་ཎི་ཡེ`, `གུ་རུ་སྤྲུལ་པའི་སྐུ`) automatically resolve to authentic continuous horizontal glyph ligatures.
- **Dedicated Private Use Area (PUA):**
  Allocates `U+E000`–`U+E02F` for discrete multi-stroke syllables, ligatures, and punctuation (detailed in the tables below).

## Private Use Area (PUA) Syllables (`U+E000`–`U+E02F`)

The font allocates authentic deciphered Dakini glyphs to Unicode Private Use Area codepoints (`U+E000`–`U+E02F`). This enables direct, unambiguous access to individual cipher consonants, subjoined ligatures, multi-character syllables, mantric invocations, and punctuation:

### Delimiters & Single Consonants (`U+E000`–`U+E00C`)

| Codepoint | Glyph | Name | Tibetan | Wylie | Category | Description |
| :---: | :---: | :--- | :---: | :---: | :--- | :--- |
| `U+E000` | <img src="src/glyphs/glyph__190fe0_01.png" height="22" alt="gter_tsheg"> | `gter_tsheg` | **༔** | *:* | Delimiter | Terma delimiter mark (*gter-tsheg*); also maps to standard `U+0F14` |
| `U+E001` | <img src="src/glyphs/glyph_ma_63db44_01.png" height="22" alt="ma"> | `ma` | **མ་** | *ma* | Root Consonant | Consonant *ma*; also maps to standard `U+0F58` |
| `U+E002` | <img src="src/glyphs/glyph_zab_190fe0_09.png" height="22" alt="za"> | `za` | **ཟ་** | *za* | Root Consonant | Consonant *za*; also maps to standard `U+0F5F` |
| `U+E003` | <img src="src/glyphs/glyph_tig_190fe0_10.png" height="22" alt="ta"> | `ta` | **ཏ་** | *ta* | Root Consonant | Consonant *ta*; also maps to standard `U+0F4F` |
| `U+E004` | <img src="src/glyphs/glyph_nyams_190fe0_11.png" height="22" alt="nya"> | `nya` | **ཉ་** | *nya* | Root Consonant | Consonant *nya*; also maps to standard `U+0F49` |
| `U+E005` | <img src="src/glyphs/glyph_len_190fe0_12.png" height="22" alt="la"> | `la` | **ལ་** | *la* | Root Consonant | Consonant *la*; also maps to standard `U+0F63` |
| `U+E006` | <img src="src/glyphs/glyph_gyi_190fe0_13.png" height="22" alt="ga"> | `ga` | **ག་** | *ga* | Root Consonant | Consonant *ga*; also maps to standard `U+0F42` |
| `U+E007` | <img src="src/glyphs/glyph_pa_i_190fe0_08.png" height="22" alt="pa"> | `pa` | **པ་** | *pa* | Root Consonant | Consonant *pa*; also maps to standard `U+0F54` |
| `U+E008` | <img src="src/glyphs/glyph_bla_63db44_00.png" height="22" alt="ba"> | `ba` | **བ་** | *ba* | Root Consonant | Consonant *ba*; also maps to standard `U+0F56` |
| `U+E009` | <img src="src/glyphs/glyph_ya_7dbfc4_05.png" height="22" alt="ya"> | `ya` | **ཡ་** | *ya* | Root Consonant | Consonant *ya*; also maps to standard `U+0F61` |
| `U+E00A` | <img src="src/glyphs/glyph_ru_e5704d_01.png" height="22" alt="ra"> | `ra` | **ར་** | *ra* | Root Consonant | Consonant *ra*; also maps to standard `U+0F62` |
| `U+E00B` | <img src="src/glyphs/glyph_so_190fe0_16.png" height="22" alt="sa"> | `sa` | **ས་** | *sa* | Root Consonant | Consonant *sa*; also maps to standard `U+0F66` |
| `U+E00C` | <img src="src/glyphs/glyph_dam_190fe0_05.png" height="22" alt="da"> | `da` | **ད་** | *da* | Root Consonant | Consonant *da*; also maps to standard `U+0F51` |

### Multi-Stroke Syllables & Ligatures (`U+E010`–`U+E02F`)

| Codepoint | Glyph | Name | Tibetan | Wylie | Category | Description |
| :---: | :---: | :--- | :---: | :---: | :--- | :--- |
| `U+E010` | <img src="src/glyphs/glyph_bla_63db44_00.png" height="22" alt="bla"> | `bla` | **བླ་** | *bla* | Subjoined Ligature | Subjoined consonant stack *ba* + *la-btags* (*bla*) |
| `U+E011` | <img src="src/glyphs/glyph_grub_63db44_03.png" height="22" alt="grub"> | `grub` | **གྲུབ་** | *grub* | Subjoined Syllable | Syllable *ga* + *ra-btags* + vowel *u* (*zhabs-kyu*) + final *ba* (*grub*) |
| `U+E012` | <img src="src/glyphs/glyph_dngos_63db44_02.png" height="22" alt="dngos"> | `dngos` | **དངོས་** | *dngos* | Compound Syllable | Prefix *da* + root *nga* + vowel *o* (*na-ro*) + suffix *sa* (*dngos*) |
| `U+E013` | <img src="src/glyphs/glyph_śrī_7dbfc4_00.png" height="22" alt="sri"> | `sri` | **ཤྲཱི་** | *śrī* | Sanskrit Invocation | Invocatory title *śa* + *ra-btags* + long vowel *ī* (*śrī*) |
| `U+E014` | <img src="src/glyphs/glyph_vajra_7dbfc4_04.png" height="22" alt="vajra"> | `vajra` | **བཛྲ་** | *vajra* | Sanskrit Invocation | Adamantine stack *ba* + *dza* + *ra-btags* (*vajra*) |
| `U+E015` | <img src="src/glyphs/glyph_padma_7dbfc4_01.png" height="22" alt="padma"> | `padma` | **པདྨ་** | *padma* | Sanskrit Invocation | Lotus ligature *pa* + *da* + subjoined *ma-btags* (*padma*) |
| `U+E016` | <img src="src/glyphs/glyph_kro_7dbfc4_02.png" height="22" alt="kro"> | `kro` | **ཀྲོ་** | *kro* | Wrathful Syllable | Wrathful syllable *ka* + *ra-btags* + vowel *o* (*na-ro*) (*kro*) |
| `U+E017` | <img src="src/glyphs/glyph_dhā_7dbfc4_03.png" height="22" alt="dha"> | `dha` | **དྷཱ་** | *dhā* | Sanskrit Aspirate | Voiced aspirate *dha* + long vowel *ā* (*dhā*); also maps to standard `U+0F50` |
| `U+E018` | <img src="src/glyphs/glyph_gu_e5704d_00.png" height="22" alt="gu"> | `gu` | **གུ་** | *gu* | Vocalized Syllable | Root consonant *ga* + vowel *u* (*zhabs-kyu*) (*gu*) |
| `U+E019` | <img src="src/glyphs/glyph_ru_e5704d_01.png" height="22" alt="ru"> | `ru` | **རུ་** | *ru* | Vocalized Syllable | Root consonant *ra* + vowel *u* (*zhabs-kyu*) (*ru*) |
| `U+E01A` | <img src="src/glyphs/glyph_sprul_e5704d_02.png" height="22" alt="sprul"> | `sprul` | **སྤྲུལ་** | *sprul* | Head Ligature | Head consonant *sa* + root *pa* + *ra-btags* + vowel *u* + final *la* (*sprul*) |
| `U+E01B` | <img src="src/glyphs/glyph_sku_e5704d_04.png" height="22" alt="sku"> | `sku` | **སྐུ་** | *sku* | Head Ligature | Head consonant *sa* + root *ka* + vowel *u* (*zhabs-kyu*) (*sku*) |
| `U+E01C` | <img src="src/glyphs/glyph_dbyer_190fe0_06.png" height="22" alt="dbyer"> | `dbyer` | **དབྱེར་** | *dbyer* | Compound Syllable | Complex ligature: prefix *da* + root *ba* + *ya-btags* + vowel *e* + final *ra* (*dbyer*) |
| `U+E01D` | <img src="src/glyphs/glyph_med_190fe0_07.png" height="22" alt="med"> | `med` | **མེད་** | *med* | Vocalized Syllable | Consonant *ma* + vowel *e* (*'geng-bu*) + final *da* (*med*) |
| `U+E01E` | <img src="src/glyphs/glyph_pa_i_190fe0_08.png" height="22" alt="pa_i"> | `pa_i` | **པའི་** | *pa'i* | Particle Ligature | Consonant *pa* + genitive diacritic ligature *'i* (*pa'i*) |
| `U+E01F` | <img src="src/glyphs/glyph_zab_190fe0_09.png" height="22" alt="zab"> | `zab` | **ཟབ་** | *zab* | Root + Final | Angular sibilant *za* + final consonant *ba* (*zab*) |
| `U+E020` | <img src="src/glyphs/glyph_tig_190fe0_10.png" height="22" alt="tig"> | `tig` | **ཏིག་** | *tig* | Vocalized Syllable | Consonant *ta* + top vowel *i* (*gi-gu*) + final consonant *ga* (*tig*) |
| `U+E021` | <img src="src/glyphs/glyph_nyams_190fe0_11.png" height="22" alt="nyams"> | `nyams` | **ཉམས་** | *nyams* | Compound Syllable | Palatal nasal *nya* + final *ma* + post-suffix *sa* (*nyams*) |
| `U+E022` | <img src="src/glyphs/glyph_len_190fe0_12.png" height="22" alt="len"> | `len` | **ལེན་** | *len* | Vocalized Syllable | Consonant *la* + vowel *e* (*'geng-bu*) + final consonant *na* (*len*) |
| `U+E023` | <img src="src/glyphs/glyph_gyi_190fe0_13.png" height="22" alt="gyi"> | `gyi` | **གྱི་** | *gyi* | Particle Ligature | Genitive particle: root *ga* + subjoined *ya-btags* + top vowel *i* (*gyi*) |
| `U+E024` | <img src="src/glyphs/glyph_mthil_190fe0_14.png" height="22" alt="mthil"> | `mthil` | **མཐིལ་** | *mthil* | Compound Syllable | Prefix *ma* + aspirated dental *tha* + top vowel *i* + final consonant *la* (*mthil*) |
| `U+E025` | <img src="src/glyphs/glyph_bzhugs_190fe0_15.png" height="22" alt="bzhugs"> | `bzhugs` | **བཞུགས་** | *bzhugs* | Compound Syllable | Prefix *ba* + root *zha* + bottom vowel *u* + final *ga* + post-suffix *sa* (*bzhugs*) |
| `U+E026` | <img src="src/glyphs/glyph_so_190fe0_16.png" height="22" alt="so"> | `so` | **སོ་** | *so* | Vocalized Syllable | Consonant *sa* + top vowel *o* (*na-ro*) (*so*) |
| `U+E027` | <img src="src/glyphs/glyph_guhya_190fe0_17.png" height="22" alt="guhya"> | `guhya` | **གུཧྱ** | *guhya* | Sanskrit Invocation | Sanskrit secrecy seal: *ga* + /u/ + *ha* + *ya-btags* (*guhya*) |
| `U+E028` | <img src="src/glyphs/glyph_nama_fe9d0c_00.png" height="22" alt="nama"> | `nama` | **ན་མ་** | *nama* | Sanskrit Invocation | Sanskrit homage formula: dental nasal *na* + *ma* (*nama*) |
| `U+E029` | <img src="src/glyphs/glyph_oṃ_190fe0_00.png" height="22" alt="om"> | `om` | **ཨོཾ** | *oṃ* | Seed Syllable | Invocatory cosmic seed syllable: root *a* + *na-ro* + *anusvāra* bindu (*oṃ*) |
| `U+E02A` | <img src="src/glyphs/glyph_pā_d7c7aa_02.png" height="22" alt="pa_long"> | `pa_long` | **པཱ་** | *pā* | Sanskrit Vocalization | Consonant *pa* + Sanskrit elongated vowel diacritic /ā/ (*pā*) |
| `U+E02B` | <img src="src/glyphs/glyph_ṇi_d7c7aa_03.png" height="22" alt="ni"> | `ni` | **ཎི་** | *ṇi* | Retroflex Syllable | Retroflex nasal consonant *ṇa* + vowel *i* (*gi-gu*) (*ṇi*); also maps to standard `U+0F4E` |
| `U+E02C` | <img src="src/glyphs/glyph_ye_d7c7aa_04.png" height="22" alt="ye"> | `ye` | **ཡེ་** | *ye* | Vocalized Syllable | Palatal glide *ya* + vowel *e* (*'geng-bu*) (*ye*) |
| `U+E02D` | <img src="src/glyphs/glyph_ṇiye_8d81c9_03.png" height="22" alt="ni_ye"> | `ni_ye` | **ཎི་ཡེ་** | *ṇiye* | Joint Ligature | Continuous joint cipher ligature *ṇa* + *i* + *ya* + *e* (*ṇiye*) |
| `U+E02E` | <img src="src/glyphs/glyph_yi_190fe0_04.png" height="22" alt="yi"> | `yi` | **ཡི་** | *yi* | Vocalized Syllable | Palatal glide *ya* + top vowel *i* (*gi-gu*) (*yi*) |
| `U+E02F` | <img src="src/glyphs/glyph_dam_190fe0_05.png" height="22" alt="dam"> | `dam` | **དམ་** | *dam* | Root + Final | Consonant *da* + final consonant *ma* (*dam*) |

## Repository Contents

- `DakiniScript-Regular.otf`: Production OpenType vector font.
- `src/`:
  - `build_dakini_font.py`: Automated vectorizer toolchain converting segmented glyphs via `potrace` and `fonttools`.
  - `glyphs/`: High-resolution segmented source glyph images.
- `specimen/`:
  - `specimen.typ`: Typst source for the font specimen document.
  - `specimen.pdf`: Rendered font specimen.
- `OFL.txt`: SIL Open Font License 1.1.

## Installation

- **Linux:** Copy `DakiniScript-Regular.otf` to `~/.local/share/fonts/` and run `fc-cache -f`.
- **macOS:** Double-click `DakiniScript-Regular.otf` and click "Install Font".
- **Windows:** Right-click `DakiniScript-Regular.otf` and select "Install for all users".

## License

Released under the [SIL Open Font License 1.1](OFL.txt).
