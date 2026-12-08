"""Mixer filter graph and ffmpeg invocation."""

from __future__ import annotations

from memory.models import SFXAsset, SFXCue
from tools import mixer


def shot() -> SFXCue:
    return SFXCue(
        id="one-01",
        kind="one_shot",
        prompt="door slams",
        start_s=2.0,
        end_s=5.0,
        duration_s=3.0,
        gain_db=-7.0,
        fade_out_s=0.3,
        seed=1,
    )


def bed() -> SFXCue:
    return SFXCue(
        id="amb-01",
        kind="ambience",
        prompt="rain",
        start_s=0.0,
        end_s=8.0,
        duration_s=24.0,
        gain_db=-26.0,
        fade_in_s=2.0,
        fade_out_s=3.0,
        loop=True,
        duck=True,
        seed=2,
    )


def asset(cue: SFXCue) -> SFXAsset:
    return SFXAsset(
        cue_id=cue.id,
        kind=cue.kind,
        path=f"audio/sfx/{cue.id}.wav",
        prompt=cue.prompt,
        duration_s=24.0 if cue.kind == "ambience" else cue.duration_s,
        seed=cue.seed,
        model="small-sfx",
    )


def test_filter_graph_ducks_beds_and_mixes_shots() -> None:
    graph = mixer.build_filter_graph(
        cue_assets=[(bed(), asset(bed())), (shot(), asset(shot()))],
        loudness_lufs=-16.0,
        true_peak_db=-1.5,
    )
    assert "sidechaincompress" in graph
    assert "amix=inputs=3" in graph
    assert "duration=first" in graph
    assert "loudnorm=I=-16:TP=-1.5" in graph
    assert "adelay=2000:all=1" in graph
    assert "atrim=0:8.000" in graph
    assert "atrim=0:3.000" in graph
    assert "[[1:a]" not in graph
    assert "[out]" in graph


def test_filter_graph_without_cues_is_empty() -> None:
    assert mixer.build_filter_graph(cue_assets=[]) == ""


async def test_mix_without_cues_copies_narration(tmp_path, monkeypatch) -> None:
    narration = tmp_path / "narration.mp3"
    narration.write_bytes(b"fake")
    out = tmp_path / "episode.mp3"
    episode_dir = tmp_path
    episode_dir.mkdir(exist_ok=True)

    async def fake_probe(path):
        return 12.5

    monkeypatch.setattr(mixer, "probe_duration", fake_probe)
    result = await mixer.mix_episode(
        narration_path=narration,
        cues=[],
        assets=[],
        out_path=out,
        episode_dir=episode_dir,
    )
    assert result.cue_count == 0
    assert result.duration == 12.5
    assert out.read_bytes() == b"fake"


async def test_mix_builds_ffmpeg_args(tmp_path, monkeypatch) -> None:
    episode_dir = tmp_path
    (episode_dir / "audio" / "sfx").mkdir(parents=True)
    narration = episode_dir / "audio" / "narration.mp3"
    narration.write_bytes(b"fake")
    for cue in (bed(), shot()):
        (episode_dir / "audio" / "sfx" / f"{cue.id}.wav").write_bytes(b"wav")
    out = episode_dir / "audio" / "episode.mp3"

    captured: list[list[str]] = []

    async def fake_probe(path):
        return 8.0

    async def fake_run(args, *, timeout=600.0):
        captured.append(args)

    monkeypatch.setattr(mixer, "probe_duration", fake_probe)
    monkeypatch.setattr(mixer, "run_ffmpeg", fake_run)
    result = await mixer.mix_episode(
        narration_path=narration,
        cues=[bed(), shot()],
        assets=[asset(bed()), asset(shot())],
        out_path=out,
        episode_dir=episode_dir,
        loudness_lufs=-16.0,
        bitrate="192k",
    )
    assert result.cue_count == 2
    assert captured
    args = captured[0]
    assert "-stream_loop" in args
    assert "-filter_complex" in args
    assert "192k" in args
    assert "-t" in args
    assert "8.000" in args
    assert str(out) in args
