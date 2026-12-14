"""Kids Story Studio — Section 4B: Video Assembly.

Builds final MP4s (16:9 and 9:16) from images + combined audio + subtitles.
No TTS, no image generation, no API calls — pure compilation.
"""

import json
import sys
from pathlib import Path

import streamlit as st

# Resolve config relative to this file (pages/ -> kids_story/ config_kids.py)
CONFIG_DIR = Path(__file__).resolve().parent.parent
if str(CONFIG_DIR) not in sys.path:
    sys.path.insert(0, str(CONFIG_DIR))

from config_kids import (
    AUDIO_COMBINED,
    DATA_PLAN,
    FINAL_16X9,
    FINAL_9X16,
    OUTPUT_IMAGES,
    OUTPUT_MUSIC,
    OUTPUT_VOICES,
)
from video_kids import build_video

st.set_page_config(page_title="Kids Story Studio — Section 4B", page_icon="🎬", layout="wide")

st.page_link("app.py", label="Back to main", icon="⬅️")

st.title("🎬 Section 4B — Video Assembly")
st.caption("Build final MP4s (16:9 YouTube and 9:16 Reels/Shorts). No generation, no API calls.")

# ---- Guards ----
missing = []

if not AUDIO_COMBINED.exists():
    missing.append("audio_combined.m4a (Section 4A)")

try:
    plan = json.loads(DATA_PLAN.read_text(encoding="utf-8"))
    scenes = plan.get("scenes", [])
except Exception as exc:  # noqa: BLE001
    st.error(f"Could not read plan.json: {exc}")
    st.stop()

if not scenes:
    missing.append("scenes in plan.json")

missing_images = []
for i, scene in enumerate(scenes):
    scene_no = i + 1
    found = False
    for ext in (".png", ".jpg", ".jpeg"):
        if (OUTPUT_IMAGES / f"scene_{scene_no:02d}{ext}").exists():
            found = True
            break
    if not found:
        missing_images.append(scene_no)
if missing_images:
    missing.append(f"images for scenes {missing_images}")

missing_voices = []
for i, scene in enumerate(scenes):
    scene_no = i + 1
    if not (OUTPUT_VOICES / f"vo_{scene_no:02d}.mp3").exists():
        missing_voices.append(scene_no)
if missing_voices:
    missing.append(f"voices for scenes {missing_voices}")
if not (OUTPUT_VOICES / "subscribe.mp3").exists():
    missing.append("subscribe.mp3")

if not (OUTPUT_MUSIC / "bgm.mp3").exists():
    missing.append("bgm.mp3")

if missing:
    st.info("⬆️ Complete Sections 2B, 3, and 4A first")
    st.caption("Missing: " + ", ".join(missing))
    st.stop()

story_title = plan.get("story_title", "Untitled")
st.caption(f"Plan: {len(scenes)} scenes | Audio: ✅ | Images: ✅")

# ---- Show existing videos ----
st.divider()
st.subheader("Existing Videos")

col_a, col_b = st.columns(2)
with col_a:
    if FINAL_16X9.exists():
        st.info("16:9 video already exists.")
        st.video(str(FINAL_16X9), format="video/mp4")
    else:
        st.caption("16:9 video: not built yet")
with col_b:
    if FINAL_9X16.exists():
        st.info("9:16 video already exists.")
        st.video(str(FINAL_9X16), format="video/mp4")
    else:
        st.caption("9:16 video: not built yet")

# ---- Build buttons ----
st.divider()
st.subheader("Build Videos")

col1, col2 = st.columns(2)

build_16x9 = col1.button("🎬 Build 16:9 (YouTube)", use_container_width=True)
build_9x16 = col2.button("📱 Build 9:16 (Reels/Shorts)", use_container_width=True)
build_both = st.button("🎬 Build Both", use_container_width=True)


def run_build(aspect_ratio, output_path):
    progress_bar = st.progress(0)
    status_text = st.empty()

    def progress_callback(scene_num, total_scenes, message):
        progress_bar.progress(scene_num / total_scenes)
        status_text.text(f"Scene {scene_num}/{total_scenes}: {message}")

    try:
        with st.spinner(f"Building {aspect_ratio} video..."):
            result_path = build_video(
                plan,
                {},  # timings — will be computed from plan durations inside build
                aspect_ratio,
                output_path,
                progress_callback=progress_callback,
            )
        progress_bar.progress(1.0)
        status_text.text(f"{aspect_ratio} video complete")

        st.success(f"✅ {aspect_ratio} video built: {result_path.name}")

        # File size & duration
        size_mb = result_path.stat().st_size / (1024 * 1024)
        dur = None
        try:
            import subprocess
            cmd = [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                str(result_path),
            ]
            dur = float(subprocess.run(cmd, capture_output=True, text=True, check=True).stdout.strip())
        except Exception:
            pass
        st.caption(f"Size: {size_mb:.2f} MB | Duration: {dur:.2f}s" if dur else f"Size: {size_mb:.2f} MB")

        st.video(str(result_path), format="video/mp4")
        with open(result_path, "rb") as f:
            st.download_button(
                label=f"⬇️ Download {result_path.name}",
                data=f.read(),
                file_name=result_path.name,
                mime="video/mp4",
                use_container_width=True,
            )
    except RuntimeError as exc:
        st.error(str(exc))
    except Exception as exc:  # noqa: BLE001
        st.error(f"Unexpected error: {exc}")


if build_16x9:
    run_build("16:9", FINAL_16X9)

if build_9x16:
    run_build("9:16", FINAL_9X16)

if build_both:
    run_build("16:9", FINAL_16X9)
    st.divider()
    run_build("9:16", FINAL_9X16)
