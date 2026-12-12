"""Kids Story Studio — Section 4A: Audio Assembly.

Builds a combined audio track (voices + music) matching timing rules.
No video yet — that's Section 4B.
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
    DATA_PLAN,
    OUTPUT_IMAGES,
    OUTPUT_VOICES,
    OUTPUT_MUSIC,
    AUDIO_COMBINED,
)
from audio_kids import build_audio_track, VOICE_DELAY, SCENE_TAIL, MUSIC_VOLUME

st.set_page_config(page_title="Kids Story Studio — Section 4A", page_icon="🔊", layout="wide")

st.page_link("app.py", label="Back to main", icon="⬅️")

st.title("🔊 Section 4A — Audio Assembly")
st.caption("Build combined audio track (voices + music). No video yet.")

# ---- Guard: images, voices, music must all be present ----
missing = []

if not DATA_PLAN.exists():
    missing.append("plan.json")

try:
    plan = json.loads(DATA_PLAN.read_text(encoding="utf-8"))
    scenes = plan.get("scenes", [])
except Exception as exc:  # noqa: BLE001
    st.error(f"Could not read plan.json: {exc}")
    st.stop()

if not scenes:
    missing.append("scenes in plan.json")

# Check images exist for all scenes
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

# Check voices exist for all scenes
missing_voices = []
for i, scene in enumerate(scenes):
    scene_no = i + 1
    if not (OUTPUT_VOICES / f"vo_{scene_no:02d}.mp3").exists():
        missing_voices.append(scene_no)
if missing_voices:
    missing.append(f"voices for scenes {missing_voices}")
if not (OUTPUT_VOICES / "subscribe.mp3").exists():
    missing.append("subscribe.mp3")

# Check music
if not (OUTPUT_MUSIC / "bgm.mp3").exists():
    missing.append("bgm.mp3")

if missing:
    st.info("⬆️ Complete Sections 2B and 3 first")
    st.caption("Missing: " + ", ".join(missing))
    st.stop()

story_title = plan.get("story_title", "Untitled")
st.caption(
    f"Plan: {len(scenes)} scenes | Images: ✅ | Voices: ✅ | Music: ✅"
)

# ---- Show existing audio if available ----
audio_exists = AUDIO_COMBINED.exists()
if audio_exists:
    st.info("A combined audio track already exists.")
    st.audio(str(AUDIO_COMBINED), label="Existing combined audio")

# ---- Build button ----
button_label = "🔄 Rebuild Combined Audio Track" if audio_exists else "🔊 Build Combined Audio Track"
if st.button(button_label, use_container_width=True, type="primary"):
    progress_bar = st.progress(0)
    status_text = st.empty()

    def progress_callback(scene_num, total_scenes, message):
        progress_bar.progress(scene_num / total_scenes)
        status_text.text(f"Scene {scene_num}/{total_scenes}: {message}")

    try:
        with st.spinner("Assembling audio..."):
            result = build_audio_track(plan, AUDIO_COMBINED, progress_callback=progress_callback)
        progress_bar.progress(1.0)
        status_text.text("Audio assembly complete")

        st.success(
            f"✅ Audio assembled: {AUDIO_COMBINED}  "
            f"(total {result['total_duration']}s)"
        )

        # Timing table
        st.divider()
        st.subheader("Scene Timings")
        rows = []
        for t in result["scene_timings"]:
            rows.append(
                {
                    "Scene": t["scene"],
                    "Start (s)": t["start"],
                    "Voice start (s)": t["voice_start"],
                    "Voice end (s)": t["voice_end"],
                    "Next scene (s)": t["next_scene"],
                }
            )
        st.table(rows)
        st.caption(f"Subscribe outro starts at {result['subscribe_start']}s")

        # Audio preview
        st.divider()
        st.subheader("Preview")
        st.audio(str(AUDIO_COMBINED), label="Combined audio")

    except RuntimeError as exc:
        st.error(str(exc))
    except Exception as exc:  # noqa: BLE001
        st.error(f"Unexpected error: {exc}")
