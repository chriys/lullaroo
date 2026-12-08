"""Stdlib WAV encoding/validation for the sidecar."""

from __future__ import annotations

import io
import wave

import numpy as np


def encode_wav(samples: np.ndarray, sample_rate: int = 44_100) -> bytes:
    """Encode ``(channels, frames)`` float32 in [-1, 1] as 16-bit PCM WAV."""
    data = np.asarray(samples, dtype=np.float32)
    if data.ndim == 1:
        data = np.stack([data, data])
    if data.ndim != 2:
        raise ValueError(f"expected (channels, frames), got {data.shape}")
    if data.shape[0] == 1:
        data = np.repeat(data, 2, axis=0)
    if data.shape[0] != 2:
        raise ValueError(f"expected mono or stereo, got {data.shape[0]} channels")

    pcm = (np.clip(data, -1.0, 1.0).T * 32767.0).astype("<i2")
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(2)
        handle.setsampwidth(2)
        handle.setframerate(int(sample_rate))
        handle.writeframes(pcm.tobytes())
    return buffer.getvalue()


def wav_duration(data: bytes) -> float:
    with wave.open(io.BytesIO(data), "rb") as handle:
        rate = handle.getframerate()
        frames = handle.getnframes()
    if rate <= 0:
        return 0.0
    return frames / rate
