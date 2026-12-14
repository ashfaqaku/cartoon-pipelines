"""Kids Story Studio — Section 3: Import Voice & Music from ElevenLabs.

Pure validation page — NO TTS generation, NO edge-tts, NO ElevenLabs API calls.
User downloads MP3s from ElevenLabs manually and saves them to output/.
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
    OUTPUT_MUSIC,
    OUTPUT_VOICES,
)

st.set_page_config(page_title="Kids Story Studio — Section 3", page_icon="🎙️", layout="wide")

st.page_link("app.py", label="Back to main", icon="⬅️")

st.title("🎙️ Section 3 — Import Voice & Music from ElevenLabs")
st.caption("Validate downloaded voice and music files. No generation, no API calls.")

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
num_scenes = len(scenes)
st.caption(f"Plan: {num_scenes} scenes for '{story_title}'")

# ===========================================================================
# Part 0 — Voice Prompt for ElevenLabs
# ===========================================================================
st.divider()
st.subheader("🎙️ Voice Prompt for ElevenLabs")

if "voice_prompt_text" not in st.session_state:
    st.session_state["voice_prompt_text"] = ""

st.info(
    "Build a single batch prompt containing ALL scenes + subscribe. "
    "Copy it once and paste into ElevenLabs Studio — one paste = all voices (saves credits). "
    "The instruction block at the top tells the AI to do ONLY voiceover (no images/video)."
)

if st.button("📝 Generate Voice Prompt", use_container_width=True, type="primary"):
    voice_lines = [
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
        voice_lines.append(f"[SCENE {scene_no}]")
        voice_lines.append(voiceover.strip())
        voice_lines.append("")

    # Subscribe block
    voice_lines.append("[SUBSCRIBE]")
    voice_lines.append(
        "अगर आपको कहानी पसंद आई, तो चैनल को सब्सक्राइब करें, लाइक करें, "
        "और बेल आइकन दबाएँ। मिलते हैं अगली कहानी में।"
    )

    st.session_state["voice_prompt_text"] = "\n".join(voice_lines)
    st.success("✅ Voice prompt generated.")

if st.session_state.get("voice_prompt_text"):
    voice_prompt_text = st.session_state["voice_prompt_text"]
    st.code(voice_prompt_text, language=None)

    # Editable voice prompt (optional tweak before copying)
    edited_voice = st.text_area(
        label="voice_prompt",
        value=voice_prompt_text,
        height=220,
        key="voice_prompt_editable",
    )
    st.session_state["voice_prompt_text"] = edited_voice

    st.caption(
        "Tip: Click the copy button (📋) in the top-right corner of the code box above, "
        "then paste into ElevenLabs Studio."
    )

    with st.expander("How to use in ElevenLabs"):
        st.markdown(
            """
1. Click the copy button (top-right of the code box).
2. Open ElevenLabs → Studio (or Text to Speech).
3. Paste the whole text — the instruction block tells the AI to do ONLY voiceover.
4. Select a Hindi voice (e.g. `hi-IN-MadhurNeural` or an ElevenLabs Hindi voice).
5. Generate all → download each scene as `vo_01.mp3` … `vo_06.mp3` + `subscribe.mp3`.
6. Save to `kids_story/output/voices/`.
            """
        )

# Duration helper (optional mutagen)
def get_duration_seconds(path: Path) -> str:
    try:
        from mutagen.mp3 import MP3  # type: ignore
        audio = MP3(str(path))
        return f"{audio.info.length:.1f}s"
    except Exception:
        return "—"


# ===========================================================================
# Part A — Voice files
# ===========================================================================
st.divider()
st.subheader("Part A — Voice Files")

st.info(
    "1. Go to ElevenLabs and generate voiceover for each scene's text "
    "(from plan.json → voiceover_text).\n"
    "2. Download each MP3 and save as `kids_story/output/voices/vo_01.mp3`, `vo_02.mp3`, etc. (zero-padded).\n"
    "3. Also generate the Subscribe outro and save as `kids_story/output/voices/subscribe.mp3`.\n"
    "4. Come back and click 'Check Voice Files'."
)

if st.button("🔍 Check Voice Files", use_container_width=True, type="primary"):
    st.session_state["kids_voice_checked"] = True

if st.session_state.get("kids_voice_checked"):
    voice_rows = []
    voice_all_ok = True

    for idx, scene in enumerate(scenes):
        scene_no = idx + 1
        p = OUTPUT_VOICES / f"vo_{scene_no:02d}.mp3"
        if p.exists():
            size_kb = p.stat().st_size / 1024
            if size_kb > 1:
                status = "✅ Found"
                voice_rows.append(
                    {
                        "Scene": scene_no,
                        "Expected filename": f"vo_{scene_no:02d}.mp3",
                        "Status": status,
                        "Size (KB)": f"{size_kb:.1f}",
                        "Duration": get_duration_seconds(p),
                    }
                )
            else:
                status = "⚠️ Empty (<1KB)"
                voice_rows.append(
                    {
                        "Scene": scene_no,
                        "Expected filename": f"vo_{scene_no:02d}.mp3",
                        "Status": status,
                        "Size (KB)": f"{size_kb:.1f}",
                        "Duration": "—",
                    }
                )
                voice_all_ok = False
        else:
            voice_rows.append(
                {
                    "Scene": scene_no,
                    "Expected filename": f"vo_{scene_no:02d}.mp3",
                    "Status": "❌ Missing",
                    "Size (KB)": "—",
                    "Duration": "—",
                }
            )
            voice_all_ok = False

    # subscribe.mp3
    sub_p = OUTPUT_VOICES / "subscribe.mp3"
    if sub_p.exists():
        size_kb = sub_p.stat().st_size / 1024
        if size_kb > 1:
            sub_status = "✅ Found"
        else:
            sub_status = "⚠️ Empty (<1KB)"
            voice_all_ok = False
    else:
        sub_status = "❌ Missing"
        voice_all_ok = False
    voice_rows.append(
        {
            "Scene": "Subscribe",
            "Expected filename": "subscribe.mp3",
            "Status": sub_status,
            "Size (KB)": f"{sub_p.stat().st_size / 1024:.1f}" if sub_p.exists() else "—",
            "Duration": get_duration_seconds(sub_p) if sub_p.exists() else "—",
        }
    )

    st.table(voice_rows)
    missing_count = sum(1 for r in voice_rows if r["Status"] == "❌ Missing")
    empty_count = sum(1 for r in voice_rows if r["Status"] == "⚠️ Empty (<1KB)")

    # Audio previews
    st.caption("Voice previews:")
    for idx, scene in enumerate(scenes):
        p = OUTPUT_VOICES / f"vo_{idx + 1:02d}.mp3"
        if p.exists():
            st.audio(str(p), label=f"Scene {idx + 1} voice preview")
    if sub_p.exists():
        st.audio(str(sub_p), label="Subscribe outro preview")

    if missing_count or empty_count:
        st.error(
            f"{missing_count} missing + {empty_count} empty voice file(s). "
            f"Save them in `kids_story/output/voices/` and click 'Check Voice Files' again."
        )
    else:
        st.success(f"✅ All {num_scenes} voice files + subscribe.mp3 found!")

# ===========================================================================
# Part B — Background music
# ===========================================================================
st.divider()
st.subheader("Part B — Background Music")

st.info(
    "1. Go to ElevenLabs (or your music source) and generate/download a "
    "background music track.\n"
    "2. Save as `kids_story/output/music/bgm.mp3`.\n"
    "3. Come back and click 'Check Music File'."
)

if st.button("🔍 Check Music File", use_container_width=True, type="primary"):
    st.session_state["kids_music_checked"] = True

music_ok = False
if st.session_state.get("kids_music_checked"):
    bgm_p = OUTPUT_MUSIC / "bgm.mp3"
    music_rows = []
    if bgm_p.exists():
        size_kb = bgm_p.stat().st_size / 1024
        if size_kb > 10:
            status = "✅ Found"
            music_ok = True
        else:
            status = "⚠️ Too small (<10KB)"
    else:
        status = "❌ Missing"
    music_rows.append(
        {
            "File": "bgm.mp3",
            "Status": status,
            "Size (KB)": f"{bgm_p.stat().st_size / 1024:.1f}" if bgm_p.exists() else "—",
            "Duration": get_duration_seconds(bgm_p) if bgm_p.exists() else "—",
        }
    )
    st.table(music_rows)
    if bgm_p.exists() and music_ok:
        st.success("✅ Background music found!")
        st.audio(str(bgm_p), label="Background music preview")
    else:
        st.error("bgm.mp3 missing or too small. Save it in `kids_story/output/music/` and click 'Check Music File' again.")

# ===========================================================================
# Part C — Overall readiness
# ===========================================================================
st.divider()
st.subheader("Overall Readiness")

voice_complete = st.session_state.get("kids_voice_checked") and all(
    r["Status"] == "✅ Found" for r in voice_rows
) if st.session_state.get("kids_voice_checked") else False

if voice_complete and music_ok:
    st.success("✅ Section 3 complete! Proceed to Section 4 (Compilation).")
else:
    missing_bits = []
    if st.session_state.get("kids_voice_checked") and not voice_complete:
        missing_bits.append("voice file(s)")
    if st.session_state.get("kids_music_checked") and not music_ok:
        missing_bits.append("background music")
    if not st.session_state.get("kids_voice_checked"):
        missing_bits.append("voice files (not checked yet)")
    if not st.session_state.get("kids_music_checked"):
        missing_bits.append("background music (not checked yet)")
    st.warning(
        "Still missing: " + ", ".join(missing_bits) + ". "
        "Download the files from ElevenLabs, save them to the correct folders, then re-check."
    )
