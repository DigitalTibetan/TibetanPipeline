"""Tibetan-Sanskrit mantra and dhāraṇī validator for Stage 3/4 proofreading."""

from __future__ import annotations

import re
import unicodedata

# Canonical Sanskrit-in-Tibetan mantra forms mapped to IAST and known variants.
# Keys are normalized (tsheg-stripped) Tibetan mantra tokens/phrases.
CANONICAL_SANSKRIT_TERMS: dict[str, dict[str, object]] = {
    "ཨརྒྷཾ": {
        "canonical": "ཨརྒྷཾ",
        "iast": "arghaṃ",
        "bad_typed": ("ཨརྑྷཾ", "ཨརྐྷཾ"),
        "woodblock_variants": (),
    },
    "པཱདྱཾ": {
        "canonical": "པཱདྱཾ",
        "iast": "pādyaṃ",
        "bad_typed": (),
        "woodblock_variants": ("པཱཏྱཾ",),
    },
    "པུཥྤེ": {
        "canonical": "པུཥྤེ",
        "iast": "puṣpe",
        "bad_typed": (),
        "woodblock_variants": ("པུཥྤེ",),
    },
    "དྷཱུཔེ": {
        "canonical": "དྷཱུཔེ",
        "iast": "dhūpe",
        "bad_typed": (),
        "woodblock_variants": (),
    },
    "ཨཱལོཀེ": {
        "canonical": "ཨཱ་ལོ་ཀེ",
        "iast": "āloke",
        "bad_typed": (),
        "woodblock_variants": (),
    },
    "གནྡྷེ": {
        "canonical": "གནྡྷེ",
        "iast": "gandhe",
        "bad_typed": (),
        "woodblock_variants": ("གྷནྡྷེ",),
    },
    "ནཻཝིདྱེ": {
        "canonical": "ནཻ་ཝིདྱེ",
        "iast": "naivedye",
        "bad_typed": (),
        "woodblock_variants": (),
    },
    "ཤབྡ": {
        "canonical": "ཤབྡ",
        "iast": "śabda",
        "bad_typed": (),
        "woodblock_variants": ("ཤཔྟ",),
    },
    "སྤརྴེ": {
        "canonical": "སྤརྴེ",
        "iast": "sparśe",
        "bad_typed": ("སྤཪྴེ",),
        "woodblock_variants": (),
    },
    "བལིངྟ": {
        "canonical": "བ་ལིངྟ",
        "iast": "baliṃta",
        "bad_typed": (),
        "woodblock_variants": ("པལིངྟ", "པལིཾཏ"),
    },
    "བལིཾཏ": {
        "canonical": "བ་ལིཾ་ཏ",
        "iast": "baliṃta",
        "bad_typed": (),
        "woodblock_variants": ("པལིཾཏ", "པལིངྟ"),
    },
    "ཨམྲྀཏ": {
        "canonical": "ཨ་མྲྀ་ཏ",
        "iast": "amṛta",
        "bad_typed": (),
        "woodblock_variants": (),
    },
    "པཉྩ": {
        "canonical": "པཉྩ",
        "iast": "pañca",
        "bad_typed": (),
        "woodblock_variants": (),
    },
    "རཀྟ": {
        "canonical": "རཀྟ",
        "iast": "rakta",
        "bad_typed": (),
        "woodblock_variants": (),
    },
    "པུཥྚིཾ": {
        "canonical": "པུཥྚིཾ",
        "iast": "puṣṭiṃ",
        "bad_typed": (),
        "woodblock_variants": ("བུཥྚིཾ",),
    },
    "ཤཱནྟིཾ": {
        "canonical": "ཤཱནྟིཾ",
        "iast": "śāntiṃ",
        "bad_typed": (),
        "woodblock_variants": (),
    },
    "ཝཤཾ": {
        "canonical": "ཝ་ཤཾ",
        "iast": "vaśaṃ",
        "bad_typed": (),
        "woodblock_variants": (),
    },
    "མཱརཡ": {
        "canonical": "མཱ་ར་ཡ",
        "iast": "māraya",
        "bad_typed": (),
        "woodblock_variants": (),
    },
    "དེཝ": {
        "canonical": "དེ་ཝ",
        "iast": "deva",
        "bad_typed": (),
        "woodblock_variants": ("དྷཻཝ", "ངྷེཝ", "དྷེཝ"),
    },
    "ཌཱཀིནཱི": {
        "canonical": "ཌཱ་ཀི་ནཱི",
        "iast": "ḍākinī",
        "bad_typed": (),
        "woodblock_variants": ("དྷཱཀིནཱི",),
    },
    "ཀཱིལཡ": {
        "canonical": "ཀཱི་ལ་ཡ",
        "iast": "kīlaya",
        "bad_typed": (),
        "woodblock_variants": ("ཀིལཡ",),
    },
    "ཀཱིལིཀཱིལཡ": {
        "canonical": "ཀཱི་ལི་ཀཱི་ལ་ཡ",
        "iast": "kīli kīlaya",
        "bad_typed": (),
        "woodblock_variants": ("ཀིལིཀིལཡ",),
    },
    "དུཥྚཱན": {
        "canonical": "དུཥྚཱན",
        "iast": "duṣṭān",
        "bad_typed": ("དུཥྚྭན",),
        "woodblock_variants": ("དུཥྚན",),
    },
    "བིགྷྣཱན": {
        "canonical": "བིགྷྣཱན",
        "iast": "vighnān",
        "bad_typed": ("བིགྷྣཾན", "བིགྷྣྃ"),
        "woodblock_variants": ("བིགྷཱུཾ",),
    },
    "པྲཏཱིཙྪ": {
        "canonical": "པྲ་ཏཱིཙྪ",
        "iast": "pratīccha",
        "bad_typed": (),
        "woodblock_variants": (),
    },
    "སཏྭ": {
        "canonical": "སཏྭ",
        "iast": "sattva",
        "bad_typed": (),
        "woodblock_variants": (),
    },
    "རཀྵ": {
        "canonical": "རཀྵ",
        "iast": "rakṣa",
        "bad_typed": (),
        "woodblock_variants": (),
    },
    "ཁཱཧི": {
        "canonical": "ཁཱ་ཧི",
        "iast": "khāhi",
        "bad_typed": (),
        "woodblock_variants": (),
    },
}

_STRIP_DELIM_RE = re.compile(r"[\s\u0F0B\u0F0C\u0F0D\u0F0E\u0F14]+")


def _compact(text: str) -> str:
    return _STRIP_DELIM_RE.sub("", unicodedata.normalize("NFC", text))


def _fold_encoding_variants(text: str) -> str:
    """Folds pure graphic/diacritic encoding conventions (ཾ/ྃ, ཿ, ཱ length, ཪ/ར)."""
    s = _compact(text)
    s = s.replace("\u0F83", "\u0F7E")  # ྃ -> ཾ
    s = s.replace("\u0F7F", "")        # drop trailing visarga ཿ
    s = s.replace("\u0F71", "")        # drop long vowel a-chung ཱ
    s = s.replace("\u0F6A", "\u0F62")  # fixed-form ra ཪ -> ར
    return s


def adjudicate_sanskrit_diff(
    typed_text: str,
    ocr_text: str,
    ctx_left: str = "",
    ctx_right: str = "",
) -> dict[str, str]:
    """Evaluates a Sanskrit mantra discrepancy against canonical Vajrayana terms and graphic variants."""
    t_cmp = _compact(typed_text)
    o_cmp = _compact(ocr_text)
    l_cmp = _compact(ctx_left[-24:])
    r_cmp = _compact(ctx_right[:24])

    t_phrase = f"{l_cmp}{t_cmp}{r_cmp}"
    o_phrase = f"{l_cmp}{o_cmp}{r_cmp}"

    for key, info in CANONICAL_SANSKRIT_TERMS.items():
        canonical = str(info["canonical"])
        iast = str(info["iast"])
        bad_typed = tuple(str(x) for x in info["bad_typed"])  # type: ignore[attr-defined]
        wb_vars = tuple(str(x) for x in info["woodblock_variants"])  # type: ignore[attr-defined]

        # Case 1: Typed text has canonical Sanskrit while woodblock/OCR has a voicing/archaic quirk.
        t_has_canon = key in t_phrase and (key in t_cmp or any(v in o_cmp for v in wb_vars))
        o_has_var = any(v in o_phrase for v in wb_vars)
        if t_has_canon and o_has_var:
            return {
                "verdict": "keep_typed_woodblock_variant",
                "canonical": canonical,
                "iast": iast,
                "rationale": f"Typed matches canonical Sanskrit ({iast}); woodblock shows voicing/orthographic variant.",
            }

        # Case 2: Woodblock/OCR has canonical Sanskrit while typed text has a known conversion/typist corruption.
        o_has_canon = key in o_phrase and (key in o_cmp or any(b in t_cmp for b in bad_typed))
        t_has_bad = any(b in t_phrase for b in bad_typed)
        if o_has_canon and t_has_bad:
            return {
                "verdict": "prefer_woodblock_canonical",
                "canonical": canonical,
                "iast": iast,
                "rationale": f"Woodblock has canonical Sanskrit ({iast}); typed form looks like a font-table/typing corruption.",
            }

    # Case 3: Pure anusvāra (ཾ vs ྃ), visarga (ཿ), vowel-length (ཱ), or syllable-split difference.
    if _fold_encoding_variants(typed_text) == _fold_encoding_variants(ocr_text):
        return {
            "verdict": "encoding_variant",
            "canonical": typed_text,
            "iast": "",
            "rationale": "Pure Sanskrit diacritic/notation variant (anusvāra ཾ/ྃ, vowel length ཱ, or visarga ཿ).",
        }

    return {
        "verdict": "check_mantra",
        "canonical": "",
        "iast": "",
        "rationale": "Sanskrit mantra discrepancy; verify visually against the woodblock crop.",
    }
