"""Step 5: VIDEO — assemble images, voices, subtitles and background music.

Produces a vertical 1080x1920 MP4 using moviepy + ffmpeg.
Output: output/<topic>_<date>.mp4
"""

from __future__ import annotations

import logging
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Iterable

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from moviepy.editor import (
    AudioFileClip,
    CompositeAudioClip,
    CompositeVideoClip,
    ImageClip,
    VideoClip,
    concatenate_videoclips,
)

from .config import Settings

# Pillow >= 9.1 removed Image.ANTIALIAS; moviepy 1.0.3 still references it.
try:
    from PIL import Image as _PILImage
    if not hasattr(_PILImage, "ANTIALIAS"):
        _PILImage.ANTIALIAS = _PILImage.LANCZOS
except Exception:  # pragma: no cover - Pillow not installed
    pass

logger = logging.getLogger(__name__)


def _seconds_from_mp3(path: Path) -> float:
    """Return duration (seconds) of an audio file using ffprobe."""
    result = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries",
            "format=duration", "-of", "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(result.stdout.strip())


def _load_font(font_size: int) -> ImageFont.FreeTypeFont:
    """Load a TTF font with common Windows/Linux fallbacks."""
    for path in (
        "arial.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/Arial.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/calibri.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        try:
            return ImageFont.truetype(path, font_size)
        except OSError:
            continue
    return ImageFont.load_default()


def _render_subtitle_image(
    text: str,
    width: int,
    height: int,
    font_size: int,
) -> Image.Image:
    """Render white subtitle text with a black outline onto a transparent RGBA image."""
    font = _load_font(font_size)
    # Measure text width via a temporary draw context.
    tmp = Image.new("RGBA", (1, 1))
    tmp_draw = ImageDraw.Draw(tmp)
    bbox = tmp_draw.textbbox((0, 0), text, font=font, stroke_width=2)
    text_w = bbox[2] - bbox[0]
    text_h = bbox[3] - bbox[1]

    # Pad so the text fits within 90% of the frame width; wrap if too wide.
    max_w = int(width * 0.9)
    lines = [text]
    if text_w > max_w:
        words = text.split()
        lines = []
        cur = ""
        for word in words:
            trial = (cur + " " + word).strip()
            if tmp_draw.textbbox((0, 0), trial, font=font, stroke_width=2)[2] <= max_w:
                cur = trial
            else:
                if cur:
                    lines.append(cur)
                cur = word
        if cur:
            lines.append(cur)

    line_h = font_size + 8
    total_h = line_h * len(lines)
    img = Image.new("RGBA", (max_w, total_h + 20), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    y = 10
    for ln in lines:
        draw.text(
            (max_w / 2, y),
            ln,
            font=font,
            fill=(255, 255, 255, 255),
            stroke_width=2,
            stroke_fill=(0, 0, 0, 255),
            anchor="ma",
        )
        y += line_h
    return img


def _build_subtitle_clips(
    script_lines: Iterable[dict],
    durations: list[float],
    width: int,
    height: int,
) -> list:
    """Build PIL-rendered subtitle ImageClips timed to each line's audio duration."""
    clips = []
    start_time = 0.0
    font_size = max(24, int(width / 24))  # readable on vertical video

    for line, duration in zip(script_lines, durations):
        speaker = line.get("speaker", "")
        text = line.get("text", "")
        subtitle_text = f"{speaker}: {text}" if speaker else text

        subtitle_img = _render_subtitle_image(subtitle_text, width, height, font_size)
        tmp_path = Path("temp") / f"subtitle_{start_time:.3f}.png"
        tmp_path.parent.mkdir(parents=True, exist_ok=True)
        subtitle_img.save(tmp_path)

        txt = ImageClip(str(tmp_path)).set_duration(duration)
        txt = txt.set_start(start_time).set_duration(duration)
        txt = txt.set_position(("center", height * 0.85))
        clips.append(txt)
        start_time += duration

    return clips


def assemble_video(
    script_lines: Iterable[dict],
    voice_lines: Iterable,
    image_paths: Iterable[Path],
    output_path: Path,
    settings: Settings,
) -> Path:
    """Assemble the final vertical cartoon video.

    Args:
        script_lines: List of dicts with speaker/text/scene_description.
        voice_lines: Iterable of :class:`VoiceLine` (from voice step).
        image_paths: List of generated image :class:`Path` (from image step).
        output_path: Final MP4 path.
        settings: Pipeline settings (video dims, fps, bgm).

    Returns:
        The :class:`Path` of the generated MP4.

    Raises:
        RuntimeError: If assembly fails.
    """
    script_lines = list(script_lines)
    voice_lines = list(voice_lines)
    image_paths = list(image_paths)

    if not voice_lines or not image_paths:
        raise RuntimeError("Cannot assemble video: missing voices or images.")

    output_path.parent.mkdir(parents=True, exist_ok=True)

    width = settings.video_width
    height = settings.video_height
    fps = settings.video_fps

    # Pair each line with its audio duration and corresponding image.
    # Use the image index to match line N -> scene_N image (round-robin if more lines).
    clips = []
    start_time = 0.0

    # Build a lookup of audio duration per line index.
    audio_durations: dict[int, float] = {}
    for vl in voice_lines:
        try:
            audio_durations[vl.index] = _seconds_from_mp3(vl.audio_path)
        except Exception as exc:
            logger.warning("Could not read duration for %s: %s", vl.audio_path, exc)
            audio_durations[vl.index] = 5.0  # sensible fallback

    # Map voice audio path per line index so each segment gets its own MP3.
    audio_by_index: dict[int, Path] = {vl.index: vl.audio_path for vl in voice_lines}

    for idx, line in enumerate(script_lines, start=1):
        duration = audio_durations.get(idx, 5.0)
        if duration <= 0:
            duration = 5.0

        # Match image: line 1 -> scene_001, line 2 -> scene_002, etc. (round-robin).
        img_idx = (idx - 1) % len(image_paths)
        img_path = image_paths[img_idx]

        try:
            img_clip = ImageClip(str(img_path)).set_duration(duration)
            img_clip = img_clip.resize(newsize=(width, height))
        except Exception as exc:
            raise RuntimeError(f"Failed to load image {img_path}: {exc}") from exc

        # Subtitle clip for this line (PIL-rendered, no ImageMagick needed).
        speaker = line.get("speaker", "")
        text = line.get("text", "")
        subtitle_text = f"{speaker}: {text}" if speaker else text

        subtitle_img = _render_subtitle_image(subtitle_text, width, height, max(24, int(width / 24)))
        tmp_path = Path("temp") / f"subtitle_{start_time:.3f}.png"
        tmp_path.parent.mkdir(parents=True, exist_ok=True)
        subtitle_img.save(tmp_path)
        txt = ImageClip(str(tmp_path)).set_duration(duration)
        txt = txt.set_start(start_time).set_duration(duration)
        txt = txt.set_position(("center", height * 0.86))

        # Attach the corresponding voice MP3 as this segment's audio.
        audio_clip = AudioFileClip(str(audio_by_index[idx]))
        segment = CompositeVideoClip([img_clip, txt], size=(width, height))
        segment = segment.set_audio(audio_clip)
        segment = segment.set_start(start_time).set_duration(duration)
        clips.append(segment)

        start_time += duration

    total_duration = start_time
    logger.info("Assembling %d segments, total duration %.2fs", len(clips), total_duration)

    final_video = concatenate_videoclips(clips, method="compose")
    final_video = final_video.set_duration(total_duration)

    # --- Background music (halkee awaaz) ---
    bgm_path = Path(settings.background_music) if settings.background_music else None
    if bgm_path and bgm_path.exists():
        try:
            bgm = AudioFileClip(str(bgm_path)).volumex(settings.bgm_volume)
            # Loop bgm if shorter than video.
            if bgm.duration < total_duration:
                n_loops = int(total_duration / bgm.duration) + 1
                bgm = concatenate_videoclips([bgm] * n_loops) if hasattr(bgm, "duration") else bgm
            # Trim bgm to video duration.
            bgm = bgm.subclip(0, total_duration)
            final_audio = CompositeAudioClip([final_video.audio, bgm])
            final_video = final_video.set_audio(final_audio)
            logger.info("Added background music at volume %.2f", settings.bgm_volume)
        except Exception as exc:
            logger.warning("Could not add background music: %s", exc)
    else:
        logger.info("No background music file found at %s; proceeding without BGM", bgm_path)

    # Write output MP4.
    temp_audio_path = output_path.with_suffix(".tmp.aac")
    try:
        final_video.write_videofile(
            str(output_path),
            fps=fps,
            codec="libx264",
            audio_codec="aac",
            temp_audiofile=str(temp_audio_path),
            remove_temp=True,
            verbose=False,
            logger=None,
        )
    except Exception as exc:
        raise RuntimeError(f"Failed to write video file: {exc}") from exc

    # Verify output exists.
    if not output_path.exists() or output_path.stat().st_size == 0:
        raise RuntimeError(f"Video output was not written: {output_path}")

    logger.info("Video written: %s (%.2fs)", output_path, total_duration)
    return output_path
