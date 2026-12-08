"""Smoke-test the self-hosted Stable Audio 3 sidecar.

Examples:
    uv run python scripts/probe_sfx.py --url http://127.0.0.1:8765
    uv run python scripts/probe_sfx.py --durations 2 8 24 --out /tmp/sfx
"""

from __future__ import annotations

import argparse
import io
import json
import time
import wave
from pathlib import Path

import httpx


def wav_info(data: bytes) -> tuple[int, int, float]:
    with wave.open(io.BytesIO(data), "rb") as handle:
        return (
            handle.getframerate(),
            handle.getnchannels(),
            handle.getnframes() / handle.getframerate(),
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8765")
    parser.add_argument("--prompt", default="rain on a tin roof, close perspective")
    parser.add_argument("--durations", type=float, nargs="+", default=[2.0, 8.0, 24.0])
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", type=Path, default=Path("/tmp/lullaroo-sfx"))
    parser.add_argument("--token", default="")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    headers = {"X-SFX-Token": args.token} if args.token else {}
    base = args.url.rstrip("/")
    with httpx.Client(timeout=300.0) as client:
        health = client.get(f"{base}/healthz")
        print("health", health.status_code, health.text[:300])
        if health.status_code != 200:
            return 1

        for duration in args.durations:
            started = time.perf_counter()
            response = client.post(
                f"{base}/v1/sfx",
                json={
                    "prompt": args.prompt,
                    "duration_s": duration,
                    "seed": args.seed,
                    "steps": 8,
                    "cfg_scale": 1.0,
                },
                headers=headers,
            )
            elapsed = time.perf_counter() - started
            if response.status_code != 200:
                print(f"{duration:g}s -> HTTP {response.status_code}: {response.text[:300]}")
                continue
            rate, channels, actual = wav_info(response.content)
            path = args.out / f"sfx-{duration:g}s.wav"
            path.write_bytes(response.content)
            print(
                json.dumps(
                    {
                        "requested_s": duration,
                        "actual_s": round(actual, 3),
                        "sample_rate": rate,
                        "channels": channels,
                        "bytes": len(response.content),
                        "elapsed_s": round(elapsed, 3),
                        "rtf": round(elapsed / max(actual, 0.001), 3),
                        "path": str(path),
                    }
                )
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
