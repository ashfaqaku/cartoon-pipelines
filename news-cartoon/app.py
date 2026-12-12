"""GTAClips News-Cartoon Generator — Streamlit app.

Single vertical flow (no tabs): News → Script → Voice → Images → Video.
All sections appear one below the other on one scrolling page so the user can
always see which article/script/line is being processed at each step.
"""

import asyncio
import io
import json
import time
import traceback
from pathlib import Path

import edge_tts
import streamlit as st
from PIL import Image as PILImage

from news_cartoon.config import Settings
from news_cartoon.news import fetch_news, Article
from news_cartoon.script import generate_script
from news_cartoon.images import (
    generate_images,
    _build_prompt,
    _generate_via_pollinations,
    _generate_via_nvidia,
    _write_fallback_placeholder,
)
from news_cartoon.voice import generate_voices, _synthesize

# ---------------------------------------------------------------------------
# Space Management — cleanup helpers
# ---------------------------------------------------------------------------

OUTPUT_ROOT = Path("output")
VOICES_DIR = OUTPUT_ROOT / "voices"
IMAGES_DIR = OUTPUT_ROOT / "images"

# Local cache for fetched articles (isolates news-fetch failures from script generation)
DATA_DIR = Path("data")
ARTICLES_CACHE = DATA_DIR / "fetched_articles.json"


def save_articles_locally(articles: list) -> Path:
    """Save fetched articles to a local JSON file so script generation can reuse them
    without re-fetching from Google News (avoids 429 rate-limit on every generation)."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    payload = [
        {
            "title": a.title,
            "summary": a.summary,
            "source": a.source,
            "link": a.link,
        }
        for a in articles
    ]
    ARTICLES_CACHE.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"DEBUG: Saved {len(articles)} article(s) to local cache: {ARTICLES_CACHE}")
    return ARTICLES_CACHE


def load_articles_locally() -> list:
    """Load previously fetched articles from the local JSON cache."""
    if not ARTICLES_CACHE.exists():
        print(f"DEBUG: Local cache not found: {ARTICLES_CACHE}")
        return []
    payload = json.loads(ARTICLES_CACHE.read_text(encoding="utf-8"))
    articles = [
        Article(title=p["title"], summary=p["summary"], source=p["source"], link=p["link"])
        for p in payload
    ]
    print(f"DEBUG: Loaded {len(articles)} article(s) from local cache: {ARTICLES_CACHE}")
    return articles


def _safe_cleanup_files(directory: Path, patterns: tuple[str, ...]) -> int:
    """Delete files matching any of ``patterns`` inside ``directory``.

    Only files are removed (never the folder itself). Returns the number of
    files deleted. Fail-safe: never raises.
    """
    deleted = 0
    if not directory.exists():
        return 0
    for pattern in patterns:
        for file_path in directory.glob(pattern):
            if file_path.is_file():
                try:
                    file_path.unlink()
                    deleted += 1
                except Exception:  # pragma: no cover - file locked, etc.
                    pass
    return deleted


def clear_output_folders() -> int:
    """Remove generated media files from output folders (fail-safe).

    Returns the total number of files deleted.
    """
    total = 0
    total += _safe_cleanup_files(VOICES_DIR, ("*.mp3",))
    total += _safe_cleanup_files(IMAGES_DIR, ("*.png",))
    total += _safe_cleanup_files(OUTPUT_ROOT, ("*.mp4",))
    return total


# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="GTAClips News-Cartoon Generator",
    layout="wide",
    page_icon="🎬",
)

# ---------------------------------------------------------------------------
# Sidebar settings (unchanged)
# ---------------------------------------------------------------------------
st.sidebar.title("⚙️ Settings")

voice_option = st.sidebar.selectbox(
    "Voice",
    [
        "🇵🇰 Urdu Male (ur-PK-AsadNeural)",
        "🇵🇰 Urdu Female (ur-PK-UzmaNeural)",
        "🇮🇳 Hindi Male (hi-IN-MadhurNeural)",
        "🇮🇳 Hindi Female (hi-IN-SwaraNeural)",
        "🇬🇧 English Male (en-GB-RyanNeural)",
    ],
    index=0,
)

voice_speed = st.sidebar.slider(
    "⚡ Speaking Speed",
    min_value=-20,
    max_value=50,
    value=0,
    step=10,
    help="Negative is slower, positive is faster.",
)

script_language = st.sidebar.selectbox(
    "🌐 Script Language",
    options=["Hindi (हिंदी)", "English", "Urdu (اردو)"],
    index=0,  # Default to Hindi
)
st.session_state.script_language = script_language

news_topic = st.sidebar.selectbox(
    "📰 News Topic",
    options=["technology", "cricket", "bollywood", "politics", "business", "entertainment"],
    index=0,
)
st.session_state.news_topic = news_topic

image_style = st.sidebar.selectbox(
    "Image Style",
    ["2D Cartoon", "3D Pixar", "Comic Book", "Realistic"],
    index=0,
)

scenes_count = st.sidebar.slider(
    "Scenes",
    min_value=2,
    max_value=10,
    value=4,
)

st.sidebar.divider()
if st.sidebar.button("🗑️ Clear All Output Files"):
    try:
        freed = clear_output_folders()
        st.session_state.script_text = ""
        st.session_state.voice_files = []
        st.session_state.image_files = []
        st.session_state.generated_images = {}
        st.session_state.trial_image_path = None
        st.session_state.images_approved = False
        st.session_state.reference_image_path = None
        st.session_state.video_path = None
        st.sidebar.success(f"✅ Output folder cleared ({freed} file(s) removed). Space freed!")
    except Exception as exc:
        st.sidebar.error(f"Cleanup failed: {exc}")

# ---------------------------------------------------------------------------
# Session state initialization
# ---------------------------------------------------------------------------
if "script_text" not in st.session_state:
    st.session_state.script_text = ""
if "script_language" not in st.session_state:
    st.session_state.script_language = "Hindi (हिंदी)"
if "voice_files" not in st.session_state:
    st.session_state.voice_files = []
if "image_files" not in st.session_state:
    st.session_state.image_files = []
if "video_path" not in st.session_state:
    st.session_state.video_path = None
if "reference_image_path" not in st.session_state:
    st.session_state.reference_image_path = None
if "trial_image_path" not in st.session_state:
    st.session_state.trial_image_path = None
if "images_approved" not in st.session_state:
    st.session_state.images_approved = False
if "generated_images" not in st.session_state:
    st.session_state.generated_images = {}

# ---------------------------------------------------------------------------
# Helper: parse script from session state
# ---------------------------------------------------------------------------
def get_script_lines():
    """Parse the script JSON from session state into a list of line dicts."""
    script_text = st.session_state.get("script_text", "")
    if not script_text:
        return []
    try:
        script_data = json.loads(script_text)
        return script_data.get("lines", [])
    except (json.JSONDecodeError, KeyError, TypeError):
        return []


# ---------------------------------------------------------------------------
# Section 1 — Fetch News
# ---------------------------------------------------------------------------
st.header("📰 Section 1 — Fetch News")

news_url = st.text_input(
    "News URL",
    placeholder="Paste news URL here (or leave empty to auto-fetch latest)",
    key="news_url_input",
)

# Step 1: Fetch news articles for preview
if st.button("📥 Fetch News Articles", key="fetch_news_btn"):
    try:
        with st.spinner("Fetching news articles..."):
            # Auto-cleanup: remove old voices and images before a new run.
            try:
                cleared = clear_output_folders()
                if cleared:
                    st.info(f"🧹 Auto-cleaned {cleared} old output file(s) before new run.")
            except Exception:
                pass

            settings = Settings.from_env()

            # Use the URL/topic if provided; otherwise fall back to sidebar topic.
            topic = (
                news_url.strip()
                if news_url and news_url.strip()
                else st.session_state.get("news_topic", "technology")
            )
            articles = fetch_news(
                topic=topic,
                country=settings.country,
                limit=settings.limit,
            )

            # Validate the fetched articles before proceeding.
            if not articles:
                st.error(
                    "No news articles found. Please try a different topic "
                    "or check your internet connection."
                )
                st.stop()

            st.session_state.fetched_articles = articles
            st.session_state.selected_article_idx = 0

            # Save articles to local cache so generation can reuse them without re-fetching.
            cache_path = save_articles_locally(articles)
            st.info(f"📁 Articles cached locally: {cache_path}")

        st.success(
            f"Fetched {len(articles)} news article(s) for topic '{topic}'. "
            "Select an article below to generate the script."
        )
    except ValueError as exc:
        traceback.print_exc()
        st.warning(
            "⚠️ The AI is currently busy or rate-limited. Please wait "
            "30 seconds and try again."
        )
    except Exception as exc:
        traceback.print_exc()
        st.error(f"Failed to fetch news: {str(exc)}")

# Step 2: Show article previews and let user select one
articles = st.session_state.get("fetched_articles", [])
if articles:
    st.markdown("### 📄 Select an Article")

    for idx, article in enumerate(articles):
        is_selected = idx == st.session_state.get("selected_article_idx", 0)
        tick = " ✅" if is_selected else ""
        with st.expander(
            f"Article {idx + 1}: {article.title[:80]}{tick}",
            expanded=(idx == st.session_state.get("selected_article_idx", 0)),
        ):
            st.write(f"**Source:** {article.source}")
            st.write(f"**Summary:** {article.summary[:300]}...")
            st.write(f"**Link:** {article.link}")

            button_label = "✅ Selected" if is_selected else "Use this article for script"
            if st.button(
                button_label,
                key=f"select_article_{idx}",
                disabled=is_selected,
            ):
                st.session_state.selected_article_idx = idx

    # Step 3: Generate script from selected article (Section 2 header follows below)
    st.markdown("---")

# ---------------------------------------------------------------------------
# Section 2 — Script Language & Generate Script
# ---------------------------------------------------------------------------
st.header("🎬 Section 2 — Generate Cartoon Script")

# Show which article is being scripted.
selected_idx = st.session_state.get("selected_article_idx", 0)

# Load articles from local cache (isolates news-fetch 429s from script generation).
cached_articles = load_articles_locally()
if cached_articles and (not articles or selected_idx >= len(articles)):
    articles = cached_articles
    selected_idx = min(selected_idx, len(articles) - 1)

if not articles:
    st.info("⬆️ Complete Section 1 first — fetch news and select an article.")
    selected_article = None
else:
    selected_article = articles[selected_idx]

if selected_article is not None:
    st.info(f"Using article: **{selected_article.title}** — {selected_article.source}")

if st.button(
    "🎬 Generate Cartoon Script from Selected Article",
    type="primary",
    key="generate_script_btn",
    disabled=(selected_article is None),
):
    try:
        with st.spinner("Generating cartoon script..."):
            settings = Settings.from_env()

            print(
                f"DEBUG GENERATE: Using article index={selected_idx} "
                f"title='{selected_article.title[:80]}' source='{selected_article.source}'"
            )
            script = generate_script(
                selected_article,
                settings,
                language=st.session_state.script_language,
            )

            # Store as a formatted JSON string so it's editable in the text area.
            script_text = json.dumps(script, indent=2, ensure_ascii=False)
            st.session_state.script_text = script_text

        line_count = len(script.get("lines", []))
        st.success(
            f"Script generated successfully! Total lines: {line_count}"
        )
    except ValueError as exc:
        # Friendly degradation for LLM empty-content / rate-limit errors.
        traceback.print_exc()
        st.warning(
            "⚠️ The AI is currently busy or rate-limited. Please wait "
            "30 seconds and try again."
        )
    except Exception as exc:
        traceback.print_exc()
        st.error(f"Failed to generate script: {str(exc)}")

# Display the generated script (editable).
script_value = st.session_state.get("script_text") or ""
if script_value:
    st.markdown("### 📝 Generated Script (review & edit)")
    edited_script = st.text_area(
        "Script JSON",
        value=script_value,
        height=400,
        key="script_text_area",
    )
    if edited_script != script_value:
        st.session_state.script_text = edited_script

# Parse script lines for use in downstream sections.
script_lines = get_script_lines()

# ---------------------------------------------------------------------------
# Section 3 — Voice Generation
# ---------------------------------------------------------------------------
st.header("🎙️ Section 3 — Voice Generation")

if not script_lines:
    st.info("⬆️ Complete Section 2 first — generate a cartoon script before voicing.")
else:
    # Script context box at the top: clearly show which script is being voiced.
    st.info(
        f"Voicing script for article: **{selected_article.title}** — "
        f"{selected_article.source}  |  {len(script_lines)} lines"
    )
    with st.expander("👀 Preview script being voiced", expanded=False):
        for i, line in enumerate(script_lines, start=1):
            speaker = line.get("speaker", "")
            text = line.get("text", "")
            scene = line.get("scene_description", "")
            st.caption(f"**Line {i}** [{speaker}]: {text}")
            st.caption(f"  Scene: {scene}")

    # Default voice based on script language.
    script_lang = st.session_state.get("script_language", "Hindi (हिंदी)")
    if script_lang == "English":
        voice_options = [
            "en-US-GuyNeural",
            "en-US-JennyNeural",
            "en-GB-RyanNeural",
        ]
        default_voice = "en-US-GuyNeural"
        default_test_text = script_lines[0].get("text", "") if script_lines else "This is a test voice for the cartoon script."
    elif script_lang == "Hindi (हिंदी)":
        voice_options = [
            "hi-IN-MadhurNeural",
            "hi-IN-SwaraNeural",
        ]
        default_voice = "hi-IN-MadhurNeural"
        default_test_text = script_lines[0].get("text", "") if script_lines else ""
        if not default_test_text:
            default_test_text = "यह एक टेस्ट है, आवाज की जांच के लिए।"
    else:
        voice_options = [
            "hi-IN-MadhurNeural",
            "hi-IN-SwaraNeural",
        ]
        default_voice = "hi-IN-MadhurNeural"
        default_test_text = script_lines[0].get("text", "") if script_lines else ""
        if not default_test_text:
            default_test_text = "یہ ایک ٹیسٹ ہے، آواز کی جانچ کے لیے۔"

    # --- Voice Test Section -------------------------------------------------
    st.markdown("### 🔊 Test a Single Voice")
    preview_voice = st.selectbox(
        "Select a voice to test",
        options=voice_options,
        index=0,
        key="preview_voice",
    )
    preview_text = st.text_input(
        "Test sentence",
        value=default_test_text,
        key="preview_text",
    )

    if st.button("🔊 Test This Voice", key="test_voice_btn"):
        try:
            with st.spinner("Synthesizing test voice..."):
                settings = Settings.from_env()
                output_dir = Path("output/voices")
                output_dir.mkdir(parents=True, exist_ok=True)
                preview_path = output_dir / "test_preview.mp3"

                # Extract ONLY the clean voice ID to avoid passing emoji labels to edge_tts.
                voice_id = preview_voice.split("(")[-1].strip(")") if "(" in preview_voice else preview_voice
                voice_id = voice_id.strip().strip('"').strip("'")

                # Empty-text guard: edge-tts fails on empty strings.
                test_text = (preview_text or "").strip()
                if not test_text:
                    test_text = default_test_text

                print(
                    f"DEBUG VOICE: Attempting to synthesize with voice_id='{voice_id}', "
                    f"rate={voice_speed}, text='{test_text[:50]}...'"
                )

                asyncio.run(
                    _synthesize(
                        text=test_text,
                        voice=voice_id,
                        output_path=preview_path,
                        rate=voice_speed,
                    )
                )

            st.audio(str(preview_path), format="audio/mp3")
            st.success("✅ Test voice synthesized. Play it above to preview.")
        except Exception as exc:
            traceback.print_exc()
            st.warning(
                "⚠️ Voice generation skipped due to API limits. "
                "We will fix this in the next update."
            )

    st.divider()

    # --- Full Generation Section -------------------------------------------
    st.markdown("### 🎙️ Generate Voices for All Scenes")
    st.write(f"Found {len(script_lines)} dialogue lines to synthesize.")

    st.caption(
        f"💡 Default voice for '{script_lang}': {default_voice}"
    )

    # Skip Voice bypass button — lets user bypass broken TTS and test
    # Images/Video pipeline directly.
    if st.button("⏭️ Skip Voice Generation (Proceed to Images/Video)", key="skip_voice_btn"):
        st.session_state.voice_files = []
        st.info("Voice generation skipped. Video will be assembled with subtitles only.")
        st.rerun()

    if st.button("✅ Generate Voices for ALL Scenes", key="generate_voices_btn"):
        try:
            with st.spinner("Generating voices... This may take a moment."):
                settings = Settings.from_env()

                output_dir = Path("output/voices")
                # Extract ONLY the clean voice ID to avoid passing emoji labels to edge_tts.
                voice_id = preview_voice.split("(")[-1].strip(")") if "(" in preview_voice else preview_voice
                voice_id = voice_id.strip().strip('"').strip("'")

                print(
                    f"DEBUG VOICE: Attempting to generate all voices with voice_id='{voice_id}', "
                    f"rate={voice_speed}, {len(script_lines)} lines"
                )
                voice_lines = generate_voices(
                    script_lines=script_lines,
                    output_dir=output_dir,
                    settings=settings,
                    voice=voice_id,
                    rate=voice_speed,
                )

                # Store MP3 paths in session state. Skip None audio_paths
                # (lines that failed synthesis) so the pipeline can continue.
                st.session_state.voice_files = [
                    str(vl.audio_path) for vl in voice_lines if vl.audio_path is not None
                ]

            st.success(
                f"✅ Generated {len(st.session_state.voice_files)} voice clips successfully!"
            )
        except Exception as exc:
            traceback.print_exc()
            # Fail-safe cleanup: remove partially generated MP3s for this run.
            try:
                cleared = _safe_cleanup_files(VOICES_DIR, ("*.mp3",))
                st.session_state.voice_files = []
                if cleared:
                    st.info(f"🧹 Cleaned up {cleared} partial voice file(s) after failure.")
            except Exception:
                pass
            st.warning(
                "⚠️ Voice generation skipped due to API limits. "
                "We will fix this in the next update."
            )

    # Display results: preview each generated voice clip with full line context.
    if st.session_state.voice_files:
        st.markdown("### 🔊 Voice Preview (Generated)")
        for idx, audio_path in enumerate(st.session_state.voice_files):
            line_text = script_lines[idx].get("text", "") if idx < len(script_lines) else ""
            speaker = script_lines[idx].get("speaker", "") if idx < len(script_lines) else ""
            scene_desc = script_lines[idx].get("scene_description", "") if idx < len(script_lines) else ""

            with st.container():
                st.markdown(f"**Line {idx + 1}** — {speaker}")
                st.caption(f"Text: {line_text}")
                st.caption(f"Scene: {scene_desc}")
                st.audio(audio_path, format="audio/mp3")
                st.divider()

# ---------------------------------------------------------------------------
# Section 4 — Image Generation
# ---------------------------------------------------------------------------
st.header("🖼️ Section 4 — Image Generation")


def _generate_image_for_prompt(prompt: str, out_path: Path, scene_num: int) -> None:
    """Generate a single image from a fully-built prompt (no further prompt
    modification — the reference-image hint and any tweaks are baked into the
    prompt by Stage A).

    Falls back to a solid-color placeholder if generation fails so the pipeline
    never crashes on a single bad image.

    Rate-limit handling:
      - Sleeps 2s before every call so Pollinations.ai isn't hammered.
      - Retries up to 3 times on HTTP 429 / connection error (backoff 5s, 10s, 20s).
      - On final failure, writes a fallback placeholder and does NOT raise.
    """
    import requests as _requests

    settings = Settings.from_env()
    use_nvidia = bool(settings.nvidia_image_model)
    reference_image_path = st.session_state.get("reference_image_path")

    # --- Rate limit: sleep before every call --------------------------------
    print(f"DEBUG: Waiting 2s before generating image {scene_num}...")
    time.sleep(2)

    # --- Retry loop (3 attempts with backoff) -------------------------------
    last_exc = None
    for attempt in range(3):
        try:
            if use_nvidia:
                _generate_via_nvidia(
                    prompt, settings, out_path, scene_num,
                    reference_image_path=reference_image_path,
                )
            else:
                _generate_via_pollinations(prompt, out_path, scene_num)
            # Success — done.
            if not out_path.exists() or out_path.stat().st_size == 0:
                _write_fallback_placeholder(out_path, scene_num)
            return
        except _requests.exceptions.RequestException as exc:
            last_exc = exc
            wait = [5, 10, 20][attempt]
            print(
                f"DEBUG: Image {scene_num} attempt {attempt + 1}/3 failed "
                f"(connection error): {exc}. Retrying in {wait}s..."
            )
            time.sleep(wait)
            continue
        except RuntimeError as exc:
            # Check if this is an HTTP 429 / rate-limit error.
            msg = str(exc)
            if "429" in msg or "rate limit" in msg.lower() or "Free limit" in msg:
                last_exc = exc
                wait = [5, 10, 20][attempt]
                print(
                    f"DEBUG: Image {scene_num} attempt {attempt + 1}/3 failed "
                    f"(rate-limited): {exc}. Retrying in {wait}s..."
                )
                time.sleep(wait)
                continue
            # Non-rate-limit runtime error — don't retry, fall through to placeholder.
            print(f"DEBUG: Image {scene_num} failed (non-retryable): {exc}")
            break
        except Exception as exc:
            last_exc = exc
            print(f"DEBUG: Image {scene_num} attempt {attempt + 1}/3 failed: {exc}")
            if attempt < 2:
                time.sleep([5, 10, 20][attempt])
            continue

    # All retries exhausted — write fallback placeholder, never raise.
    print(f"DEBUG: Image {scene_num} failed after 3 retries — writing fallback placeholder.")
    try:
        _write_fallback_placeholder(out_path, scene_num)
    except Exception:
        pass


if not script_lines:
    st.info("⬆️ Complete Section 2 first — generate a cartoon script before creating images.")
else:
    # Script context box at the top: clearly show which script is being imaged.
    st.info(
        f"Generating images for article: **{selected_article.title}** — "
        f"{selected_article.source}  |  {len(script_lines)} scenes"
    )
    with st.expander("👀 Preview script being imaged", expanded=False):
        for i, line in enumerate(script_lines, start=1):
            scene = line.get("scene_description", "")
            st.caption(f"**Scene {i}**: {scene}")

    st.divider()

    # -----------------------------------------------------------------------
    # Feature 1 — Reference Image Upload (optional) — moved to top
    # -----------------------------------------------------------------------
    st.markdown("### 🖼️ Reference Image (optional — guides all generated images)")
    ref_upload = st.file_uploader(
        "🖼️ Upload Reference Image (optional)",
        type=["png", "jpg", "jpeg", "webp"],
        key="ref_image_uploader",
    )

    if ref_upload is not None:
        try:
            pil_image = PILImage.open(ref_upload)
            ref_dir = DATA_DIR / "reference_images"
            ref_dir.mkdir(parents=True, exist_ok=True)
            ts = int(time.time())
            ref_path = ref_dir / f"ref_{ts}.png"
            pil_image.save(str(ref_path))
            st.session_state.reference_image_path = str(ref_path)
            print(f"DEBUG: Saved reference image to {ref_path}")
        except Exception as exc:
            traceback.print_exc()
            st.error(f"Failed to process reference image: {str(exc)}")

    # Show reference image preview + clear button when one is set.
    if st.session_state.get("reference_image_path"):
        try:
            ref_img = PILImage.open(st.session_state.reference_image_path)
            st.image(ref_img, caption="Reference image (will guide all generated images)", width=200)
        except Exception:
            st.caption(f"Reference image: {st.session_state.reference_image_path}")

        if st.button("❌ Clear reference image", key="clear_ref_btn"):
            st.session_state.reference_image_path = None
            st.rerun()

    st.divider()

    # -----------------------------------------------------------------------
    # Stage A — Build Image Prompts from Script (fast, no API calls)
    # -----------------------------------------------------------------------
    st.markdown("### 📝 Stage A — Build Image Prompts from Script")
    st.caption("Prepares prompts for every scene using the scene descriptions. No image generation yet.")

    if not st.session_state.get("image_prompts_built", False):
        if st.button(
            "📝 Build Image Prompts for All Scenes",
            key="build_prompts_btn",
            disabled=not bool(script_lines),
        ):
            try:
                reference_image_path = st.session_state.get("reference_image_path")

                settings = Settings.from_env()
                image_prompts = []
                for i, line in enumerate(script_lines, start=1):
                    scene_description = line.get("scene_description", "") or "News studio background"
                    prompt = _build_prompt(
                        scene_description,
                        reference_image_path=reference_image_path,
                        settings=settings,
                    )

                    image_prompts.append({
                        "scene_num": i,
                        "prompt": prompt,
                    })

                # Clear any stale text-area widget state so prompts render fresh.
                for i in range(len(script_lines)):
                    st.session_state.pop(f"prompt_{i}", None)

                st.session_state.image_prompts = image_prompts
                st.session_state.image_prompts_built = True
                print(f"DEBUG: Built {len(image_prompts)} image prompt(s)")
                st.success(f"✅ Built {len(image_prompts)} image prompt(s). Edit them below if needed, then save.")
            except Exception as exc:
                traceback.print_exc()
                st.error(f"Failed to build image prompts: {str(exc)}")

    prompts_built = st.session_state.get("image_prompts_built", False)
    image_prompts = st.session_state.get("image_prompts", [])

    if prompts_built and image_prompts:
        with st.container():
            for i, entry in enumerate(image_prompts):
                line = script_lines[i] if i < len(script_lines) else {}
                speaker = line.get("speaker", "")
                scene_desc = line.get("scene_description", "")
                st.caption(f"**Line {entry['scene_num']}** [{speaker}]: {scene_desc}")
                st.text_area(
                    f"Image prompt — Line {entry['scene_num']}",
                    value=entry["prompt"],
                    key=f"prompt_{i}",
                    height=120,
                )

        if st.button("💾 Save Edited Prompts", key="save_prompts_btn"):
            try:
                updated = []
                for i, entry in enumerate(image_prompts):
                    edited = st.session_state.get(f"prompt_{i}", entry["prompt"])
                    updated.append({
                        "scene_num": entry["scene_num"],
                        "prompt": edited,
                    })
                st.session_state.image_prompts = updated
                image_prompts = updated
                print(f"DEBUG: Saved {len(updated)} edited prompt(s)")
                st.success(f"✅ Saved {len(updated)} edited prompt(s).")
            except Exception as exc:
                traceback.print_exc()
                st.error(f"Failed to save edited prompts: {str(exc)}")

    st.divider()

    # -----------------------------------------------------------------------
    # Stage B — Generate Images from Prepared Prompts (trial-first workflow)
    # -----------------------------------------------------------------------
    st.markdown("### 🎨 Stage B — Generate Images")

    trial_idx = 0  # Line 1 is the trial
    trial_done = st.session_state.trial_image_path is not None
    approved = st.session_state.images_approved

    # Helper to build the list of image paths for display (trial + generated).
    def build_image_files():
        files = []
        for i in range(len(script_lines)):
            if i == trial_idx and st.session_state.trial_image_path:
                files.append(st.session_state.trial_image_path)
            elif i in st.session_state.generated_images:
                files.append(st.session_state.generated_images[i])
            else:
                files.append(None)
        return files

    # ---- Step 1: Trial image (only if no trial yet) ----
    if not trial_done:
        trial_disabled = not (prompts_built and image_prompts)
        if st.button(
            "🎨 Generate Trial Image (Line 1 from prepared prompt)",
            key="trial_image_btn",
            disabled=trial_disabled,
        ):
            try:
                trial_prompt = image_prompts[trial_idx]["prompt"] if image_prompts else ""
                if not trial_prompt:
                    st.error("Stage A hasn't built prompts yet. Build prompts first.")
                else:
                    with st.spinner("Generating trial image for Line 1..."):
                        settings = Settings.from_env()
                        output_dir = Path("output/images")
                        output_dir.mkdir(parents=True, exist_ok=True)
                        out_path = output_dir / "scene_001_trial.png"

                        _generate_image_for_prompt(
                            trial_prompt, out_path, trial_idx + 1,
                        )
                        st.session_state.trial_image_path = str(out_path)
                        print(f"DEBUG: Trial image saved to {out_path}")
            except Exception as exc:
                traceback.print_exc()
                st.warning("⚠️ Image API is busy. Could not generate trial image.")

    # ---- Step 2: Show trial + approve/regenerate ----
    if trial_done:
        st.markdown("#### Trial image for Line 1 — check style, character look, and scene match before generating all.")
        st.image(
            st.session_state.trial_image_path,
            caption="Trial image for Line 1 — check style, character look, and scene match before generating all.",
            use_column_width=True,
        )

        tweak_input = st.text_input(
            "Tweak the scene prompt (optional)",
            value="",
            key="trial_tweak_input",
            help="Extra words appended to Line 1's prompt when regenerating the trial.",
        )

        col_regen, col_approve = st.columns(2)
        with col_regen:
            if st.button("🔄 Regenerate Trial", key="regen_trial_btn"):
                try:
                    trial_prompt = image_prompts[trial_idx]["prompt"] if image_prompts else ""
                    if tweak_input:
                        trial_prompt = trial_prompt + " " + tweak_input
                    with st.spinner("Regenerating trial image for Line 1..."):
                        settings = Settings.from_env()
                        output_dir = Path("output/images")
                        output_dir.mkdir(parents=True, exist_ok=True)
                        out_path = output_dir / "scene_001_trial.png"

                        _generate_image_for_prompt(
                            trial_prompt, out_path, trial_idx + 1,
                        )
                        st.session_state.trial_image_path = str(out_path)
                        print(f"DEBUG: Trial image regenerated to {out_path}")
                except Exception as exc:
                    traceback.print_exc()
                    st.warning("⚠️ Image API is busy. Could not regenerate trial image.")

        with col_approve:
            approve_disabled = not bool(st.session_state.trial_image_path)
            if st.button(
                "✅ Looks Good — Generate All Images",
                key="approve_trial_btn",
                disabled=approve_disabled,
            ):
                try:
                    with st.spinner("Generating remaining images (Lines 2..N)..."):
                        settings = Settings.from_env()
                        output_dir = Path("output/images")
                        output_dir.mkdir(parents=True, exist_ok=True)

                        total_remaining = len(script_lines) - 1
                        prog = st.progress(0, text=f"Generating image 1/{total_remaining}...")
                        status = st.empty()

                        for i in range(1, len(script_lines)):
                            out_path = output_dir / f"scene_{i + 1:03d}.png"
                            scene_prompt = image_prompts[i]["prompt"] if i < len(image_prompts) else ""
                            if not scene_prompt:
                                st.error(f"No pre-built prompt for scene {i + 1}. Build prompts first.")
                                break

                            prog.progress(
                                (i - 1) / total_remaining,
                                text=f"Generating image {i}/{total_remaining} (attempt 1/3)...",
                            )
                            status.caption(f"Scene {i + 1}: {scene_prompt[:100]}...")

                            _generate_image_for_prompt(
                                scene_prompt, out_path, i + 1,
                            )
                            st.session_state.generated_images[i] = str(out_path)
                            print(f"DEBUG: Generated image {i + 1} -> {out_path}")

                            prog.progress(
                                i / total_remaining,
                                text=f"Generated image {i}/{total_remaining}",
                            )

                            # Rate-limit reset: sleep 30s after every 5 successful images.
                            if i % 5 == 0 and i < len(script_lines) - 1:
                                status.caption("⏳ Rate-limit reset — sleeping 30s before next batch...")
                                print("DEBUG: Sleeping 30s for rate-limit reset after 5 images...")
                                time.sleep(30)

                        st.session_state.images_approved = True
                        st.session_state.image_files = build_image_files()
                        prog.progress(1.0, text=f"All {total_remaining} images generated!")
                        status.success("✅ All remaining images generated!")
                except Exception as exc:
                    traceback.print_exc()
                    st.warning("⚠️ Image API is busy. Could not generate all images.")

    st.divider()

    # ---- Step 3: Stage B — Generate All Images from Prepared Prompts ----
    if prompts_built and image_prompts and not approved:
        st.markdown("#### 🎨 Generate All Images from Prompts")
        st.caption("Generates every scene using the prepared prompts from Stage A. Shows a progress bar as each image is created.")

        if st.button("🎨 Generate All Images from Prompts", key="generate_all_from_prompts_btn"):
            try:
                settings = Settings.from_env()
                output_dir = Path("output/images")
                output_dir.mkdir(parents=True, exist_ok=True)

                total = len(image_prompts)
                progress_bar = st.progress(0, text=f"Generating image 1/{total}...")
                status_text = st.empty()
                latest_preview = st.empty()

                with st.spinner("Generating images..."):
                    for i, entry in enumerate(image_prompts):
                        scene_num = entry["scene_num"]
                        prompt = entry["prompt"]
                        out_path = output_dir / f"scene_{scene_num:03d}.png"

                        progress_bar.progress(
                            i / total,
                            text=f"Generating image {i + 1}/{total}...",
                        )
                        status_text.caption(f"Scene {scene_num}: {prompt[:100]}...")

                        try:
                            _generate_image_for_prompt(
                                prompt, out_path, scene_num,
                            )
                        except Exception as exc:
                            traceback.print_exc()
                            _write_fallback_placeholder(out_path, scene_num)

                        if i == trial_idx:
                            st.session_state.trial_image_path = str(out_path)
                        else:
                            st.session_state.generated_images[i] = str(out_path)

                        st.session_state.image_files = build_image_files()

                        # Live preview of the just-generated image.
                        latest_preview.image(
                            out_path,
                            caption=f"Just generated: Scene {scene_num}",
                            width=200,
                        )

                        progress_bar.progress(
                            (i + 1) / total,
                            text=f"Generated image {i + 1}/{total}",
                        )

                        # Rate-limit reset: sleep 30s after every 5 successful images.
                        if (i + 1) % 5 == 0 and (i + 1) < total:
                            status_text.caption("⏳ Rate-limit reset — sleeping 30s before next batch...")
                            print("DEBUG: Sleeping 30s for rate-limit reset after 5 images...")
                            time.sleep(30)

                    st.session_state.images_approved = True
                    st.session_state.image_files = build_image_files()
                    progress_bar.progress(1.0, text=f"All {total} images generated!")
                    status_text.success("✅ All images generated!")

            except Exception as exc:
                traceback.print_exc()
                st.warning("⚠️ Image API is busy. Could not generate all images.")

    st.divider()

    # ---- Step 4: All generated → show grid with per-line regenerate ----
    if st.session_state.images_approved:
        st.markdown("### 🖼️ Image Grid (all scenes)")

        image_files = build_image_files()
        for idx in range(len(script_lines)):
            img_path = image_files[idx]
            scene_desc = (
                script_lines[idx].get("scene_description", "")
                if idx < len(script_lines)
                else ""
            )

            if img_path is None:
                continue

            st.markdown(f"**Scene {idx + 1}**")
            st.image(
                img_path,
                width="stretch",
                caption=f"Scene {idx + 1}",
            )
            if scene_desc:
                st.caption(scene_desc)

            regen_key = f"regen_img_{idx}"
            if st.button("🔄 Regenerate this", key=regen_key):
                try:
                    with st.spinner(f"Regenerating image {idx + 1}..."):
                        settings = Settings.from_env()
                        output_dir = Path("output/images")
                        output_dir.mkdir(parents=True, exist_ok=True)
                        out_path = output_dir / f"scene_{idx + 1:03d}.png"

                        # Use pre-built prompt for regeneration.
                        regen_prompt = image_prompts[idx]["prompt"] if idx < len(image_prompts) else ""
                        _generate_image_for_prompt(
                            regen_prompt, out_path, idx + 1,
                        )

                        if idx == trial_idx:
                            st.session_state.trial_image_path = str(out_path)
                        else:
                            st.session_state.generated_images[idx] = str(out_path)

                        st.session_state.image_files = build_image_files()

                    st.success(f"✅ Scene {idx + 1} regenerated!")
                    st.rerun()
                except Exception as exc:
                    traceback.print_exc()
                    try:
                        fallback_path = Path("output/images") / f"scene_{idx + 1:03d}.png"
                        _write_fallback_placeholder(fallback_path, idx + 1)
                        if idx == trial_idx:
                            st.session_state.trial_image_path = str(fallback_path)
                        else:
                            st.session_state.generated_images[idx] = str(fallback_path)
                        st.session_state.image_files = build_image_files()
                        st.rerun()
                    except Exception:
                        pass
                    st.warning(f"⚠️ Image API is busy. Using generated placeholder for this scene. ({str(exc)})")
            st.divider()

# ---------------------------------------------------------------------------
# Section 5 — Video / Final Assembly
# ---------------------------------------------------------------------------
st.header("🎬 Section 5 — Video / Final Assembly")

if not script_lines:
    st.info("⬆️ Complete Section 2 first — generate a script before assembling video.")
elif not st.session_state.voice_files and not st.session_state.image_files:
    st.info("⬆️ Complete Sections 3 and 4 first — generate voices and images before video assembly.")
else:
    st.info(
        f"Assembling video for article: **{selected_article.title}** — "
        f"{selected_article.source}  |  {len(script_lines)} scenes"
    )
    st.write("Coming in next phase...")
    if st.session_state.video_path:
        st.video(str(st.session_state.video_path))
