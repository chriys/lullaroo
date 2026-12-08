# Stable Audio 3 SFX sidecar

Self-hosted sound-effects generation for Lullaroo.  The studio calls
`POST /v1/sfx`; the sidecar loads one Stable Audio 3 checkpoints at startup and
returns 44.1 kHz stereo WAV.

## Model

- Default: `stabilityai/stable-audio-3-small-sfx` (433M, CPU, 120 s).
- Optional: `stabilityai/stable-audio-3-medium` (1.4B, CUDA + FlashAttention 2,
  ~6.5 GB VRAM, 380 s).  Same API; change `SA3_MODEL`/`SA3_DEVICE`.
- `stable-audio-3-large` is API-only and cannot be self-hosted.
- Weights are gated under the [Stability AI Community License](https://stability.ai/license):
  accept the license on the model page, create a read token, and keep the
  `Powered by Stability AI` attribution in the product/package.

## Fake backend (no weights)

Useful for pipeline development and tests:

```bash
SA3_BACKEND=fake uv run uvicorn services.sfx.app:app --port 8765
curl -X POST http://127.0.0.1:8765/v1/sfx \
  -H 'Content-Type: application/json' \
  -d '{"prompt":"rain on a tin roof","duration_s":5}' -o /tmp/sfx.wav
```

## Real backend

```bash
uv sync --project services/sfx
export HF_TOKEN=hf_...
export HF_HOME=$PWD/data/hf
export SA3_MODEL=small-sfx
export SA3_DEVICE=cpu
export SA3_THREADS=4
PYTHONPATH=. uv run --project services/sfx uvicorn services.sfx.app:app --port 8765
```

The first run downloads ~3.5 GB into `$HF_HOME/hub`.  In production the
Dockerfile prefetches the weights at build time and the runtime sets
`HF_HUB_OFFLINE=1`.

## API

`POST /v1/sfx`

```json
{"prompt": "door slams shut in an old house", "duration_s": 4, "seed": 42,
 "steps": 8, "cfg_scale": 1.0}
```

Response: `audio/wav` (44.1 kHz stereo) with `X-SFX-Model`, `X-SFX-Seed`,
`X-SFX-Duration-S`, `X-SFX-Request-Id`.

`GET /healthz` returns 200 when ready, 503 while loading or after a load error.
Set `SFX_API_TOKEN` to require `X-SFX-Token` on generation requests.

## Docker

```bash
DOCKER_BUILDKIT=1 docker build \
  --secret id=hf_token,src=.hf_token \
  -f services/sfx/Dockerfile -t lullaroo-sfx .
docker run --rm -p 8765:8765 -v lullaroo-sfx-models:/models lullaroo-sfx
```

The build needs an `HF_TOKEN` secret; the runtime image is offline and non-root.
