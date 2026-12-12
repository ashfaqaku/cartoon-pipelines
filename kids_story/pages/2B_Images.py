"""Kids Story Studio — Section 2B: Import Images from Meta.

Pure validation page — NO image generation, NO API calls.
User downloads images from Meta manually and saves them as scene_XX.png/.jpg.
"""

import json
import sys
from pathlib import Path

import streamlit as st
from PIL import Image as PILImage

# Resolve config relative to this file (pages/ -> kids_story/ config_kids.py)
CONFIG_DIR = Path(__file__).resolve().parent.parent
if str(CONFIG_DIR) not in sys.path:
    sys.path.insert(0, str(CONFIG_DIR))

from config_kids import (
    DATA_PLAN,
    OUTPUT_IMAGES,
)

st.set_page_config(page_title="Kids Story Studio — Section 2B", page_icon="🖼️", layout="wide")

st.page_link("app.py", label="Back to main", icon="⬅️")

st.title("🖼️ Section 2B — Import Images from Meta")
st.caption("Validate downloaded images. No image generation, no API calls.")

# ---- Guard: plan must exist and have scenes ----
if not DATA_PLAN.exists():
    st.info("⬆️ Complete Section 2A first")
    st.stop()

try:
    plan = json.loads(DATA_PLAN.read_text(encoding="utf-8"))
except Exception as exc:  # noqa: BLE001
    st.error(f"Could not read plan.json: {exc}")
    st.stop()

scenes = plan.get("scenes", [])
if not scenes:
    st.info("⬆️ Complete Section 2A first")
    st.stop()

story_title = plan.get("story_title", "Untitled")
num_scenes = len(scenes)
st.caption(f"Plan: {num_scenes} scenes for '{story_title}'")

# ---- Instructions ----
st.info(
    "1. Go to Section 2A and copy each scene's English prompt.\n"
    "2. Paste it into Meta's image generator.\n"
    '3. Download each image and save it as `kids_story/output/images/scene_01.png`, `scene_02.png`, etc.\n'
    "   (zero-padded, .png or .jpg)\n"
    "4. Come back here and click 'Check Imported Images'."
)

# ---- Check Imported Images button ----
if st.button("🔍 Check Imported Images", use_container_width=True, type="primary"):
    st.session_state["kids_images_checked"] = True

# ---- Run check ----
if st.session_state.get("kids_images_checked"):
    rows = []
    all_found = True
    min_width = 720

    for idx, scene in enumerate(scenes):
        scene_no = idx + 1
        # Check both .png and .jpg
        found_path = None
        for ext in (".png", ".jpg", ".jpeg"):
            candidate = OUTPUT_IMAGES / f"scene_{scene_no:02d}{ext}"
            if candidate.exists():
                found_path = candidate
                break

        if found_path is None:
            rows.append(
                {
                    "Scene": scene_no,
                    "Expected filename": f"scene_{scene_no:02d}.png / .jpg",
                    "Status": "❌ Missing",
                    "Dimensions": "—",
                }
            )
            all_found = False
        else:
            try:
                with PILImage.open(found_path) as im:
                    w, h = im.size
                dims = f"{w}×{h}"
                ok = w >= min_width
                status = "✅ Found" if ok else "⚠️ Too small"
                if not ok:
                    all_found = False
            except Exception:  # noqa: BLE001
                w = h = 0
                dims = "unreadable"
                status = "⚠️ Unreadable"
                all_found = False
            rows.append(
                {
                    "Scene": scene_no,
                    "Expected filename": f"scene_{scene_no:02d}{found_path.suffix}",
                    "Status": status,
                    "Dimensions": dims,
                }
            )

    st.divider()
    st.subheader("Import Check Results")
    st.table(rows)

    missing_count = sum(1 for r in rows if r["Status"] == "❌ Missing")
    if not all_found:
        st.error(
            f"{missing_count} image(s) missing or invalid. "
            f"Save them in `kids_story/output/images/` and click 'Check Imported Images' again."
        )
    else:
        st.success(f"✅ All {num_scenes} images found! Proceed to Section 3 (Voice Import).")

    # ---- Thumbnail previews ----
    st.divider()
    st.subheader("Preview")
    cols = st.columns(3)
    for idx, scene in enumerate(scenes):
        scene_no = idx + 1
        found_path = None
        for ext in (".png", ".jpg", ".jpeg"):
            candidate = OUTPUT_IMAGES / f"scene_{scene_no:02d}{ext}"
            if candidate.exists():
                found_path = candidate
                break
        with cols[idx % 3]:
            if found_path is not None:
                st.image(str(found_path), caption=f"Scene {scene_no}", width=150)
            else:
                st.caption(f"Scene {scene_no}: not found")
