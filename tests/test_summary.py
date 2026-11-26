"""The episode card shape is the frontend's list contract."""

from __future__ import annotations

from api.summary import artifact_url, episode_card, image_url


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
