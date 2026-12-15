"""Scene stills: Flux.1 Schnell through fal.ai, with procedural art fallback.

The fallback is not a placeholder grey box — it composes a deterministic,
film-grain gradient from a mood palette so the pipeline (and the UI) still feels
intentional when no image key is configured.
"""

from __future__ import annotations

import asyncio
import hashlib
import random
from dataclasses import dataclass, field
from pathlib import Path

import httpx
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from core.config import Settings
from core.logging import get_logger
from core.provider_errors import ProviderError, explain, status_of
from memory.models import SceneVisual
from tools.ffmpeg import find_title_font

logger = get_logger("lullaroo.images")

STYLE_SUFFIX = (
    " Cinematic production still for a premium audio drama, 35mm film, dramatic "
    "chiaroscuro lighting, atmospheric haze, shallow depth of field, rich color grade, "
    "high detail, no text, no watermark, no lettering, no logos."
)

PALETTES: dict[str, list[tuple[int, int, int]]] = {
    "romance": [(10, 8, 14), (52, 26, 40), (138, 66, 58), (222, 158, 92), (244, 222, 189)],
    "mystery": [(6, 11, 15), (16, 40, 48), (44, 88, 96), (126, 166, 160), (222, 232, 224)],
    "horror": [(5, 5, 7), (28, 20, 24), (66, 40, 40), (128, 68, 60), (190, 160, 140)],
    "thriller": [(7, 9, 12), (20, 30, 42), (44, 70, 92), (110, 140, 158), (210, 220, 226)],
    "fantasy": [(9, 8, 18), (40, 30, 70), (88, 64, 122), (168, 128, 92), (240, 216, 168)],
    "scifi": [(4, 9, 13), (12, 36, 44), (28, 84, 96), (72, 168, 168), (196, 240, 236)],
    "default": [(8, 8, 11), (30, 26, 34), (76, 62, 62), (146, 116, 86), (232, 214, 188)],
}


@dataclass
class SceneImage:
    id: int
    title: str
    prompt: str
    motion: str
    path: Path
    weight: float = 1.0


@dataclass
class ImageResult:
    images: list[SceneImage] = field(default_factory=list)
    generated: bool = False
    note: str = ""


def select_palette(mood: str) -> list[tuple[int, int, int]]:
    text = (mood or "").lower()
    for key in ("romance", "horror", "thriller", "fantasy", "scifi", "mystery"):
        if key in text:
            return PALETTES[key]
    if any(word in text for word in ("love", "desire", "heat", "lovers")):
        return PALETTES["romance"]
    if any(word in text for word in ("gothic", "haunt", "ghost", "dark")):
        return PALETTES["horror"]
    if any(word in text for word in ("space", "future", "cyber", "tech")):
        return PALETTES["scifi"]
    if any(word in text for word in ("magic", "myth", "kingdom")):
        return PALETTES["fantasy"]
    return PALETTES["default"]


def _seed_for(text: str) -> int:
    return int(hashlib.sha1(text.encode("utf-8")).hexdigest()[:8], 16)


def _procedural_still(
    *, index: int, title: str, palette: list[tuple[int, int, int]], width: int, height: int
) -> Image.Image:
    rng = random.Random(_seed_for(f"{index}-{title}"))
    small_w, small_h = max(160, width // 8), max(90, height // 8)
    base = Image.new("RGB", (small_w, small_h), palette[0])
    overlay = Image.new("RGBA", (small_w, small_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Wide atmospheric colour fields.
    for _ in range(6):
        cx = rng.uniform(0, small_w)
        cy = rng.uniform(0, small_h)
        rx = rng.uniform(small_w * 0.2, small_w * 0.75)
        ry = rng.uniform(small_h * 0.2, small_h * 0.8)
        color = rng.choice(palette[1:])
        alpha = rng.randint(70, 160)
        draw.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=(*color, alpha))

    # A single implied light source.
    light_x = rng.uniform(0.2, 0.8) * small_w
    light_y = rng.uniform(0.1, 0.45) * small_h
    radius = rng.uniform(small_w * 0.08, small_w * 0.2)
    draw.ellipse(
        [light_x - radius, light_y - radius, light_x + radius, light_y + radius],
        fill=(*palette[-1], rng.randint(140, 210)),
    )

    # Mist bands.
    for _ in range(3):
        y = rng.uniform(0, small_h)
        draw.rectangle(
            [0, y, small_w, y + rng.uniform(1, 3)],
            fill=(*palette[-1], rng.randint(15, 40)),
        )

    overlay = overlay.filter(ImageFilter.GaussianBlur(radius=small_w // 12))
    base = Image.alpha_composite(base.convert("RGBA"), overlay).convert("RGB")
    base = base.resize((width, height), Image.Resampling.BICUBIC)

    # Film grain.
    noise = Image.effect_noise((width, height), 13).convert("RGB")
    base = Image.blend(base, noise, 0.055)

    # Vignette.
    mask = Image.new("L", (width, height), 0)
    mask_draw = ImageDraw.Draw(mask)
    mask_draw.ellipse(
        [-width * 0.12, -height * 0.18, width * 1.12, height * 1.18], fill=255
    )
    mask = ImageOps.invert(mask).filter(ImageFilter.GaussianBlur(width // 14))
    dark = Image.new("RGB", (width, height), (0, 0, 0))
    base = Image.composite(dark, base, mask.point(lambda value: int(value * 0.72)))
    return base


async def _fal_still(prompt: str, out_path: Path, settings: Settings) -> None:
    import fal_client

    client = fal_client.AsyncClient(key=settings.fal_key_resolved)
    result = await client.run(
        settings.image_model,
        arguments={
            "prompt": prompt + STYLE_SUFFIX,
            "image_size": settings.image_size,
            "num_inference_steps": settings.image_steps,
            "num_images": 1,
            "enable_safety_checker": False,
        },
    )
    url = result["images"][0]["url"]
    async with httpx.AsyncClient(timeout=120, follow_redirects=True) as client:
        response = await client.get(url)
        response.raise_for_status()
        out_path.write_bytes(response.content)


def _postprocess(path: Path, width: int, height: int) -> None:
    with Image.open(path) as image:
        image = image.convert("RGB")
        scale = max(width / image.width, height / image.height)
        resized = image.resize(
            (max(width, int(image.width * scale)), max(height, int(image.height * scale))),
            Image.Resampling.LANCZOS,
        )
        left = (resized.width - width) // 2
        top = (resized.height - height) // 2
        resized.crop((left, top, left + width, top + height)).save(path, quality=92)


def _load_font(size: int) -> ImageFont.FreeTypeFont | None:
    font_path = find_title_font(None)
    if not font_path:
        return None
    for index in (0, 1):
        try:
            return ImageFont.truetype(str(font_path), size, index=index)
        except OSError:
            continue
    try:
        return ImageFont.truetype(str(font_path), size)
    except OSError:
        return None


def _tracked_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont,
    *,
    center_x: float,
    y: float,
    fill: tuple[int, int, int, int],
    tracking: float,
) -> None:
    widths = [draw.textlength(char, font=font) for char in text]
    total = sum(widths) + tracking * max(0, len(text) - 1)
    x = center_x - total / 2
    for char, width in zip(text, widths, strict=False):
        draw.text((x, y), char, font=font, fill=fill)
        x += width + tracking


def _wrap_title(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont,
    max_width: float,
    max_lines: int = 3,
) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if draw.textlength(candidate, font=font) <= max_width or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines[:max_lines]


def create_title_card(
    *,
    series_title: str,
    episode_title: str,
    tone: str,
    mood: str,
    out_path: Path,
) -> Path | None:
    """Compose a cinematic serif title card — no ffmpeg text filter required."""
    title_font = _load_font(124)
    eyebrow_font = _load_font(22)
    subtitle_font = _load_font(21)
    small_font = _load_font(15)
    if not (title_font and eyebrow_font and subtitle_font and small_font):
        return None

    width, height = 1600, 900
    base = _procedural_still(
        index=97,
        title=episode_title or series_title,
        palette=select_palette(mood),
        width=width,
        height=height,
    )
    shade = Image.new("RGBA", (width, height), (4, 4, 7, 118))
    base = Image.alpha_composite(base.convert("RGBA"), shade)
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    cream = (246, 239, 227, 255)
    gold = (214, 176, 116, 220)
    muted = (200, 190, 175, 225)
    center = width / 2

    draw.rectangle([44, 44, width - 44, height - 44], outline=(214, 176, 116, 42), width=1)

    eyebrow = (series_title or "LULLAROO").upper()[:52]
    _tracked_text(
        draw, eyebrow, eyebrow_font, center_x=center, y=height * 0.245, fill=gold, tracking=7
    )
    draw.line(
        [(center - 34, height * 0.318), (center + 34, height * 0.318)],
        fill=(214, 176, 116, 130),
        width=1,
    )

    lines = _wrap_title(draw, episode_title or series_title, title_font, width * 0.8)
    line_height = title_font.size * 1.06
    block_height = len(lines) * line_height
    start_y = height * 0.47 - block_height / 2
    for index, line in enumerate(lines):
        line_width = draw.textlength(line, font=title_font)
        x = center - line_width / 2
        y = start_y + index * line_height
        draw.text((x, y + 3), line, font=title_font, fill=(0, 0, 0, 130))
        draw.text((x, y), line, font=title_font, fill=cream)

    subtitle = (tone or "AN AUDIO DRAMA").upper()[:58]
    subtitle_y = start_y + block_height + 26
    _tracked_text(
        draw,
        subtitle,
        subtitle_font,
        center_x=center,
        y=subtitle_y,
        fill=muted,
        tracking=4,
    )

    _tracked_text(
        draw,
        "A  L U L L A R O O  A U D I O  D R A M A",
        small_font,
        center_x=center,
        y=height * 0.845,
        fill=(214, 176, 116, 165),
        tracking=2,
    )

    composed = Image.alpha_composite(base, canvas).convert("RGB")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    composed.save(out_path, quality=93)
    return out_path


class ImageTool:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    @property
    def available(self) -> bool:
        return self.settings.images_available

    async def generate(
        self,
        *,
        scenes: list[SceneVisual],
        mood: str,
        episode_dir: Path,
    ) -> ImageResult:
        image_dir = episode_dir / "images"
        image_dir.mkdir(parents=True, exist_ok=True)
        palette = select_palette(mood)
        width, height = 1600, 900
        images: list[SceneImage] = []
        failures = 0
        problem: ProviderError | None = None

        for index, scene in enumerate(scenes):
            path = image_dir / f"scene-{index + 1:02d}.jpg"
            generated = False
            if self.available and problem is None:
                try:
                    await _fal_still(scene.prompt, path, self.settings)
                    await asyncio.to_thread(_postprocess, path, width, height)
                    generated = True
                except Exception as exc:  # network, billing, safety, decode…
                    failures += 1
                    logger.warning("flux generation failed for scene %d: %s", index + 1, exc)
                    problem = explain(
                        status_of(exc),
                        str(exc),
                        provider="fal.ai",
                        role="pictures",
                        then="regenerate the visuals",
                    )
                    if problem is not None and problem.kind in {"limit", "busy"}:
                        problem = None  # transient: keep trying the next scenes
            if not generated:
                still = await asyncio.to_thread(
                    _procedural_still,
                    index=index,
                    title=scene.title,
                    palette=palette,
                    width=width,
                    height=height,
                )
                still.save(path, quality=92)
            images.append(
                SceneImage(
                    id=scene.id or index + 1,
                    title=scene.title,
                    prompt=scene.prompt,
                    motion=scene.motion,
                    path=path,
                )
            )
            logger.info("still %d/%d ready (%s)", index + 1, len(scenes), "flux" if generated else "procedural")

        note = ""
        if not self.available:
            note = (
                "No FAL_KEY set — built with procedural cinematic gradients. "
                "Add a fal.ai key and regenerate visuals for Flux.1 Schnell stills."
            )
        elif problem is not None:
            note = f"{problem} Procedural gradients were used this time."
        elif failures == len(scenes):
            note = "Flux generation failed for every scene; procedural gradients were used."
        elif failures:
            note = f"{failures} scene still(s) fell back to procedural art after Flux errors."

        return ImageResult(images=images, generated=self.available and failures == 0, note=note)
