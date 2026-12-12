"""Kids Story Studio — Section 1: Story Input.

Builds a story plan scaffold (plan.json) without calling any LLM.
Images, voices, and video assembly are NOT built here yet.
"""

import json
from pathlib import Path

import streamlit as st

# Resolve config relative to this file (pages/ -> kids_story/ config_kids.py)
CONFIG_DIR = Path(__file__).resolve().parent.parent
if str(CONFIG_DIR) not in __import__("sys").path:
    __import__("sys").path.insert(0, str(CONFIG_DIR))

from config_kids import (
    DATA_PLAN,
    DEFAULT_NUM_SCENES,
    DEFAULT_STORY_TITLE,
    MAX_NUM_SCENES,
    MIN_NUM_SCENES,
)

st.set_page_config(page_title="Kids Story Studio — Section 1", page_icon="📖", layout="wide")

st.page_link("app.py", label="⬅️ Back to main", icon="⬅️")

st.title("📖 Section 1 — Story Input")
st.caption("Build the story plan (plan.json). No LLM calls in this section.")

# ---- Story topic / title ----
story_title = st.text_input(
    "Story topic / title",
    value=DEFAULT_STORY_TITLE,
    help="Title of this episode's story.",
)

# ---- Number of scenes ----
num_scenes = st.number_input(
    "Number of scenes",
    min_value=MIN_NUM_SCENES,
    max_value=MAX_NUM_SCENES,
    value=DEFAULT_NUM_SCENES,
    step=1,
    help="How many scenes the story should have.",
)

# ---- Story outline (optional) ----
story_outline = st.text_area(
    "Story outline (optional) — one line per scene",
    value="",
    height=150,
    placeholder="Scene 1: ...\nScene 2: ...\nScene 3: ...",
    help="One line per scene to guide the plan scaffold.",
)

# ---- Build plan button ----
plan_exists = DATA_PLAN.exists()

if plan_exists:
    st.warning("⚠️ A story plan already exists. Rebuilding will overwrite it.")

if st.button("📝 Build Story Plan", use_container_width=True, type="primary"):
    # Build a scaffold plan (no LLM calls yet)
    scenes = []
    for i in range(1, int(num_scenes) + 1):
        scenes.append(
            {
                "scene_no": i,
                "caption_roman_urdu": f"Scene {i} caption (Roman Urdu)",
                "image_prompt_english": f"Scene {i} image prompt (English)",
                "voiceover_text_hindi_roman_urdu": f"Scene {i} voiceover text",
                "duration_sec": 7.0,
            }
        )

    plan = {
        "story_title": story_title,
        "story_outline": story_outline,
        "num_scenes": int(num_scenes),
        "scenes": scenes,
    }

    DATA_PLAN.parent.mkdir(parents=True, exist_ok=True)
    DATA_PLAN.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")

    st.success(f"✅ Story plan saved to {DATA_PLAN}")
    with st.expander("View plan.json", expanded=True):
        st.json(plan)

# ---- Show existing plan if present ----
elif plan_exists:
    st.info("A plan already exists. Click 'Build Story Plan' to rebuild.")
    try:
        existing = json.loads(DATA_PLAN.read_text(encoding="utf-8"))
        with st.expander("View existing plan.json", expanded=True):
            st.json(existing)
    except Exception as exc:  # noqa: BLE001
        st.error(f"Could not read existing plan: {exc}")
