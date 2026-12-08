"""SFX sidecar contract with the fake backend."""

from __future__ import annotations

import io
import wave

from fastapi.testclient import TestClient

from services.sfx.app import create_app
from services.sfx.config import SFXServiceSettings


def make_client(**overrides) -> TestClient:
    values = {"sa3_backend": "fake", "sa3_max_duration_s": 10.0}
    values.update(overrides)
    return TestClient(create_app(SFXServiceSettings(**values)))


def test_health_reports_ready() -> None:
    with make_client() as client:
        response = client.get("/healthz")
        assert response.status_code == 200
        payload = response.json()
        assert payload["status"] == "ready"
        assert payload["backend"] == "fake"


def test_generate_returns_stereo_wav() -> None:
    with make_client() as client:
        response = client.post(
            "/v1/sfx",
            json={"prompt": "rain on a tin roof", "duration_s": 1.0, "seed": 3},
        )
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("audio/wav")
        with wave.open(io.BytesIO(response.content), "rb") as handle:
            assert handle.getframerate() == 44_100
            assert handle.getnchannels() == 2
            assert 0.9 <= handle.getnframes() / 44_100 <= 1.1
        assert response.headers["X-SFX-Seed"] == "3"


def test_duration_is_clamped() -> None:
    with make_client(sa3_max_duration_s=2.0) as client:
        response = client.post(
            "/v1/sfx",
            json={"prompt": "a long storm", "duration_s": 100.0},
        )
        assert response.status_code == 200
        with wave.open(io.BytesIO(response.content), "rb") as handle:
            assert handle.getnframes() / 44_100 <= 2.1


def test_optional_token() -> None:
    with make_client(sfx_api_token="secret") as client:
        payload = {"prompt": "a bell", "duration_s": 1.0}
        assert client.post("/v1/sfx", json=payload).status_code == 401
        assert (
            client.post(
                "/v1/sfx", json=payload, headers={"X-SFX-Token": "secret"}
            ).status_code
            == 200
        )


def test_prompt_validation() -> None:
    with make_client() as client:
        assert client.post("/v1/sfx", json={"prompt": "x"}).status_code == 422
