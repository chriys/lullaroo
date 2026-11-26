"""End-to-end API probe against the demo pipeline (temporary, not shipped)."""

from __future__ import annotations

import os
import tempfile
import time

DATA_DIR = tempfile.mkdtemp(prefix="lullaroo-api-")
os.environ["DATA_DIR"] = DATA_DIR
os.environ["DEMO_MODE"] = "on"

from fastapi.testclient import TestClient  # noqa: E402

from api.main import app  # noqa: E402


def wait_for(client: TestClient, episode_id: str, wanted: set[str], timeout: float) -> dict:
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        response = client.get(f"/api/episodes/{episode_id}")
        if response.status_code != 200:
            raise SystemExit(f"summary failed: {response.status_code} {response.text}")
        last = response.json()
        if last["status"] in wanted:
            return last
        if last["status"] in {"failed", "cancelled", "rejected"}:
            raise SystemExit(f"episode ended as {last['status']}: {last.get('error')}")
        time.sleep(0.5)
    raise SystemExit(f"timed out waiting for {wanted}; last={last['status']}/{last['stage']}")


def main() -> None:
    print("data dir:", DATA_DIR)
    with TestClient(app) as client:
        health = client.get("/api/health").json()
        print("health:", health["status"], health["features"])
        config = client.get("/api/config").json()
        print("config formulas:", len(config["formulas"]), "voices:", config["voices"])

        created = client.post(
            "/api/episodes",
            json={
                "formula": "Enemies to Lovers",
                "goal": "Test the full production line end to end.",
                "target_length_minutes": 5,
                "tone": "Dark romantic suspense",
                "open_threads": ["Who was on the causeway?"],
            },
        )
        print("create:", created.status_code, created.text[:300])
        created.raise_for_status()
        episode_id = created.json()["id"]

        outline = wait_for(client, episode_id, {"awaiting_review"}, 120)
        print(
            "gate1:",
            outline["gate"],
            "|",
            outline["review"]["headline"],
            "| title:",
            outline["title"],
            "| logs:",
            len(outline["logs"]),
        )
        response = client.post(
            f"/api/episodes/{episode_id}/resume", json={"action": "approve"}
        )
        print("approve outline:", response.status_code, response.text[:200])

        script = wait_for(client, episode_id, {"awaiting_review"}, 300)
        print(
            "gate2:",
            script["gate"],
            "| score:",
            script["score"],
            "| words:",
            script["word_count"],
            "| script chars:",
            len(script["script"]),
        )
        response = client.post(
            f"/api/episodes/{episode_id}/resume", json={"action": "approve"}
        )
        print("approve script:", response.status_code, response.text[:200])

        media = wait_for(client, episode_id, {"awaiting_review"}, 300)
        print(
            "gate3:",
            media["gate"],
            "| audio:",
            media["audio_url"],
            "| video:",
            media["video_url"],
            "| cover:",
            media["cover_url"],
            "| images:",
            len(media["images"]),
            "| notes:",
            media["media_notes"],
        )
        response = client.post(
            f"/api/episodes/{episode_id}/resume", json={"action": "approve"}
        )
        print("approve media:", response.status_code, response.text[:200])

        final = wait_for(client, episode_id, {"awaiting_review"}, 300)
        print("gate4:", final["gate"], "| package:", final["package"])
        response = client.post(
            f"/api/episodes/{episode_id}/resume", json={"action": "approve"}
        )
        print("approve final:", response.status_code, response.text[:200])

        done = wait_for(client, episode_id, {"completed"}, 120)
        print(
            "done:",
            done["status"],
            "| duration:",
            done["duration_seconds"],
            "| usage:",
            done["usage"],
        )

        for key in ("audio", "video", "package", "script", "outline"):
            response = client.get(f"/api/episodes/{episode_id}/artifacts/{key}")
            print(
                "artifact",
                key,
                response.status_code,
                response.headers.get("content-type"),
                len(response.content),
            )
        cover = client.get(done["cover_url"])
        print("cover:", cover.status_code, cover.headers.get("content-type"), len(cover.content))

        series = client.get("/api/bibles/series").json()
        print("ledger:", len(series["continuity_ledger"]), series["continuity_ledger"][-1][:80])
        listing = client.get("/api/episodes").json()
        print("library:", listing["count"], listing["episodes"][0]["title"])


if __name__ == "__main__":
    main()
