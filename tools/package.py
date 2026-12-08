"""Build the downloadable episode package."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

from core.logging import get_logger
from memory.models import EpisodeManifest

logger = get_logger("lullaroo.package")

INCLUDE = [
    "script.md",
    "polished_script.md",
    "outline.md",
    "outline_candidates.json",
    "tts_script.json",
    "critic.json",
    "continuity.json",
    "audio/episode.mp3",
    "audio/narration.mp3",
    "audio/timings.json",
    "audio/sfx/plan.json",
    "audio/sfx/manifest.json",
    "NOTICE.txt",
    "video/episode.mp4",
]

COMPRESSED_EXTENSIONS = {".mp3", ".mp4", ".jpg", ".jpeg", ".png", ".zip"}


def build_package(
    *,
    episode_dir: Path,
    manifest: EpisodeManifest,
    include_sfx_assets: bool = False,
) -> dict:
    package_dir = episode_dir / "package"
    bibles_dir = package_dir / "bibles"
    package_dir.mkdir(parents=True, exist_ok=True)

    files: list[Path] = []
    for relative in INCLUDE:
        path = episode_dir / relative
        if path.is_file():
            files.append(path)
    if include_sfx_assets:
        for wav in sorted((episode_dir / "audio" / "sfx").glob("*.wav")):
            files.append(wav)
    for image in sorted((episode_dir / "images").glob("*.jpg")):
        files.append(image)
    for bible in sorted(bibles_dir.glob("*.json")):
        files.append(bible)

    manifest_files = [
        {"name": str(path.relative_to(episode_dir)), "bytes": path.stat().st_size}
        for path in files
        if not str(path.relative_to(episode_dir)).startswith("package/")
    ]
    manifest.files = manifest_files
    manifest_path = package_dir / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest.model_dump(), ensure_ascii=False, indent=2), encoding="utf-8"
    )

    zip_path = package_dir / "episode.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        for path in files + [manifest_path]:
            arcname = str(path.relative_to(episode_dir))
            compression = (
                zipfile.ZIP_STORED
                if path.suffix.lower() in COMPRESSED_EXTENSIONS
                else zipfile.ZIP_DEFLATED
            )
            archive.write(path, arcname=arcname, compress_type=compression)

    size = zip_path.stat().st_size
    logger.info("package ready: %s (%.1f MB, %d files)", zip_path.name, size / 1e6, len(files) + 1)
    return {
        "zip": str(zip_path.relative_to(episode_dir)),
        "manifest": str(manifest_path.relative_to(episode_dir)),
        "size_bytes": size,
        "files": [{"name": item["name"], "bytes": item["bytes"]} for item in manifest_files],
    }
