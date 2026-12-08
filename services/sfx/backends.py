"""Model backends for the SFX sidecar."""

from __future__ import annotations

import logging
import math
import zlib
from typing import Protocol

import numpy as np

from services.sfx.config import SFXServiceSettings

logger = logging.getLogger("lullaroo.sfx_service")

SAMPLE_RATE = 44_100


class SFXBackend(Protocol):
    name: str
    model: str
    device: str
    sample_rate: int

    def generate(
        self,
        *,
        prompt: str,
        duration_s: float,
        seed: int,
        steps: int,
        cfg_scale: float,
    ) -> np.ndarray: ...

    def close(self) -> None: ...


class FakeBackend:
    """Deterministic tone generator for tests and pipeline development."""

    name = "fake"
    model = "fake-sfx"
    device = "cpu"
    sample_rate = SAMPLE_RATE

    def generate(
        self,
        *,
        prompt: str,
        duration_s: float,
        seed: int,
        steps: int,
        cfg_scale: float,
    ) -> np.ndarray:
        del steps, cfg_scale
        duration = max(0.1, float(duration_s))
        frames = max(1, int(round(duration * SAMPLE_RATE)))
        t = np.arange(frames, dtype=np.float32) / SAMPLE_RATE
        salt = seed if seed >= 0 else zlib.crc32(prompt.encode("utf-8"))
        base = 160.0 + float(salt % 180)
        wobble = 1.0 + 0.015 * np.sin(2 * math.pi * 0.31 * t)
        envelope = np.minimum(1.0, t / 0.08) * np.minimum(
            1.0, np.maximum(0.0, duration - t) / 0.25
        )
        left = 0.07 * envelope * np.sin(2 * math.pi * base * wobble * t)
        right = 0.07 * envelope * np.sin(2 * math.pi * (base * 1.006) * wobble * t)
        return np.stack([left, right]).astype(np.float32)

    def close(self) -> None:
        return None


class TorchSA3Backend:
    """Official Stable Audio 3 PyTorch path (CPU or CUDA)."""

    name = "torch"
    sample_rate = SAMPLE_RATE

    def __init__(self, settings: SFXServiceSettings) -> None:
        import torch
        from stable_audio_3 import StableAudioModel

        torch.set_num_threads(max(1, int(settings.sa3_threads)))
        self._torch = torch
        self.model = settings.resolved_model
        self.device = settings.sa3_device
        self._model = StableAudioModel.from_pretrained(
            self.model,
            device=self.device,
        )
        logger.info("loaded Stable Audio 3 %s on %s", self.model, self.device)

    def generate(
        self,
        *,
        prompt: str,
        duration_s: float,
        seed: int,
        steps: int,
        cfg_scale: float,
    ) -> np.ndarray:
        with self._torch.inference_mode():
            audio = self._model.generate(
                prompt=prompt,
                duration=float(duration_s),
                steps=int(steps),
                cfg_scale=float(cfg_scale),
                seed=int(seed),
            )
        tensor = audio[0].detach().float().cpu().numpy()
        return np.clip(tensor, -1.0, 1.0).astype(np.float32)

    def close(self) -> None:
        self._model = None
        if self.device == "cuda" and self._torch.cuda.is_available():
            self._torch.cuda.empty_cache()


def build_backend(settings: SFXServiceSettings) -> SFXBackend:
    if settings.sa3_backend == "fake":
        logger.info("using fake SFX backend (no model weights)")
        return FakeBackend()
    return TorchSA3Backend(settings)
