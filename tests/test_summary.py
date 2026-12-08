"""The episode card shape is the frontend's list contract."""

from __future__ import annotations

from api.summary import _sfx_summary, artifact_url, episode_card, image_url


def test_episode_card_derives_urls() -> None:
    row = {
        "id": "ep-1234abcd",
        "title": "Fallback title",
        "outline_title": "The Salt House",
        "status": "completed",
        "stage": "complete",
        "gate": None,
        "logline": "A diver returns.",
        "genre": "Gothic",
        "tone": "Salt-bitten",
        "score": 8.7,
        "duration_seconds": 900.0,
        "word_count": 2250,
        "created_at": "2026-01-01T00:00:00+00:00",
        "updated_at": "2026-01-02T00:00:00+00:00",
        "cover_url": None,
        "audio_path": "audio/episode.mp3",
        "video_path": "video/episode.mp4",
        "thumbnail_path": "images/title-card.jpg",
        "brief": {"formula": "Gothic", "tone": "Salt-bitten"},
    }
    card = episode_card(row)
    assert card["title"] == "The Salt House"
    assert card["cover_url"] == image_url("ep-1234abcd", "images/title-card.jpg")
    assert card["audio_url"] == artifact_url("ep-1234abcd", "audio")
    assert card["video_url"] == artifact_url("ep-1234abcd", "video")
    assert card["brief"]["formula"] == "Gothic"


def test_episode_card_tolerates_missing_fields() -> None:
    card = episode_card({"id": "ep-1234abcd"})
    assert card["title"] == "Untitled episode"
    assert card["cover_url"] is None
    assert card["audio_url"] is None


def test_sfx_summary_exposes_ready_cues_and_take() -> None:
    values = {
        "sfx_take": 2,
        "narration_path": "audio/narration.mp3",
        "sfx_manifest": {
            "available": True,
            "model": "small-sfx",
            "notes": ["ambience capped"],
            "attribution": "Powered by Stability AI",
            "license": "Stability AI Community License",
        },
        "sfx_plan": {
            "cues": [
                {
                    "id": "one-01",
                    "kind": "one_shot",
                    "prompt": "door slams",
                    "start_s": 3.5,
                    "duration_s": 2.0,
                },
                {
                    "id": "one-02",
                    "kind": "one_shot",
                    "prompt": "skipped",
                    "start_s": 8.0,
                },
            ]
        },
        "sfx_assets": [
            {
                "cue_id": "one-01",
                "kind": "one_shot",
                "prompt": "door slams",
                "duration_s": 2.0,
            }
        ],
    }
    sfx, narration = _sfx_summary(values, "ep-1234abcd")
    assert narration == artifact_url("ep-1234abcd", "narration")
    assert sfx is not None
    assert sfx["available"] is True
    assert sfx["count"] == 1
    assert sfx["take"] == 2
    assert sfx["cues"][0]["url"].endswith("/sfx/one-01.wav?v=2")
    assert sfx["notes"] == ["ambience capped"]


def test_sfx_summary_is_none_without_a_plan() -> None:
    sfx, narration = _sfx_summary({}, "ep-1234abcd")
    assert sfx is None
    assert narration is None


def test_sfx_summary_hides_the_panel_when_disabled() -> None:
    sfx, _ = _sfx_summary(
        {
            "sfx_manifest": {
                "available": False,
                "notes": ["SFX sidecar is disabled; the narration master was kept."],
            }
        },
        "ep-1234abcd",
    )
    assert sfx is None
