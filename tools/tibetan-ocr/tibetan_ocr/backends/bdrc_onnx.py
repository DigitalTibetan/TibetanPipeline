"""BDRC ONNX pipeline backend (BDRC/PhotiLines_v2 + BDRC/Woodblock2b)."""

from __future__ import annotations

import json
import math
import os
import shutil
import time
from pathlib import Path
from typing import Any

import cv2
from huggingface_hub import hf_hub_download
import numpy as np
import numpy.typing as npt
import onnxruntime as ort
from PIL import Image
import pyewts

from ..layout import crop_box_with_midpoints, tag_line_roles
from .base import LineOcrResult, PageOcrResult

DEFAULT_LINE_MODEL_ID = "BDRC/PhotiLines_v2"
DEFAULT_OCR_MODEL_ID = "BDRC/Woodblock2b"


def _create_ewts() -> Any:
    return pyewts.pyewts() if hasattr(pyewts, "pyewts") else pyewts.EWTS()


def _preferred_providers() -> list[str]:
    avail = ort.get_available_providers()
    ordered = [p for p in ("CUDAExecutionProvider", "CPUExecutionProvider") if p in avail]
    return ordered or avail


def _resolve_onnx_model(repo_id: str, onnx_name: str) -> Path:
    """Downloads an ONNX model (and optional .data sidecar) into a non-symlink directory for ORT external-data safety."""
    onnx_path = Path(hf_hub_download(repo_id=repo_id, filename=onnx_name))
    data_path: Path | None = None
    try:
        data_path = Path(hf_hub_download(repo_id=repo_id, filename=f"{onnx_name}.data"))
    except Exception:
        data_path = None

    if data_path is None:
        return onnx_path

    # ORT forbids external data symlinks pointing to different HF blob subdirectories.
    cache_dir = Path.home() / ".cache" / "tibetan-pipeline" / "onnx" / repo_id.replace("/", "__")
    cache_dir.mkdir(parents=True, exist_ok=True)
    for src in (onnx_path, data_path):
        real_src = src.resolve()
        dst = cache_dir / src.name
        if dst.exists() and dst.stat().st_size == real_src.stat().st_size:
            continue
        if dst.exists() or dst.is_symlink():
            dst.unlink()
        try:
            os.link(real_src, dst)
        except OSError:
            shutil.copy2(real_src, dst)
    return cache_dir / onnx_path.name


def _sigmoid(x: npt.NDArray[np.float32]) -> npt.NDArray[np.float32]:
    x_clip = np.clip(x, -40.0, 40.0)
    return 1.0 / (1.0 + np.exp(-x_clip))


def _softmax(x: npt.NDArray[np.float32], axis: int = -1) -> npt.NDArray[np.float32]:
    x_max = np.max(x, axis=axis, keepdims=True)
    e = np.exp(x - x_max)
    return e / np.sum(e, axis=axis, keepdims=True)


def _binarize_rgb(img_rgb: npt.NDArray[np.uint8], block_size: int = 51, c: int = 13) -> npt.NDArray[np.uint8]:
    gray = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2GRAY)
    bw = cv2.adaptiveThreshold(
        gray,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        block_size,
        c,
    )
    return cv2.cvtColor(bw, cv2.COLOR_GRAY2RGB)


def _resize_keep_width(img: npt.NDArray[np.uint8], target_w: int) -> npt.NDArray[np.uint8]:
    h, w = img.shape[:2]
    target_h = max(1, round(h * (target_w / max(w, 1))))
    return cv2.resize(img, (target_w, target_h), interpolation=cv2.INTER_LINEAR)


def _resize_keep_height(img: npt.NDArray[np.uint8], target_h: int) -> npt.NDArray[np.uint8]:
    h, w = img.shape[:2]
    target_w = max(1, round(w * (target_h / max(h, 1))))
    return cv2.resize(img, (target_w, target_h), interpolation=cv2.INTER_LINEAR)


def _pad_to_width(img: npt.NDArray[np.uint8], target_w: int, target_h: int) -> npt.NDArray[np.uint8]:
    tmp = _resize_keep_width(img, target_w)
    h, _, c = tmp.shape
    if h >= target_h:
        return cv2.resize(tmp, (target_w, target_h), interpolation=cv2.INTER_LINEAR)
    top = (target_h - h) // 2
    bot = target_h - h - top
    return np.pad(tmp, ((top, bot), (0, 0), (0, 0)), mode="constant", constant_values=0)


def _pad_to_height(img: npt.NDArray[np.uint8], target_w: int, target_h: int) -> npt.NDArray[np.uint8]:
    tmp = _resize_keep_height(img, target_h)
    _, w, c = tmp.shape
    if w >= target_w:
        return cv2.resize(tmp, (target_w, target_h), interpolation=cv2.INTER_LINEAR)
    left = (target_w - w) // 2
    right = target_w - w - left
    return np.pad(tmp, ((0, 0), (left, right), (0, 0)), mode="constant", constant_values=0)


class BdrcOnnxBackend:
    """ONNX Runtime Tibetan OCR backend using PhotiLines_v2 + Woodblock2b."""

    name = "bdrc-onnx"

    def __init__(
        self,
        line_model_id: str = DEFAULT_LINE_MODEL_ID,
        ocr_model_id: str = DEFAULT_OCR_MODEL_ID,
        line_threshold: float = 0.9,
        tile_batch_size: int = 8,
    ) -> None:
        self.line_model_id = line_model_id
        self.ocr_model_id = ocr_model_id
        self.line_threshold = line_threshold
        self.tile_batch_size = tile_batch_size
        self._ewts = _create_ewts()

        # Download & configure PhotiLines_v2
        line_cfg_path = Path(hf_hub_download(repo_id=line_model_id, filename="config.json"))
        line_cfg = json.loads(line_cfg_path.read_text(encoding="utf-8"))
        line_onnx_name = line_cfg.get("onnx-model", "photilines_v2.onnx")
        line_onnx_path = _resolve_onnx_model(line_model_id, line_onnx_name)
        self._patch_size = int(line_cfg.get("patch_size", 512))

        providers = _preferred_providers()
        self._line_session = ort.InferenceSession(str(line_onnx_path), providers=providers)
        self._line_input = self._line_session.get_inputs()[0].name
        self._line_output = self._line_session.get_outputs()[0].name

        # Download & configure Woodblock2b
        ocr_cfg_path = Path(hf_hub_download(repo_id=ocr_model_id, filename="config.json"))
        ocr_cfg = json.loads(ocr_cfg_path.read_text(encoding="utf-8"))
        ocr_onnx_name = ocr_cfg.get("onnx-model", "OCRModel.onnx")
        ocr_onnx_path = _resolve_onnx_model(ocr_model_id, ocr_onnx_name)

        self._ocr_session = ort.InferenceSession(str(ocr_onnx_path), providers=providers)
        self._ocr_input = self._ocr_session.get_inputs()[0].name
        self._ocr_output = self._ocr_session.get_outputs()[0].name

        self._input_width = int(ocr_cfg.get("input_width", 3200))
        self._input_height = int(ocr_cfg.get("input_height", 100))
        self._squeeze_channel = str(ocr_cfg.get("squeeze_channel_dim", "yes")).lower() == "yes"
        self._swap_hw = str(ocr_cfg.get("swap_hw", "no")).lower() == "yes"
        self._add_blank = str(ocr_cfg.get("add_blank", "yes")).lower() == "yes"
        self._encoder = str(ocr_cfg.get("encoder", "wylie")).lower()

        charset_raw = ocr_cfg["charset"]
        self._charset = list(charset_raw) if isinstance(charset_raw, str) else list(charset_raw)
        self._vocab = ([" "] + self._charset) if self._add_blank else list(self._charset)

    def _detect_line_bboxes(self, rgb: npt.NDArray[np.uint8]) -> list[tuple[int, int, int, int]]:
        orig_h, orig_w = rgb.shape[:2]
        work = rgb
        if work.shape[1] > work.shape[0] and work.shape[1] > 4096:
            work = _resize_keep_width(work, 4096)
        elif work.shape[0] > work.shape[1] and work.shape[0] > 2048:
            work = _resize_keep_height(work, 2048)
        elif work.shape[0] < self._patch_size:
            work = _resize_keep_height(work, self._patch_size)

        ps = self._patch_size
        max_x = math.ceil(work.shape[1] / ps) * ps
        max_y = math.ceil(work.shape[0] / ps) * ps
        pad_x = max_x - work.shape[1]
        pad_y = max_y - work.shape[0]
        padded = np.pad(work, ((0, pad_y), (0, pad_x), (0, 0)), mode="constant", constant_values=255)

        x_steps = padded.shape[1] // ps
        y_steps = padded.shape[0] // ps
        patches: list[npt.NDArray[np.float32]] = []
        for row in np.split(padded, y_steps, axis=0):
            for tile in np.split(row, x_steps, axis=1):
                bw = _binarize_rgb(tile)
                patches.append(bw.astype(np.float32) / 255.0)

        batch_arr = np.transpose(np.stack(patches, axis=0), (0, 3, 1, 2))
        preds: list[npt.NDArray[np.float32]] = []
        for start in range(0, len(batch_arr), self.tile_batch_size):
            chunk = batch_arr[start : start + self.tile_batch_size]
            out = self._line_session.run([self._line_output], {self._line_input: chunk})[0]
            preds.append(np.squeeze(out, axis=1))
        pred_all = np.concatenate(preds, axis=0)
        pred_bin = np.where(_sigmoid(pred_all) > self.line_threshold, 1.0, 0.0).astype(np.float32)

        y_splits = np.split(pred_bin, y_steps, axis=0)
        merged = np.vstack([np.hstack(row_tiles) for row_tiles in y_splits])
        cropped = merged[: merged.shape[0] - pad_y, : merged.shape[1] - pad_x]
        resized_mask = cv2.resize(cropped, (orig_w, orig_h), interpolation=cv2.INTER_LINEAR)
        mask_u8 = (np.where(resized_mask > 0.5, 255, 0)).astype(np.uint8)

        contours, _ = cv2.findContours(mask_u8, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        raw_boxes: list[tuple[int, int, int, int]] = []
        for cnt in contours:
            if cv2.contourArea(cnt) < 180:
                continue
            x, y, w, h = cv2.boundingRect(cnt)
            # Filter tiny fragments and vertical 90-deg rotated margin boxes.
            if w < 40 or h < 8:
                continue
            if h > 1.8 * w and w < 100:
                continue
            raw_boxes.append((x, y, x + w, y + h))

        return _merge_and_sort_line_boxes(raw_boxes)

    def _prepare_line_tensor(self, crop_rgb: npt.NDArray[np.uint8]) -> npt.NDArray[np.float32]:
        h = crop_rgb.shape[0]
        white_pad = np.full((h, h, 3), 255, dtype=np.uint8)
        pre_padded = np.hstack([white_pad, crop_rgb, white_pad])

        w_ratio = self._input_width / max(pre_padded.shape[1], 1)
        h_ratio = self._input_height / max(pre_padded.shape[0], 1)
        if w_ratio <= h_ratio:
            fitted = _pad_to_width(pre_padded, self._input_width, self._input_height)
        else:
            fitted = _pad_to_height(pre_padded, self._input_width, self._input_height)

        resized = cv2.resize(fitted, (self._input_width, self._input_height), interpolation=cv2.INTER_LINEAR)
        bw = _binarize_rgb(resized)
        gray = cv2.cvtColor(bw, cv2.COLOR_RGB2GRAY)
        tensor = gray.reshape((1, self._input_height, self._input_width)).astype(np.float32)
        tensor = (tensor / 127.5) - 1.0
        if self._swap_hw:
            tensor = np.transpose(tensor, (0, 2, 1))
        if not self._squeeze_channel:
            tensor = np.expand_dims(tensor, axis=1)
        return tensor

    def _decode_ctc(self, logits: npt.NDArray[np.float32]) -> tuple[str, float]:
        arr = np.squeeze(logits)
        if arr.ndim == 2 and arr.shape[0] == len(self._vocab) and arr.shape[1] != len(self._vocab):
            arr = arr.T
        probs = _softmax(arr.astype(np.float32), axis=-1)
        best_idx = np.argmax(probs, axis=-1)
        best_prob = np.max(probs, axis=-1)

        chars: list[str] = []
        confs: list[float] = []
        prev = -1
        for idx, conf in zip(best_idx.tolist(), best_prob.tolist()):
            if idx != prev and idx != 0 and idx < len(self._vocab):
                chars.append(self._vocab[idx])
                confs.append(float(conf))
            prev = idx

        raw_text = "".join(chars).strip()
        mean_conf = float(sum(confs) / len(confs)) if confs else 0.0
        return raw_text, mean_conf

    def detect_lines(self, image: Image.Image) -> list[tuple[int, int, int, int]]:
        """Detects sorted line bounding boxes (x0, y0, x1, y1) on an image."""
        rgb = np.asarray(image.convert("RGB"))
        return self._detect_line_bboxes(rgb)

    def recognize_line(self, line_crop: Image.Image) -> LineOcrResult:
        """Recognizes a single cropped line image via Woodblock2b Easter2b ONNX."""
        rgb = np.asarray(line_crop.convert("RGB"))
        tensor = self._prepare_line_tensor(rgb)
        logits = self._ocr_session.run([self._ocr_output], {self._ocr_input: tensor})[0]
        raw_str, conf = self._decode_ctc(logits)
        if self._encoder == "wylie":
            # Woodblock2b Wylie charset encodes Tibetan tsheg as '§'.
            unicode_text = self._ewts.toUnicode(raw_str.replace("§", " ")).replace("§", "་").strip()
            return LineOcrResult(text=unicode_text, confidence=round(conf, 4), raw_wylie=raw_str)
        return LineOcrResult(text=raw_str, confidence=round(conf, 4))

    def recognize_page(self, image: Image.Image) -> PageOcrResult:
        """Segments lines with PhotiLines_v2 and recognizes each line with Woodblock2b."""
        rgb = np.asarray(image.convert("RGB"))
        img_h, img_w = rgb.shape[:2]

        t0 = time.perf_counter()
        boxes = self._detect_line_bboxes(rgb)
        lines: list[LineOcrResult] = []
        for idx, (x0, y0, x1, y1) in enumerate(boxes):
            cx0, cy0, cx1, cy1 = crop_box_with_midpoints(boxes, idx, img_w, img_h, pad_x=14)
            crop = Image.fromarray(rgb[cy0:cy1, cx0:cx1])
            res = self.recognize_line(crop)
            res.bbox = (x0, y0, x1, y1)
            if res.text:
                lines.append(res)
        tag_line_roles(lines)
        elapsed = time.perf_counter() - t0

        return PageOcrResult(
            backend=self.name,
            text="\n".join(ln.text for ln in lines),
            lines=lines,
            elapsed_s=round(elapsed, 3),
            peak_vram_mb=None,
            meta={
                "line_model_id": self.line_model_id,
                "ocr_model_id": self.ocr_model_id,
                "line_providers": self._line_session.get_providers(),
                "ocr_providers": self._ocr_session.get_providers(),
                "detected_raw_boxes": len(boxes),
            },
        )


def _merge_and_sort_line_boxes(boxes: list[tuple[int, int, int, int]]) -> list[tuple[int, int, int, int]]:
    """Merges broken collinear fragments on the same baseline, drops isolated ornament blobs, and sorts top-to-bottom."""
    if not boxes:
        return []
    boxes_sorted = sorted(boxes, key=lambda b: ((b[1] + b[3]) / 2.0, b[0]))
    merged: list[list[int]] = []
    for x0, y0, x1, y1 in boxes_sorted:
        h = y1 - y0
        placed = False
        for cur in merged:
            cy0, cy1 = cur[1], cur[3]
            ch = cy1 - cy0
            v_overlap = max(0, min(y1, cy1) - max(y0, cy0))
            h_gap = max(0, max(x0 - cur[2], cur[0] - x1))
            if v_overlap >= 0.45 * min(h, ch) and h_gap <= max(180, int(4.5 * max(h, ch))):
                cur[0] = min(cur[0], x0)
                cur[1] = min(cur[1], y0)
                cur[2] = max(cur[2], x1)
                cur[3] = max(cur[3], y1)
                placed = True
                break
        if not placed:
            merged.append([x0, y0, x1, y1])

    has_body_line = any((b[2] - b[0]) >= 250 for b in merged)
    if has_body_line:
        merged = [b for b in merged if not ((b[2] - b[0]) < 140 and (b[3] - b[1]) < 80)]

    merged.sort(key=lambda b: ((b[1] + b[3]) / 2.0, b[0]))
    return [(b[0], b[1], b[2], b[3]) for b in merged]
