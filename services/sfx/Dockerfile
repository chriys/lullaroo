# syntax=docker/dockerfile:1.7
#
# Build from the repository root:
#   DOCKER_BUILDKIT=1 docker build \
#     --secret id=hf_token,src=.hf_token \
#     -f services/sfx/Dockerfile -t lullaroo-sfx .
#
# The build prefetches the gated Stable Audio 3 weights into /models so the
# runtime container can start with HF_HUB_OFFLINE=1.
FROM python:3.11-slim

ARG SA3_REPO=stabilityai/stable-audio-3-small-sfx
ARG STABLE_AUDIO_3_SHA=4007b6f2987bcb760626c2b4ae3e3541753984e9
ARG PREFETCH_WEIGHTS=1

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/models \
    PYTHONPATH=/app

RUN apt-get update \
    && apt-get install -y --no-install-recommends libsndfile1 ca-certificates git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY services/sfx/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir \
        torch==2.7.1 torchaudio==2.7.1 \
        --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir -r requirements.txt \
    && pip install --no-cache-dir --no-deps \
        "stable-audio-3 @ git+https://github.com/Stability-AI/stable-audio-3@${STABLE_AUDIO_3_SHA}"

COPY services ./services
COPY NOTICE LICENSES ./

RUN --mount=type=secret,id=hf_token,required=false \
    if [ "${PREFETCH_WEIGHTS}" = "1" ]; then \
        test -s /run/secrets/hf_token || (echo "hf_token secret is required to prefetch gated weights" >&2; exit 1); \
        HF_TOKEN="$(cat /run/secrets/hf_token)" SA3_REPO="${SA3_REPO}" \
        python -c "import os; from huggingface_hub import snapshot_download; print(snapshot_download(repo_id=os.environ['SA3_REPO'], token=os.environ['HF_TOKEN']))"; \
    fi

RUN useradd --uid 10001 --create-home --shell /usr/sbin/nologin app \
    && mkdir -p /models \
    && chown -R app:app /app /models
USER app

EXPOSE 8765
HEALTHCHECK --interval=30s --timeout=10s --start-period=600s --retries=20 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/healthz', timeout=5)" || exit 1

CMD ["uvicorn", "services.sfx.app:app", "--host", "0.0.0.0", "--port", "8765", "--workers", "1"]
