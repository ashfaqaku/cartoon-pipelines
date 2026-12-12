"""Kids Story Studio — Section 2B: Generate Images.

Builds images from the English prompts in plan.json via Pollinations.ai flux.1-dev.
Trial-first flow: scene 1 trial, then generate all. No LLM calls here.
"""

import json
import sys
import time
from datetime import datetime
from pathlib import Path

import streamlit as st

# Resolve config relative to this file (pages/ -> kids_story/ config_kids.py)
CONFIG_DIR = Path(__file__).resolve().parent.parent
if str(CONFIG_DIR) not in sys.path:
    sys.path.insert(0, str(CONFIG_DIR))

from config_kids import (
    DATA_PLAN,
    OUTPUT_IMAGES,
)
from images_kids import generate_image

st.set_page_config(page_title="Kids Story Studio — Section 2B", page_icon="🖼️", layout="wide")

st.page_link("app.py", label="Back to main", icon="⬅️")

st.title("🎨 Section 2B — Generate Images")
st.caption("Generate images from English prompts (Pollinations flux.1-dev). Trial-first flow.")

# ---- Guard: plan must exist, have scenes, and all scenes need image_prompt ----
if not DATA_PLAN.exists():
    st.info("⬆️ Complete Section 2A first (build English prompts)")
    st.stop()

try:
    plan = json.loads(DATA_PLAN.read_text(encoding="utf-8"))
except Exception as exc:  # noqa: BLE001
    st.error(f"Could not read plan.json: {exc}")
    st.stop()

scenes = plan.get("scenes", [])
if not scenes:
    st.info("⬆️ Complete Section 2A first (build English prompts)")
    st.stop()

missing_prompt = [i + 1 for i, s in enumerate(scenes) if not s.get("image_prompt")]
if missing_prompt:
    st.info(f"⬆️ Complete Section 2A first (scenes {missing_prompt} missing English prompts)")
    st.stop()

story_title = plan.get("story_title", "Untitled")
st.caption(f"Plan: {len(scenes)} scenes for '{story_title}'")

# ---- Reference image uploader (optional) ----
REF_DIR = OUTPUT_IMAGES.parent / "reference"
REF_DIR.mkdir(parents=True, exist_ok=True)

uploaded = st.file_uploader(
    "🖼️ Reference image (optional)",
    type=["png", "jpg", "jpeg", "webp"],
    key="kids_ref_uploader",
)
if uploaded is not None:
    from PIL import Image as PILImage

    img = PILImage.open(uploaded)
    ref_name = f"ref_{int(time.time())}.png"
    ref_path = REF_DIR / ref_name
    img.save(str(ref_path))
    st.session_state["kids_reference_image_path"] = str(ref_path)
    st.image(str(ref_path), caption="Reference image", width=200)

if st.session_state.get("kids_reference_image_path"):
    st.caption(f"Reference set: {st.session_state['kids_reference_image_path']}")
    if st.button("❌ Clear reference"):
        st.session_state["kids_reference_image_path"] = None
        st.rerun()

ref_image_path = st.session_state.get("kids_reference_image_path")

# ---- Helpers for display ----
def scene_filename(scene_no: int) -> str:
    return f"scene_{scene_no:02d}.png"


def scene_path(scene_no: int) -> Path:
    return OUTPUT_IMAGES / scene_filename(scene_no)


# ---- Trial-first flow ----
st.divider()
st.subheader("Trial — Scene 1")

trial_exists = scene_path(1).exists()
trial_btn = st.button(
    "🎨 Generate Trial Image (Scene 1)",
    use_container_width=True,
    type="primary",
    disabled=trial_exists,
)

if trial_btn:
    prompt = scenes[0].get("image_prompt", "")
    ts = datetime.now().strftime("%H:%M:%S")
    st.caption(f"[{ts}] Generating trial image for scene 1...")
    ok = generate_image(prompt, scene_path(1), ref_image_path=ref_image_path)
    ts2 = datetime.now().strftime("%H:%M:%S")
    if ok:
        st.success(f"[{ts2}] Trial image saved: {scene_path(1)}")
        st.image(str(scene_path(1)), caption="Trial — Scene 1", use_column_width=True)
    else:
        st.error(f"[{ts2}] Trial generation failed; placeholder written.")

# Side-by-side: Regenerate Trial / Looks Good
if trial_exists:
    col_regen, col_looks = st.columns(2)
    tweak = ""
    with col_regen:
        tweak = st.text_input("Tweak the scene prompt (optional)", key="kids_trial_tweak")
        if st.button("🔄 Regenerate Trial", use_container_width=True):
            base_prompt = scenes[0].get("image_prompt", "")
            if tweak.strip():
                base_prompt = base_prompt + " " + tweak.strip()
            ts = datetime.now().strftime("%H:%M:%S")
            st.caption(f"[{ts}] Regenerating trial image for scene 1...")
            ok = generate_image(base_prompt, scene_path(1), ref_image_path=ref_image_path)
            ts2 = datetime.now().strftime("%H:%M:%S")
            if ok:
                st.success(f"[{ts2}] Trial regenerated: {scene_path(1)}")
                st.image(str(scene_path(1)), caption="Trial (regenerated) — Scene 1", use_column_width=True)
            else:
                st.error(f"[{ts2}] Regeneration failed; placeholder written.")
    with col_looks:
        if st.button(
            "✅ Looks Good — Generate All Images",
            use_container_width=True,
            type="primary",
        ):
            all_ok = True
            progress = st.progress(0)
            spinner_container = st.empty()
            preview_container = st.empty()
            for idx in range(2, len(scenes) + 1):
                prompt = scenes[idx - 1].get("image_prompt", "")
                with spinner_container:
                    st.caption(f"Generating image {idx - 1}/{len(scenes) - 1}...")
                time.sleep(2)
                st.caption("Waiting 2s before next image...")
                ok = generate_image(prompt, scene_path(idx), ref_image_path=ref_image_path)
                if not ok:
                    all_ok = False
                progress.progress((idx - 1) / (len(scenes) - 1))
                preview_container.image(str(scene_path(idx)), caption=f"Scene {idx}", use_column_width=True)
                if idx % 5 == 0:
                    st.caption("Rate-limit reset: waiting 30s...")
                    time.sleep(30)
            progress.progress(1.0)
            spinner_container.empty()
            if all_ok:
                st.success(f"✅ All {len(scenes) - 1} remaining images generated.")
            else:
                st.warning("Some images failed; placeholders written.")

# ---- Standalone: Generate All Images from Prompts ----
st.divider()
st.subheader("Generate All Images from Prompts")

if st.button("🎨 Generate All Images from Prompts", use_container_width=True):
    all_ok = True
    progress = st.progress(0)
    spinner_container = st.empty()
    preview_container = st.empty()
    total = len(scenes)
    for idx in range(1, total + 1):
        prompt = scenes[idx - 1].get("image_prompt", "")
        with spinner_container:
            st.caption(f"Generating image {idx}/{total}...")
        time.sleep(2)
        st.caption("Waiting 2s before next image...")
        ok = generate_image(prompt, scene_path(idx), ref_image_path=ref_image_path)
        if not ok:
            all_ok = False
        progress.progress(idx / total)
        preview_container.image(str(scene_path(idx)), caption=f"Scene {idx}", use_column_width=True)
        if idx % 5 == 0 and idx < total:
            st.caption("Rate-limit reset: waiting 30s...")
            time.sleep(30)
    progress.progress(1.0)
    spinner_container.empty()
    if all_ok:
        st.success(f"✅ All {total} images generated.")
    else:
        st.warning("Some images failed; placeholders written.")

# ---- Per-scene grid at bottom ----
st.divider()
st.subheader("Generated Images")

cols = st.columns(3)
for idx, scene in enumerate(scenes):
    scene_no = idx + 1
    p = scene_path(scene_no)
    with cols[idx % 3]:
        if p.exists():
            st.image(str(p), caption=f"Scene {scene_no}", use_column_width=True)
            if st.button(f"🔄 Regenerate this ({scene_no})", key=f"regen_{scene_no}", use_container_width=True):
                prompt = scene.get("image_prompt", "")
                ts = datetime.now().strftime("%H:%M:%S")
                st.caption(f"[{ts}] Regenerating scene {scene_no}...")
                ok = generate_image(prompt, p, ref_image_path=ref_image_path)
                ts2 = datetime.now().strftime("%H:%M:%S")
                if ok:
                    st.success(f"[{ts2}] Scene {scene_no} regenerated.")
                else:
                    st.error(f"[{ts2}] Regeneration failed; placeholder written.")
        else:
            st.caption(f"Scene {scene_no}: not generated yet")
