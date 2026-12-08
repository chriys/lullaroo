"""Mix SFX and ambience under the narration with ffmpeg.

The narration is the timeline master: one-shots are delayed to their cue time,
ambience beds are looped and side-chain ducked under speech, and the finished
bus is loudness-normalised once before encoding the final MP3.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from core.logging import get_logger
from memory.models import SFXAsset, SFXCue
from tools.ffmpeg import probe_duration, run_ffmpeg

logger = get_logger("lullaroo.mixer")

SAMPLE_RATE = 44_100


@dataclass
class MixResult:
    path: Path
    duration: float
    cue_count: int = 0
    filter_graph: str = ""


def _db(value: float) -> str:
    return f"{value:g}dB"


def _placement_seconds(cue: SFXCue) -> float:
    if cue.loop and cue.end_s is not None:
        return max(0.1, float(cue.end_s) - float(cue.start_s))
    return max(0.1, float(cue.duration_s))


def _cue_filter(index: int, cue: SFXCue) -> str:
    placement = _placement_seconds(cue)
    fade_in = max(0.0, float(cue.fade_in_s))
    fade_out = max(0.0, float(cue.fade_out_s))
    fade_out = min(fade_out, max(0.0, placement - 0.05))
    delay_ms = max(0, int(round(float(cue.start_s) * 1000)))
    parts = [
        f"[{index}:a]aresample={SAMPLE_RATE}",
        "aformat=sample_fmts=fltp:channel_layouts=stereo",
        f"atrim=0:{placement:.3f}",
        "asetpts=PTS-STARTPTS",
        f"volume={_db(float(cue.gain_db))}",
    ]
    if fade_in > 0:
        parts.append(f"afade=t=in:st=0:d={fade_in:.3f}")
    if fade_out > 0:
        parts.append(
            f"afade=t=out:st={max(0.0, placement - fade_out):.3f}:d={fade_out:.3f}"
        )
    if delay_ms > 0:
        parts.append(f"adelay={delay_ms}:all=1")
    return ",".join(parts)


def build_filter_graph(
    *,
    cue_assets: list[tuple[SFXCue, SFXAsset]],
    loudness_lufs: float = -16.0,
    true_peak_db: float = -1.5,
) -> str:
    if not cue_assets:
        return ""

    beds: list[tuple[SFXCue, SFXAsset]] = [
        (cue, asset) for cue, asset in cue_assets if cue.kind == "ambience"
    ]

    filters: list[str] = []
    narration_chain = (
        f"[0:a]aresample={SAMPLE_RATE},"
        "aformat=sample_fmts=fltp:channel_layouts=stereo"
    )
    if beds:
        filters.append(f"{narration_chain},asplit=2[narr][key]")
    else:
        filters.append(f"{narration_chain}[narr]")

    bed_labels: list[str] = []
    shot_labels: list[str] = []
    for offset, (cue, _asset) in enumerate(cue_assets, start=1):
        label = f"sfx{offset}"
        filters.append(_cue_filter(offset, cue) + f"[{label}]")
        if cue.kind == "ambience":
            bed_labels.append(f"[{label}]")
        else:
            shot_labels.append(f"[{label}]")

    ducked: str | None = None
    if bed_labels:
        if len(bed_labels) == 1:
            filters.append(f"{bed_labels[0]}anull[bedbus]")
        else:
            filters.append(
                "".join(bed_labels)
                + f"amix=inputs={len(bed_labels)}:normalize=0:duration=longest[bedbus]"
            )
        filters.append(
            "[bedbus][key]sidechaincompress="
            "threshold=0.03:ratio=6:attack=20:release=400[ducked]"
        )
        ducked = "[ducked]"

    final_inputs = ["[narr]"]
    if ducked:
        final_inputs.append(ducked)
    final_inputs.extend(shot_labels)
    if len(final_inputs) > 1:
        filters.append(
            "".join(final_inputs)
            + f"amix=inputs={len(final_inputs)}:normalize=0:duration=first:"
            "dropout_transition=0,"
            f"loudnorm=I={loudness_lufs:g}:TP={true_peak_db:g}:LRA=11,"
            "alimiter=limit=0.95[out]"
        )
    else:
        filters.append("[narr]anull[out]")
    return ";".join(filters)


async def mix_episode(
    *,
    narration_path: Path,
    cues: list[SFXCue],
    assets: list[SFXAsset],
    out_path: Path,
    episode_dir: Path,
    loudness_lufs: float = -16.0,
    true_peak_db: float = -1.5,
    bitrate: str = "192k",
    timeout: float = 900.0,
) -> MixResult:
    """Mix ready cues into ``out_path``.  Falls back to copying narration."""
    duration = await probe_duration(narration_path)
    by_id = {asset.cue_id: asset for asset in assets}
    pairs: list[tuple[SFXCue, SFXAsset]] = []
    for cue in cues:
        asset = by_id.get(cue.id)
        if asset is None:
            continue
        if cue.start_s >= duration:
            continue
        path = (episode_dir / asset.path).resolve()
        if not path.is_file():
            logger.warning("missing SFX asset for %s: %s", cue.id, path)
            continue
        pairs.append((cue, asset))

    if not pairs:
        if out_path.resolve() != narration_path.resolve():
            out_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(narration_path, out_path)
        return MixResult(path=out_path, duration=duration, cue_count=0)

    graph = build_filter_graph(
        cue_assets=pairs,
        loudness_lufs=loudness_lufs,
        true_peak_db=true_peak_db,
    )

    args: list[str] = ["-i", str(narration_path)]
    for cue, asset in pairs:
        if cue.loop:
            args.extend(["-stream_loop", "-1"])
        args.extend(["-i", str((episode_dir / asset.path).resolve())])
    args.extend(
        [
            "-filter_complex",
            graph,
            "-map",
            "[out]",
            "-c:a",
            "libmp3lame",
            "-b:a",
            bitrate,
            "-ar",
            str(SAMPLE_RATE),
            "-ac",
            "2",
            "-t",
            f"{duration:.3f}",
            str(out_path),
        ]
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    await run_ffmpeg(args, timeout=timeout)
    mixed_duration = await probe_duration(out_path)
    logger.info(
        "mixed %d cue(s) into %s (%.1fs -> %.1fs)",
        len(pairs),
        out_path.name,
        duration,
        mixed_duration,
    )
    return MixResult(
        path=out_path,
        duration=mixed_duration,
        cue_count=len(pairs),
        filter_graph=graph,
    )
