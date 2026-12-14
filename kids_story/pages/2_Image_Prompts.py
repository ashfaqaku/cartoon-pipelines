"""Kids Story Studio — Section 2A: Image Prompt Builder.

Builds English image prompts from plan.json (no image API calls here).
All paths resolved from config_kids.py.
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
    CHARACTER_BIBLE_ROBOT,
    CHARACTER_BIBLE_SITARA,
    DATA_PLAN,
    STYLE_SUFFIX,
)

st.set_page_config(page_title="Kids Story Studio — Section 2A", page_icon="🎨", layout="wide")

st.page_link("app.py", label="Back to main", icon="⬅️")

st.title("🎨 Section 2A — Image Prompts")
st.caption("Build English image prompts from the story plan. No image API calls in this section.")

# ---- Guard: plan must exist and have scenes ----
if not DATA_PLAN.exists():
    st.info("⬆️ Complete Section 1 first")
    st.stop()

try:
    plan = json.loads(DATA_PLAN.read_text(encoding="utf-8"))
except Exception as exc:  # noqa: BLE001
    st.error(f"Could not read plan.json: {exc}")
    st.stop()

scenes = plan.get("scenes", [])
if not scenes:
    st.info("⬆️ Complete Section 1 first")
    st.stop()

story_title = plan.get("story_title", "Untitled")
st.caption(f"Plan: {len(scenes)} scenes for '{story_title}'")

# ---- Build English prompts button ----
if st.button("📝 Build English Prompts", use_container_width=True, type="primary"):
    for idx, scene in enumerate(scenes):
        caption = scene.get("caption", scene.get("caption_roman_urdu", f"Scene {idx + 1}"))
        prompt = (
            f"CHARACTER LOCK (do not change): {CHARACTER_BIBLE_ROBOT}. "
            f"{CHARACTER_BIBLE_SITARA}. Keep both characters identical in every scene. "
            f"Scene: {caption} rendered as a cartoon scene. {STYLE_SUFFIX}. "
            f"Vertical portrait 9:16 composition."
        )
        # image_prompt is ASCII English only
        scene["image_prompt"] = prompt.encode("ascii", errors="replace").decode("ascii")

    DATA_PLAN.parent.mkdir(parents=True, exist_ok=True)
    DATA_PLAN.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
    st.success("✅ English image prompts built and saved to plan.json")

# ---- Re-load plan to reflect any saved edits ----
try:
    plan = json.loads(DATA_PLAN.read_text(encoding="utf-8"))
    scenes = plan.get("scenes", [])
except Exception as exc:  # noqa: BLE001
    st.error(f"Could not read plan.json: {exc}")
    st.stop()

# ---- Meta image prompts (one per scene) ----
st.divider()
st.subheader("🖼️ Meta Image Prompts (one per scene)")
st.caption("Each prompt is English-only (ASCII). Copy any prompt into Meta (one prompt = one image).")

for idx, scene in enumerate(scenes):
    caption = scene.get("caption", scene.get("caption_roman_urdu", f"Scene {idx + 1}"))
    current_prompt = scene.get("image_prompt", "")

    col1, col2 = st.columns([4, 1])
    with col1:
        st.caption(f"Scene {idx + 1}: {caption}")
        edited = st.text_area(
            label=f"prompt_{idx}",
            value=current_prompt,
            height=120,
            key=f"prompt_{idx}",
        )
        scene["image_prompt"] = edited
    with col2:
        st.code(edited, language=None)

# ---- Save edited prompts ----
if st.button("💾 Save Edited Prompts", use_container_width=True):
    DATA_PLAN.parent.mkdir(parents=True, exist_ok=True)
    DATA_PLAN.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
    st.success("✅ Edited prompts saved to plan.json")

# ---- Batch Prompt for ElevenLabs (all scenes + subscribe in one paste) ----
st.divider()
with st.expander("🎙️ Batch Prompt for ElevenLabs (all scenes + subscribe)", expanded=False):
    st.info(
        "Copy this whole block and paste it into ElevenLabs Studio (or Text to Speech). "
        "All scenes + subscribe are included — one paste = all voices generated (saves credits). "
        "Each [SCENE N] block becomes a separate entry in ElevenLabs."
    )

    # ---- Voiceover-only instruction (prevent AI from generating images/video) ----
    batch_lines = [
        "# ==== IMPORTANT ==== #",
        "# Your job is ONLY voiceover / text-to-speech generation.",
        "# Do NOT generate images, do NOT generate video, do NOT create visual assets.",
        "# Each [SCENE N] block is a separate voiceover segment to generate as audio MP3s.",
        "# Ignore any image_prompt fields — they are not part of this task.",
        "# ===================== #",
        "",
    ]
    for idx, scene in enumerate(scenes):
        scene_no = idx + 1
        voiceover = scene.get("voiceover_text_hindi_roman_urdu") or scene.get(
            "voiceover_text", ""
        )
        batch_lines.append(f"[SCENE {scene_no}]")
        batch_lines.append(voiceover.strip())
        batch_lines.append("")

    # Subscribe block
    batch_lines.append("[SUBSCRIBE]")
    batch_lines.append(
        "अगर आपको कहानी पसंद आई, तो चैनल को सब्सक्राइब करें, लाइक करें, "
        "और बेल आइकन दबाएँ। मिलते हैं अगली कहानी में।"
    )

    batch_text = "\n".join(batch_lines)

    st.code(batch_text, language=None)

    # Editable batch text (optional tweak before copying)
    edited_batch = st.text_area(
        label="batch_prompt",
        value=batch_text,
        height=220,
        key="batch_prompt",
    )

    st.button("📋 Copy Batch Prompt", use_container_width=True, disabled=True)
    st.caption(
        "Tip: Click the copy button (📋) in the top-right corner of the code block above, "
        "then paste into ElevenLabs Studio."
    )

    with st.expander("How to use in ElevenLabs"):
        st.markdown(
            """
1. Open ElevenLabs → Studio (or Projects).
2. Create a new project.
3. Paste the batch text — each `[SCENE N]` block becomes a separate entry.
4. Select a Hindi voice (e.g. `hi-IN-MadhurNeural` or an ElevenLabs Hindi voice).
5. Generate all → download each scene as `vo_01.mp3` … `vo_06.mp3`.
6. Save to `kids_story/output/voices/`.
7. Subscribe block → `subscribe.mp3`.
            """
        )

# ---- Proof: first prompt in ASCII (English-only) ----
if scenes:
    first_prompt = scenes[0].get("image_prompt", "")
    ascii_proof = first_prompt.encode("ascii", errors="replace").decode("ascii")
    st.success(f"Proof (ASCII, English-only, first prompt):\n{ascii_proof}")
