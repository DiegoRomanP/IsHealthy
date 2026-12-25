from __future__ import annotations

import io
import math
from collections.abc import Sequence
from pathlib import Path
from typing import Any

_FALLBACK_VERSION = "fallback-hist-768-v1"
_ONNX_VERSION = "siglip2-base-p16-224-int8"
_IMAGE_SIZE = 224


def l2_normalize(vec: Sequence[float]) -> tuple[float, ...]:
    norm = math.sqrt(sum(v * v for v in vec))
    if norm == 0.0:
        return tuple(0.0 for _ in vec)
    return tuple(v / norm for v in vec)


def _fallback_histogram(image: bytes, dim: int) -> tuple[float, ...]:
    if not image:
        return tuple(0.0 for _ in range(dim))
    bins = [0.0] * dim
    if dim == 768:
        for idx, byte in enumerate(image):
            bins[byte] += 1.0
            bins[256 + byte] += 1.0 if idx % 2 == 0 else 0.0
            bins[512 + byte] += 1.0 if idx % 2 == 1 else 0.0
    else:
        for idx, byte in enumerate(image):
            bins[(byte + idx * 31) % dim] += 1.0
    return l2_normalize(bins)


class SigLip2OnnxEmbedder:
    def __init__(self, model_path: str = "", dim: int = 768) -> None:
        self._model_path = model_path.strip()
        self._dim = dim
        self._session: Any = None
        self._load_attempted = False

    def _ensure_session(self) -> Any:
        if self._load_attempted:
            return self._session
        self._load_attempted = True
        if not self._model_path or not Path(self._model_path).is_file():
            return None
        try:
            import onnxruntime as ort
        except ImportError:
            return None
        try:
            self._session = ort.InferenceSession(
                self._model_path,
                providers=["CPUExecutionProvider"],
            )
        except Exception:
            self._session = None
        return self._session

    @property
    def is_semantic(self) -> bool:
        return self._ensure_session() is not None

    @property
    def model_version(self) -> str:
        if self._ensure_session() is not None:
            return _ONNX_VERSION
        return _FALLBACK_VERSION

    def embed(self, image: bytes) -> tuple[float, ...]:
        if not image:
            return tuple(0.0 for _ in range(self._dim))
        session = self._ensure_session()
        if session is None:
            return _fallback_histogram(image, self._dim)
        try:
            import numpy as np
            from PIL import Image
        except ImportError:
            return _fallback_histogram(image, self._dim)
        try:
            with Image.open(io.BytesIO(image)) as opened:
                resample = getattr(Image, "Resampling", Image).BICUBIC
                rgb = opened.convert("RGB").resize((_IMAGE_SIZE, _IMAGE_SIZE), resample)
                arr = np.asarray(rgb, dtype=np.float32) / 255.0
            arr = (arr - 0.5) / 0.5
            chw = np.transpose(arr, (2, 0, 1))[None, ...]
            input_name = session.get_inputs()[0].name
            outputs = session.run(None, {input_name: chw})
            flat = [float(v) for v in outputs[0].reshape(-1)[: self._dim]]
            return l2_normalize(flat)
        except Exception:
            return _fallback_histogram(image, self._dim)
