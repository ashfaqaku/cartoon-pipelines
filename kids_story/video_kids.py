"""Kids Story Studio — video assembly module.

Builds final MP4s (16:9 and 9:16) from images + combined audio + subtitles.
Uses moviepy 1.0.3 for composition. No TTS, no image generation, no API calls.
"""

import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

# PIL ANTIALIAS shim for Pillow >= 9.1 compatibility with moviepy 1.0.3
if not hasattr(Image, "ANTIALIAS"):
    Image.ANTIALIAS = Image.LANCZOS

from moviepy.editor import (
    AudioFileClip,
    CompositeVideoClip,
    ImageClip,
    concatenate_videoclips,
)

# Timing constants (mirror config_kids.py for clarity)
VOICE_DELAY = 0.4
SCENE_TAIL = 0.7
CROSSFADE = 0.5

# Subtitle style
SUB_FONT_SIZE = 70
SUB_COLOR = "white"
SUB_STROKE_COLOR = "black"
SUB_STROKE_WIDTH = 3
SUB_BOTTOM_MARGIN_RATIO = 0.15  # 15% bottom margin for 9:16 Reels UI safety

# Title card
TITLE_CARD_DURATION = 2.0

ASPECT_MAP = {"16:9": (1920, 1080), "9:16": (1080, 1920)}


def get_duration(video_path):
    """Return media duration in seconds using ffprobe."""
    path = Path(video_path)
    if not path.exists():
        return 0.0
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(path),
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        return float(result.stdout.strip())
    except (subprocess.CalledProcessError, ValueError):
        return 0.0


def build_srt(plan, timings):
    """Build SRT content from plan.json captions + timing dict.

    One subtitle per scene, from voice_start to voice_end.
    Subscribe scene gets its own subtitle at the end.
    """
    scenes = plan.get("scenes", [])
    scene_timings = timings.get("scene_timings", [])
    subscribe_start = timings.get("subscribe_start", 0.0)
    total_duration = timings.get("total_duration", 0.0)

    entries = []
    index = 1

    for i, scene in enumerate(scenes):
        if i >= len(scene_timings):
            break
        t = scene_timings[i]
        caption = scene.get("caption", scene.get("caption_roman_urdu", f"Scene {t['scene']}"))
        start = _srt_timestamp(t["voice_start"])
        end = _srt_timestamp(t["voice_end"])
        entries.append(f"{index}\n{start} --> {end}\n{caption}\n")
        index += 1

    # Subscribe outro subtitle
    sub_end = _srt_timestamp(total_duration)
    sub_start = _srt_timestamp(subscribe_start)
    entries.append(
        f"{index}\n{sub_start} --> {sub_end}\nSubscribe karein! Agli kahani jald aa rahi hai\n"
    )

    return "\n".join(entries) + "\n"


def _srt_timestamp(seconds):
    """Format seconds as SRT timestamp HH:MM:SS,mmm."""
    total_ms = int(round(seconds * 1000))
    hours = total_ms // 3_600_000
    minutes = (total_ms % 3_600_000) // 60_000
    secs = (total_ms % 60_000) // 1000
    ms = total_ms % 1000
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def _center_crop_clip(image_clip, target_w, target_h):
    """Center-crop an ImageClip to target size without stretching."""
    iw, ih = image_clip.size
    target_ratio = target_w / target_h
    src_ratio = iw / ih

    if src_ratio > target_ratio:
        # Source is wider — crop sides
        new_w = int(ih * target_ratio)
        x = (iw - new_w) // 2
        cropped = image_clip.crop(x1=x, y1=0, x2=x + new_w, y2=ih)
    else:
        # Source is taller — crop top/bottom
        new_h = int(iw / target_ratio)
        y = (ih - new_h) // 2
        cropped = image_clip.crop(x1=0, y1=y, x2=iw, y2=y + new_h)

    return cropped.resize((target_w, target_h))


def _load_font():
    """Find a usable TrueType font file on Windows. Fall back to PIL default."""
    candidates = [
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/Arial.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/tahoma.ttf",
        "C:/Windows/Fonts/calibri.ttf",
    ]
    for c in candidates:
        if Path(c).exists():
            return c
    return None  # PIL default font


def _render_text_image(text, font_size, target_w, target_h, font_path=None):
    """Render text with black outline on transparent background using PIL.

    Returns a PIL Image (RGBA) sized to fit the text, centered.
    """
    if font_path:
        font = ImageFont.truetype(font_path, font_size)
    else:
        font = ImageFont.load_default()

    # Measure text
    dummy = Image.new("RGBA", (1, 1), (0, 0, 0, 0))
    draw = ImageDraw.Draw(dummy)
    bbox = draw.textbbox((0, 0), text, font=font, stroke_width=SUB_STROKE_WIDTH)
    text_w = bbox[2] - bbox[0]
    text_h = bbox[3] - bbox[1]

    # Add padding
    pad = 20
    img_w = text_w + pad * 2
    img_h = text_h + pad * 2

    img = Image.new("RGBA", (img_w, img_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Draw outline by drawing text multiple times with offset
    stroke = SUB_STROKE_WIDTH
    for dx in (-stroke, 0, stroke):
        for dy in (-stroke, 0, stroke):
            if dx == 0 and dy == 0:
                continue
            draw.text(
                (pad + dx - bbox[0], pad + dy - bbox[1]),
                text,
                font=font,
                fill=SUB_STROKE_COLOR,
            )

    # Draw main text
    draw.text((pad - bbox[0], pad - bbox[1]), text, font=font, fill=SUB_COLOR)

    return img


def _pil_image_to_clip(pil_img, duration, start_time, position):
    """Convert a PIL Image to an ImageClip with given duration/start/position."""
    tmp = tempfile.mktemp(suffix=".png")
    pil_img.save(tmp)
    clip = ImageClip(tmp).set_duration(duration).set_start(start_time).set_position(position)
    return clip


def build_video(plan, timings, aspect_ratio, output_path, progress_callback=None):
    """Build a final MP4 video from images + combined audio + subtitles.

    Args:
        plan: dict from kids_story/data/plan.json
        timings: dict from audio_kids.build_audio_track output
        aspect_ratio: "16:9" or "9:16"
        output_path: Path to write the final MP4
        progress_callback(scene_num, total_scenes, message) — optional

    Returns:
        Path to the written MP4 file

    Raises:
        RuntimeError if required inputs are missing.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    base_dir = Path(__file__).resolve().parent  # kids_story/

    # ---- Validate inputs ----
    audio_path = base_dir / "output" / "final" / "audio_combined.m4a"
    if not audio_path.exists():
        raise RuntimeError(
            f"Missing combined audio: {audio_path}. Run Section 4A first."
        )

    scenes = plan.get("scenes", [])
    if not scenes:
        raise RuntimeError("plan.json has no scenes.")

    if aspect_ratio not in ASPECT_MAP:
        raise ValueError(f"Unknown aspect_ratio: {aspect_ratio}")
    target_w, target_h = ASPECT_MAP[aspect_ratio]

    num_scenes = len(scenes)
    scene_timings = timings.get("scene_timings", [])
    total_duration = timings.get("total_duration", 0.0)
    subscribe_start = timings.get("subscribe_start", total_duration)

    # ---- Build scene clips with crossfade ----
    clips = []
    for i, scene in enumerate(scenes):
        scene_no = i + 1
        image_path = base_dir / "output" / "images" / f"scene_{scene_no:02d}.png"
        if not image_path.exists():
            image_path = base_dir / "output" / "images" / f"scene_{scene_no:02d}.jpg"
        if not image_path.exists():
            raise RuntimeError(
                f"Missing image for scene {scene_no}: expected scene_{scene_no:02d}.png/.jpg in output/images/"
            )

        clip = ImageClip(str(image_path))
        clip = _center_crop_clip(clip, target_w, target_h)

        # Duration from timings
        if i < len(scene_timings):
            scene_duration = scene_timings[i]["next_scene"] - scene_timings[i]["start"]
        else:
            scene_duration = float(scene.get("duration_sec", 7.0))

        clip = clip.set_duration(scene_duration)

        # Crossfade transitions
        if i > 0:
            clip = clip.crossfadein(CROSSFADE)
        if i < len(scenes) - 1:
            clip = clip.crossfadeout(CROSSFADE)

        clips.append(clip)
        if progress_callback:
            progress_callback(i + 1, num_scenes, f"Processing scene {scene_no}")

    # Composite with overlapping start times for crossfade
    composite_clips = []
    current_start = 0.0
    for i, clip in enumerate(clips):
        start = current_start if i == 0 else current_start - CROSSFADE
        if start < 0:
            start = 0.0
        composite_clips.append(clip.set_start(start))
        if i < len(scene_timings):
            current_start = scene_timings[i]["next_scene"]

    max_end = max((c.start + c.duration for c in composite_clips), default=0.0)

    composite = CompositeVideoClip(composite_clips, size=(target_w, target_h))
    composite = composite.set_duration(max_end)

    # ---- Subtitles ----
    font_path = _load_font()
    subtitle_clips = []

    for i, scene in enumerate(scenes):
        if i >= len(scene_timings):
            break
        t = scene_timings[i]
        caption = scene.get("caption", scene.get("caption_roman_urdu", f"Scene {t['scene']}"))
        sub_y = target_h * (1 - SUB_BOTTOM_MARGIN_RATIO) - SUB_FONT_SIZE / 2
        sub_img = _render_text_image(caption, SUB_FONT_SIZE, target_w, target_h, font_path)
        sub_clip = _pil_image_to_clip(
            sub_img,
            t["voice_end"] - t["voice_start"],
            t["voice_start"],
            ("center", sub_y),
        )
        subtitle_clips.append(sub_clip)

    # Subscribe outro subtitle
    sub_end = total_duration
    if sub_end > subscribe_start:
        sub_y = target_h * (1 - SUB_BOTTOM_MARGIN_RATIO) - SUB_FONT_SIZE / 2
        sub_img = _render_text_image(
            "Subscribe karein! Agli kahani jald aa rahi hai",
            SUB_FONT_SIZE,
            target_w,
            target_h,
            font_path,
        )
        sub_clip = _pil_image_to_clip(
            sub_img,
            sub_end - subscribe_start,
            subscribe_start,
            ("center", sub_y),
        )
        subtitle_clips.append(sub_clip)

    if subtitle_clips:
        composite = CompositeVideoClip([composite] + subtitle_clips, size=(target_w, target_h))
        composite = composite.set_duration(max_end)

    # Title card (2s at start) — PIL-rendered text over first scene background
    title = plan.get("story_title", plan.get("title", "Kids Story"))
    title_font_path = font_path
    title_img = _render_text_image(title, SUB_FONT_SIZE + 20, target_w, target_h, title_font_path)
    title_y = target_h * 0.3
    title_clip = _pil_image_to_clip(title_img, TITLE_CARD_DURATION, 0.0, ("center", title_y))

    # Find first image for title card background
    first_image = None
    for ext in (".png", ".jpg", ".jpeg"):
        cand = base_dir / "output" / "images" / f"scene_01{ext}"
        if cand.exists():
            first_image = cand
            break

    if first_image:
        title_bg = _center_crop_clip(ImageClip(str(first_image)), target_w, target_h)
        title_bg = title_bg.set_duration(TITLE_CARD_DURATION)
        title_composite = CompositeVideoClip([title_bg, title_clip], size=(target_w, target_h))
        title_composite = title_composite.set_duration(TITLE_CARD_DURATION)

        # Main content starts after title card
        main_shifted = composite.set_start(TITLE_CARD_DURATION)
        final_video = CompositeVideoClip([title_composite, main_shifted], size=(target_w, target_h))
        final_duration = TITLE_CARD_DURATION + max_end
    else:
        final_video = composite
        final_duration = max_end

    # ---- Audio ----
    audio_clip = AudioFileClip(str(audio_path))
    final_video = final_video.set_audio(audio_clip)
    final_video = final_video.set_duration(final_duration)

    # ---- Write output ----
    final_video.write_videofile(
        str(output_path),
        fps=24,
        codec="libx264",
        audio_codec="aac",
        temp_audiofile=tempfile.mktemp(suffix=".m4a"),
        remove_temp=True,
        verbose=False,
        logger=None,
    )

    if progress_callback:
        progress_callback(num_scenes, num_scenes, "Video assembly complete")

    return output_path
