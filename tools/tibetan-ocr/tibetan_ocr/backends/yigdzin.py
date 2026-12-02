"""BDRC Yigdzin 1 (BDRC/tibetan-ocr) Hugging Face Transformers backend."""

from __future__ import annotations

import importlib.util
import logging
import time
from pathlib import Path
from typing import Any

from huggingface_hub import hf_hub_download
from PIL import Image

from .base import LineOcrResult, PageOcrResult

logger = logging.getLogger(__name__)

DEFAULT_MODEL_ID = "BDRC/tibetan-ocr"
DEFAULT_PROMPT = "Extract all Tibetan text. Preserve line breaks."


def _load_dry_processor_factory(model_id: str) -> Any | None:
    """Downloads and imports BDRC's DRY anti-loop logits processor factory if present."""
    try:
        path = Path(hf_hub_download(repo_id=model_id, filename="dry_logits_processor.py"))
        spec = importlib.util.spec_from_file_location("bdrc_dry_logits_processor", path)
        if spec is None or spec.loader is None:
            return None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return getattr(mod, "make_hf_dry_processor", None)
    except Exception as exc:
        logger.warning("Could not load DRY logits processor from %s: %s", model_id, exc)
        return None


def _build_non_tibetan_stopper(torch_mod: Any, processor: Any, prompt_len: int) -> Any:
    """Builds a StoppingCriteria that aborts early if the page output is non-Tibetan (e.g. English foreword)."""
    from transformers import StoppingCriteria

    class _NonTibetanStoppingCriteria(StoppingCriteria):
        def __init__(self) -> None:
            self.aborted = False

        def __call__(self, input_ids: Any, scores: Any, **kwargs: Any) -> Any:
            gen_len = int(input_ids.shape[1]) - prompt_len
            should_stop = False
            if gen_len >= 48 and gen_len % 16 == 0:
                text = processor.batch_decode(input_ids[:, prompt_len:], skip_special_tokens=True)[0]
                non_ws = [c for c in text if not c.isspace()]
                if len(non_ws) >= 24:
                    ascii_alpha = sum(1 for c in non_ws if ("A" <= c <= "Z") or ("a" <= c <= "z"))
                    tib = sum(1 for c in non_ws if "\u0f00" <= c <= "\u0fff")
                    if (ascii_alpha / len(non_ws)) > 0.60 and (tib / len(non_ws)) < 0.15:
                        self.aborted = True
                        should_stop = True
            return torch_mod.full((input_ids.shape[0],), should_stop, device=input_ids.device, dtype=torch_mod.bool)

    return _NonTibetanStoppingCriteria()


class YigdzinBackend:
    """Vision-first Tibetan OCR backend powered by BDRC/tibetan-ocr (Yigdzin 1)."""

    name = "yigdzin"

    def __init__(
        self,
        model_id: str = DEFAULT_MODEL_ID,
        device: str | None = None,
        max_new_tokens: int = 2560,
        use_dry: bool = True,
    ) -> None:
        import torch
        from transformers import AutoModelForImageTextToText, AutoProcessor

        self.model_id = model_id
        self.max_new_tokens = max_new_tokens
        self._torch = torch

        if device is None:
            device = "cuda" if torch.cuda.is_available() else "cpu"
        self.device = device
        dtype = torch.bfloat16 if device.startswith("cuda") else torch.float32

        self.processor = AutoProcessor.from_pretrained(model_id)
        self.model = AutoModelForImageTextToText.from_pretrained(
            model_id,
            dtype=dtype,
            device_map=device if device.startswith("cuda") else None,
        )
        if not device.startswith("cuda"):
            self.model = self.model.to(device)
        # BDRC/tibetan-ocr config.json ships with use_cache=False from training; enable KV cache for inference.
        self.model.config.use_cache = True
        if hasattr(self.model.config, "text_config"):
            self.model.config.text_config.use_cache = True
        self.model.eval()

        self._make_dry = _load_dry_processor_factory(model_id) if use_dry else None

    def _infer_image(
        self,
        image: Image.Image,
        max_new_tokens: int | None = None,
    ) -> tuple[str, float, float | None, bool]:
        torch = self._torch
        rgb = image.convert("RGB")
        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "image"},
                    {"type": "text", "text": DEFAULT_PROMPT},
                ],
            }
        ]
        prompt = self.processor.apply_chat_template(
            messages,
            add_generation_prompt=True,
            tokenize=False,
        )
        inputs = self.processor(text=[prompt], images=[rgb], return_tensors="pt").to(self.model.device)
        # Required by BDRC/tibetan-ocr: enforce sequential 1-D M-RoPE image-token positions.
        inputs["mm_token_type_ids"] = torch.zeros_like(inputs["input_ids"])

        prompt_len = int(inputs["input_ids"].shape[1])
        budget = max_new_tokens if max_new_tokens is not None else (4096 if rgb.height > rgb.width else self.max_new_tokens)

        from transformers import StoppingCriteriaList

        non_tib_stopper = _build_non_tibetan_stopper(torch, self.processor, prompt_len)
        gen_kwargs: dict[str, Any] = {
            "do_sample": False,
            "use_cache": True,
            "max_new_tokens": budget,
            "stopping_criteria": StoppingCriteriaList([non_tib_stopper]),
        }
        if self._make_dry is not None:
            from transformers import LogitsProcessorList

            gen_kwargs["logits_processor"] = LogitsProcessorList(
                [
                    self._make_dry(
                        prompt_len=prompt_len,
                        multiplier=0.8,
                        base=1.75,
                        allowed_length=12,
                    )
                ]
            )

        if self.device.startswith("cuda"):
            torch.cuda.reset_peak_memory_stats()
            torch.cuda.synchronize()
        t0 = time.perf_counter()
        with torch.inference_mode():
            out = self.model.generate(**inputs, **gen_kwargs)
        if self.device.startswith("cuda"):
            torch.cuda.synchronize()
        elapsed = time.perf_counter() - t0

        peak_vram_mb: float | None = None
        if self.device.startswith("cuda"):
            peak_vram_mb = round(torch.cuda.max_memory_allocated() / (1024.0 * 1024.0), 1)

        if non_tib_stopper.aborted:
            return "", elapsed, peak_vram_mb, True

        decoded = self.processor.batch_decode(
            out[:, prompt_len:],
            skip_special_tokens=True,
        )[0].strip()
        return decoded, elapsed, peak_vram_mb, False

    def recognize_page(self, image: Image.Image) -> PageOcrResult:
        """Recognizes a full page image and splits output lines."""
        text, elapsed, peak_vram_mb, aborted = self._infer_image(image)
        lines = [LineOcrResult(text=ln.strip()) for ln in text.splitlines() if ln.strip()]
        return PageOcrResult(
            backend=self.name,
            text=text,
            lines=lines,
            elapsed_s=round(elapsed, 3),
            peak_vram_mb=peak_vram_mb,
            meta={
                "model_id": self.model_id,
                "device": self.device,
                "use_cache": True,
                "dry_enabled": self._make_dry is not None,
                "aborted_non_tibetan": aborted,
            },
        )

    def recognize_line(self, line_crop: Image.Image) -> LineOcrResult:
        """Recognizes a single cropped text line."""
        text, _, _, _ = self._infer_image(line_crop, max_new_tokens=512)
        return LineOcrResult(text=" ".join(text.splitlines()).strip())
