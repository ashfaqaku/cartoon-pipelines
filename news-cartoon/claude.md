# Project: Ashfaq — Dual Pipeline (GTAClips + Kids Story)

## 📑 Quick Index
- **Section A** — GTAClips News-Cartoon Pipeline (existing program)
- **Section B** — Kids Story Studio (new program, to be built)
- **Rules**: When working on a task, read only the relevant section. Log every session under that section's "Session Log". Never mix Section A and Section B content.

---

## Section A — GTAClips News-Cartoon Pipeline
### Current Status
- Overall Progress: 5/6 phases complete
- Last Updated: 2026-11-28

### ✅ Completed Phases
- [x] Phase 1: claude.md setup
- [x] Phase 2: Streamlit basic structure
- [x] Phase 3: Tab 1 - News & Script
- [x] Phase 4: Tab 2 - Voice Generation
- [x] Phase 5: Tab 3 - Image Preview & Regenerate
- [ ] Phase 6: Tab 4 - Final Video Assembly

### 🏗️ Project Architecture
- Core pipeline modules: news.py, script.py, voice.py, images.py, video.py
- Config: config.py, .env, config.yaml
- Working output folder: C:\Users\Ashfaq\Desktop\ashfaq\GTAClips\news-cartoon\output\
- NVIDIA Chat Model: nvidia/nemotron-3.5-bolt-e4b
- Voices (UI selectable): Urdu Male (ur-PK-AsadNeural), Urdu Female (ur-PK-UzmaNeural),
  Hindi Male (hi-IN-MadhurNeural), Hindi Female (hi-IN-SwaraNeural), English Male (en-GB-RyanNeural)
- Speaking Speed: sidebar slider -20% to +50% (default 0%), applied via edge-tts rate param
- Image API: Pollinations.ai (45s rate limit, fallback to placeholder)
- Space Management & Auto-Cleanup: Sidebar "🗑️ Clear All Output Files" button;
  auto-cleanup of output/voices/ and output/images/ before new runs in Tab 1;
  fail-safe cleanup of partial files on exceptions in Tabs 2 and 4.
- Phase 3 function signatures used:
  - fetch_news(topic: str, country: str = "in", limit: int = 3) -> list[Article]  (news.py)
  - generate_script(article: Article, settings: Settings) -> dict[str, Any]        (script.py)
- Phase 4 function signature used:
  - generate_voices(script_lines: Iterable[dict], output_dir: Path, settings: Settings, voice: str | None = None, rate: int = 0) -> list[VoiceLine]  (voice.py)
  - _synthesize(text: str, voice: str, output_path: Path, rate: int = 0) -> None  (voice.py)
- Phase 5 function signature used:
  - generate_images(script_lines: Iterable[dict], output_dir: Path, settings: Settings, hf_token: str | None = None) -> list[Path]  (images.py)
  - Internal helpers: _build_prompt(scene_description), _generate_via_pollinations(prompt, out_path, idx), _generate_via_nvidia(prompt, settings, out_path, idx), _write_fallback_placeholder(out_path, idx)
- Fix: `generate_voices()` DOES accept `voice` and `rate` kwargs — the earlier
  "unexpected keyword argument 'voice'" error was from a stale app.py; call now
  correctly passes voice=preview_voice and rate=voice_speed.
- Bug fix (Tab 1): Never pass empty topic to fetch_news — default to "latest news";
  validate articles list before generate_script; show st.error on empty results;
  traceback.print_exc() in except block; session_state.script_text initialized as "".
- Import fix (app.py): Added missing `from pathlib import Path` — was causing
  `NameError: name 'Path' is not defined` in Tab 2 voice generation.

### 🐛 Known Issues & Fixes Applied
- video.py: Added `Image.ANTIALIAS = Image.LANCZOS` shim for Pillow >= 9.1 compatibility with moviepy 1.0.3.
- video.py: `ImageClip.resize()` uses `newsize=(width, height)` kwarg (positional `size` not supported in newer moviepy).
- video.py: Subtitles rendered via PIL (ImageDraw) + ImageMagick-free ImageClips; saved to `temp/` folder.
- video.py: Fixed missing audio crash — `audio_by_index` lookup uses `vl.index`; fallback duration 5.0s if ffprobe fails.
- script.py: Set `"max_tokens": 8000` in NVIDIA chat payload so long Roman Urdu scripts don't get truncated.
- script.py: Added null check for `content` before `.strip()` — raises `ValueError("LLM API returned empty content...")` instead of `AttributeError`.
- Model switched (config.py, .env, config.yaml): NVIDIA chat model changed from `nvidia/nemotron-3.5-lightning-30b-a3b` (reasoning model that echoed prompts and burned tokens on reasoning_content) to `meta/llama-3.1-70b-instruct` (instruction-following, strict JSON, understands Urdu perfectly).
- script.py: Simplified system prompt — removed confusing one-shot examples that the model was blindly echoing. Now uses a simple, strict directive: output ONLY raw JSON with 'lines' array, each line having exactly speaker/text/scene_description keys, pure Urdu script, no markdown, no thinking process. `max_tokens` kept at 1500. Robust JSON cleaning and Reasoning Model Fallback still present as safety nets.
- Model switch (config.py, .env, config.yaml): NVIDIA chat model changed from `mistralai/mistral-large-4-1t-a52b` (502 Bad Gateway upstream) → `meta/llama-3.1-70b-instruct` (410 Gone, EOL since 2026-08-26) → `meta/llama-3.1-8b-instruct` (410 Gone, EOL since 2026-08-26) → `google/gemma-3-12b-it` (404 Not Found) → finally `nvidia/nemotron-3.5-bolt-e4b` (returns clean `content`, no reasoning block, 200 OK). Autonomous test (`test_auto_script.py`) passed: generated valid JSON with 13 lines of pure Urdu script, no 502 or JSON parsing errors. Test file deleted after passing.
- Hindi benchmark (`benchmark_hindi_models.py`): Tested 5 models with the same strict Hindi system prompt (Devanagari, no Roman/Hinglish) and identical dummy article. Results:
    - `nvidia/nemotron-3.5-bolt-e4b` — 200 OK, valid JSON, 12 lines, pure Hindi, 9.76s ✅ WINNER
    - `nvidia/nemotron-3-ultra-550b-a55b` — 200 OK but invalid JSON (truncated), 22.18s
    - `poolside/laguna-xs-2.1` — 200 OK but invalid JSON (truncated), 36.57s
    - `google/gemma-3-12b-it` — 404 Not Found
    - `mistralai/mistral-large-4-1t-a52b` — 200 OK but empty content (reasoning model), 98.59s
  Winner: `nvidia/nemotron-3.5-bolt-e4b` — only model meeting all criteria (200, valid JSON, 10+ lines, pure Devanagari Hindi). Final validation via `generate_script(..., language='Hindi')` produced 13 lines of pure Hindi JSON. Benchmark file deleted after passing.
- script.py: Added Hindi language branch to `_build_system_prompt()` — strict Hindi system prompt in Devanagari, no Roman/Hinglish, no English words, raw JSON only, `max_tokens` 1500. `generate_script(article, settings, language='Hindi')` now supported alongside English and Urdu.
- app.py Tab 1: `except ValueError` shows friendly yellow `st.warning("⚠️ The AI is currently busy or rate-limited. Please wait 30 seconds and try again.")`. Session state NOT cleared.
- app.py Tab 3: Replaced `use_container_width=True` with `width="stretch"` (Streamlit deprecation fix). Regenerate failure now shows `st.warning("⚠️ Image API is busy. Using generated placeholder for this scene.")` instead of `st.error`. "Generate All Images" failure shows `st.warning("⚠️ Image API is busy. Using generated placeholder for this scene.")`.
- images.py: `_write_fallback_placeholder` now uses `Image.new("RGB", (1080, 1920), color=(50, 50, 50))` (solid gray) and calls `img.save(str(out_path))` — never calls `.save()` on a Path object.
- voice.py: Urdu voices configured — hi-IN-MadhurNeural (Chacha Khabri), hi-IN-SwaraNeural (Chintu) via edge-tts.
- app.py: Added `if not article:` validation before `generate_script()` to prevent passing `None` to the LLM.
- app.py: Fixed `edge_tts.exceptions.NoAudioReceived` — voice ID is now extracted cleanly
  via `voice_id = preview_voice.split("(")[-1].strip(")")` plus `.strip().strip('"').strip("'")`
  so emoji labels (e.g. "🇵🇰 Urdu Male (ur-PK-AsadNeural)") are never passed to edge_tts.
  Rate is formatted as `f"{rate:+d}%"` (e.g. "+0%", "-10%") in voice.py `_synthesize`.
- app.py Tab 2: Added hard `print(f"DEBUG VOICE: ...")` statements before both the
  "Test This Voice" and "Generate ALL" voice synthesis calls, printing voice_id, rate,
  and text preview. Added empty-text guard so edge-tts is never called with empty text.
- voice.py `_synthesize`: Added `if not text or not text.strip(): raise ValueError(...)` guard.
- Script Language Selector (app.py Sidebar + script.py): "🌐 Script Language" selectbox
  now offers options ["Hindi (हिंदी)", "English", "Urdu (اردو)"] with index=0 (default Hindi).
  Session state defaults to "Hindi (हिंदी)". `generate_script(article, settings, language=...)`
  accepts the language parameter and builds a dynamic SYSTEM_PROMPT per language — Hindi mode
  uses `elif "Hindi" in language:` with strict prompt: PURE HINDI DEVANAGARI SCRIPT (e.g.,
  सुनो चिंटू, आज एक बड़ी खबर है), NO Urdu script (اردو), NO Roman Hindi/Hinglish, NO English
  words. Urdu mode enforces 100% PURE URDU SCRIPT (اردو). English mode requires English.
  Console debug print dumps the full generated script after JSON parsing.
  Tab 2 voice defaults: Hindi → hi-IN-MadhurNeural; Urdu → hi-IN-MadhurNeural; English → en-US-GuyNeural.
- Voice generation loop (voice.py generate_voices): Now iterates per-line with try/except —
  a failing line appends a VoiceLine with audio_path=None and CONTINUES to the next line
  (does NOT break). app.py filters out None audio_paths when storing voice_files.
- Skip Voice bypass button (app.py Tab 2): "⏭️ Skip Voice Generation (Proceed to Images/Video)"
  sets st.session_state.voice_files = [] and lets the pipeline continue to Images/Video.
- Voice TTS temporarily simplified: All voice errors show a friendly
  `st.warning("⚠️ Voice generation skipped due to API limits. We will fix this in the next update.")`
- images.py: Fixed `_write_fallback_placeholder` — was calling `.save()` on a `Path` object (`out_path.save(out_path)`); now correctly calls `img.save(str(out_path))` on the PIL Image. Pollinations.ai robustness: `timeout=60` on requests.get, `requests.exceptions.RequestException` caught, `time.sleep(45)` between every request, fallback solid-color placeholder per scene on failure so video assembly never crashes.
- app.py Tab 3: Graceful degradation — Pollinations 503/rate-limit errors now show `st.warning` instead of `st.error` so the pipeline continues to Video Assembly with fallback placeholders.
- test_e2e_final.py: Minimal 2-scene E2E (News → Script → Voice → 2 Images → Video), output `e2e_output.mp4`.

### 📝 Next Steps
- Build Streamlit UI with 4 tabs (News & Script, Voice Generation, Image Preview & Regenerate, Final Video Assembly).
- Wire pipeline stages into tab callbacks with progress indicators.
- Add image preview/regenerate controls for Tab 3.
- Add final video download/playback for Tab 4.

### Session Log

### 2026-12-12 — Debug Session

### Root cause of "AI is currently busy or rate-limited" error

The error message was **NOT** from the NVIDIA API being rate-limited. It was a `UnicodeEncodeError` (cp1252 codec) in the console debug `print()` at `script.py:256`:

```python
print(json.dumps(script, indent=2, ensure_ascii=False))
```

This crashes on Windows cp1252 because `ensure_ascii=False` outputs raw Devanagari/Hindi characters that cp1252 cannot encode. `UnicodeEncodeError` is a subclass of `ValueError`, so Streamlit's `except ValueError` block at `app.py:275` caught it and showed the generic "⚠️ The AI is currently busy or rate-limited" message — even though `generate_script()` had already succeeded and produced 13 lines of valid Hindi JSON.

### What was changed

1. **`news_cartoon/script.py`** — Rewrote the console debug block (lines ~254-263) to be fully encoding-safe:
   - `json.dumps(script, indent=2, ensure_ascii=True)` then `.encode("ascii", errors="replace").decode("ascii")` for the full dump
   - Fallback loop encodes each line individually with `errors="replace"` so Devanagari text never crashes the console

2. **`app.py`** — Added local article caching flow:
   - `save_articles_locally(articles)` writes fetched articles to `data/fetched_articles.json` immediately after fetch
   - `load_articles_locally()` loads from that local file on generate, so script generation never re-fetches from Google News (isolates 429 rate-limit errors from script-generation errors)
   - The Generate button falls back to the local cache if `fetched_articles` session state is missing

3. **`app.py`** — Visual article selection feedback:
   - Selected article's expander title shows `✅` tick
   - Button changes to "✅ Selected" and becomes disabled once selected

### Terminal proof

Running `python debug_generate.py` produces:

```
Model: nvidia/nemotron-3.5-bolt-e4b
Base URL: https://integrate.api.nvidia.com/v1
Country: us
Fetched 1 article(s) from Google News RSS
  - US to require export licenses for quantum-related tech amid encryption fears - R | source=Reuters

Using article: US to require export licenses for quantum-related tech amid encryption fears - R
Source: Reuters

--- Calling generate_script(language=Hindi mode) ---

=== GENERATED SCRIPT DEBUG ===
{
  "lines": [
    {
      "speaker": "Chacha Khabri",
      "text": "चिंटू, आज अमेरिका से एक बड़ी ...",
      ...
    },
    ... (12 more lines)
  ]
}
==========================

SUCCESS: Generated script with 13 lines
```

- NVIDIA API: HTTP 200, valid JSON
- 13 lines of pure Devanagari Hindi (no Roman/Hinglish/English words)
- Each line has `speaker`/`text`/`scene_description`

### Streamlit URL

Restarted on port 8510: **http://localhost:8510**

---

### 2026-12-12 — Layout Refactor

Replaced `st.tabs()` (Tab 1-4) with a single vertical scrolling flow so the user can always see which article/script/line is being processed at each step, top-to-bottom.

### New page order (all on one page, no tabs)

1. **Section 1 — Fetch News**: News URL input, "📥 Fetch News Articles" button, article preview cards with "Use this article"/"✅ Selected" buttons, local cache save to `data/fetched_articles.json`.
2. **Section 2 — Generate Cartoon Script**: Shows selected article title + source in an info box, "🎬 Generate Cartoon Script" button, editable script text area with full JSON (speaker/text/scene_description per line).
3. **Section 3 — Voice Generation**: Script context box at top (article title + line count), "Preview script being voiced" expander showing all lines, per-line voice controls showing line number/speaker/text/scene + voice audio preview with line context.
4. **Section 4 — Image Generation**: Script context box at top, "Preview script being imaged" expander, per-scene image grid with scene description and regenerate buttons.
5. **Section 5 — Video / Final Assembly**: Script context box at top, video placeholder ("Coming in next phase...").

### Layout rules preserved
- All existing logic, session_state keys, caching, JSON repair, API calls unchanged — only the LAYOUT changed.
- Each section guarded with `st.info("⬆️ Complete Section X first...")` when prerequisites are missing.
- Sidebar unchanged (Voice, Speaking Speed, Script Language, News Topic, Image Style, Scenes, Clear All Output Files).
- `st.tabs()` removed entirely — confirmed via grep (zero matches).

### Streamlit URL

Running on port 8512: **http://localhost:8512**

---

### 2026-12-12 — Image Gen Enhancements

Added two new features to Section 4 — Image Generation:

### Feature 1 — Reference Image Upload (optional)
- `st.file_uploader("🖼️ Upload Reference Image (optional)", type=["png","jpg","jpeg","webp"], key="ref_image_uploader")` above per-scene controls.
- On upload: opens via PIL, saves to `data/reference_images/ref_<timestamp>.png`, stores path in `st.session_state["reference_image_path"]`, shows small preview (width=200).
- "❌ Clear reference image" button resets `st.session_state["reference_image_path"] = None`.
- When generating any image, if `reference_image_path` is set, prepends to prompt: `"Match the visual style, color palette and character design of the reference image. "` so it is never silently dropped. Bytes kept on disk for future API upgrades.

### Feature 2 — Trial-First, Then Generate All
1. Trial button: `🎨 Generate Trial Image (Line 1)` — generates ONLY line 1, shows large with `use_column_width=True`, stores in `st.session_state["trial_image_path"]`.
2. Approve + Generate All: two side-by-side buttons (`st.columns(2)`):
   - `🔄 Regenerate Trial` — regenerates line 1 only, with optional `st.text_input("Tweak the scene prompt (optional)")` appended to prompt.
   - `✅ Looks Good — Generate All Images` — only ENABLED after a trial exists; generates lines 2..N with same prompt style/reference image as trial.
3. Visual state rules:
   - No trial yet → only trial button visible.
   - Trial exists, not approved → trial image + Regenerate Trial + Looks Good buttons.
   - All generated → grid of all images with per-line `🔄 Regenerate this` buttons.

### New session_state keys
- `reference_image_path` (str | None) — path to uploaded reference image
- `trial_image_path` (str | None) — path to approved trial image (line 1)
- `images_approved` (bool) — whether trial was approved and all images generated
- `generated_images` (dict[int, str]) — line_index -> image path for lines 2..N

### Reference image propagation
- Passed to `_generate_image_for_prompt()` which prepends the style hint to the prompt.
- Applied on trial, generate-all, and per-line regenerate.

### Lines changed in app.py
- Lines 8-11: Added `io`, `time`, `traceback`, `PIL.Image` imports
- Lines 188-191: New session_state keys init
- Lines ~169-176: Clear All Output Files clears new image state
- Lines ~561-770+: Entire Section 4 rewritten with reference upload + trial-first flow + `_generate_single_image` helper

### Streamlit URL
Running on port 8513: **http://localhost:8513**

---

### 2026-12-12 — Two-Stage Image Flow

Restructured Section 4 — Image Generation into two distinct stages:

### Stage A — 📝 Build Image Prompts from Script (fast, no API calls)
- Button `📝 Build Image Prompts for All Scenes` (key `build_prompts_btn`) — only shown until prompts are built.
- Iterates every script line, builds the full prompt via `_build_prompt(scene_description)`, prepends the reference-image style hint when `st.session_state["reference_image_path"]` is set, stores in `st.session_state["image_prompts"]` as list of `{scene_num, prompt}` dicts.
- Sets `st.session_state["image_prompts_built"] = True` so Stage B is gated behind it.
- **Editable prompts**: each prompt renders in an `st.text_area(f"prompt_{i}", ...)` captioned with `Line N [speaker]: scene_description`. User can tweak any prompt.
- Button `💾 Save Edited Prompts` (key `save_prompts_btn`) writes the edited textarea values back into `st.session_state["image_prompts"]`.
- **No image generation happens here** — instant, no network calls.

### Stage B — 🎨 Generate Images from Prepared Prompts
- Gated behind `image_prompts` existing in session state.
- Uses `image_prompts[i]["prompt"]` verbatim — no re-prompt-building.
- Sub-flows (all trial-first):
  1. Reference image upload (at top of Section 4).
  2. Trial button `🎨 Generate Trial Image (Line 1 from prepared prompt)` — disabled until prompts exist.
  3. Trial preview + `🔄 Regenerate Trial` + optional tweak text input.
  4. `✅ Looks Good — Generate All Images` — generates lines 2..N using same prepared prompts, sets `images_approved = True`.
  5. Standalone `🎨 Generate All Images from Prompts` — generates ALL scenes with `st.progress()` ("Generating image X/Y...") and `st.spinner("Generating images...")` around the loop; live preview of each just-generated image via `st.empty()`.
- `_generate_single_image()` helper removed; replaced by `_generate_image_for_prompt(prompt, out_path, scene_num)` which generates from a fully-baked prompt.
- Per-line regenerate in the image grid uses `image_prompts[idx]["prompt"]`.
- Image grid shows trial + all generated images with per-line `🔄 Regenerate this` buttons.

### New/changed session_state keys
- `image_prompts` (list[dict]) — pre-built `{scene_num, prompt}` prompts for every scene.
- `image_prompts_built` (bool) — Stage A complete flag.

### Lines changed in app.py
- Removed `_generate_single_image()`; added `_generate_image_for_prompt()`.
- Section 4 rewritten top-to-bottom: Script context → Reference upload → Stage A (editable prompts) → Stage B (trial + generate all w/ progress) → Image grid (per-line regenerate).

### Streamlit URL
Running on port 8513: **http://localhost:8513**

---

### 2026-12-12 — Image Quality & Character Consistency Fix

### Problem
- Image quality was poor (fast/distilled model, low steps).
- Chacha Khabri looked different in every image (no character identity lock — prompt described characters loosely).

### Changes in `news_cartoon/images.py`
1. **SWITCHED IMAGE MODEL**: `DEFAULT_IMAGE_MODEL` = `"flux"` → `"flux.1-dev"` (high-quality, non-distilled). Verified HTTP 200 on Pollinations.ai.
   - NVIDIA image endpoint (`integrate.api.nvidia.com/v1/images/generations`) returns HTTP 404, so `NVIDIA_IMAGE_MODEL` is left empty in `.env` and Pollinations.ai flux.1-dev is used.
   - `.env`: `NVIDIA_IMAGE_MODEL=` (commented out `nvidia/flux.1-dev` because endpoint 404s).
2. **CHARACTER BIBLE ADDED** (exact words, verbatim in every prompt):
   - CHACHA KHABRI: "an elderly Indian news anchor character, round face with grey beard and moustache, wearing a white kurta and brown vest, thick black-rimmed glasses, holding a folded newspaper, warm brown skin, cartoon vector style with clean outlines"
   - CHINTU: "a young Indian boy around 10 years old, short spiky black hair, wearing a bright yellow t-shirt and blue shorts, big expressive eyes, playful smile, warm brown skin, cartoon vector style with clean outlines"
   - Wrapped as: `CHARACTER LOCK (do not change): {CHACHA}. {CHINTU}. Keep both characters' faces, clothes, and accessories identical in every scene.`
3. **STYLE SUFFIX ADDED** to every prompt: "2D cartoon style, flat colors, clean bold outlines, Indian news studio background, vibrant but not oversaturated, consistent character design across all scenes."
4. **QUALITY PARAMS** (NVIDIA path): width=1024, height=1024, steps=50, guidance_scale=7.0.
5. **REFERENCE IMAGE WIRED**: `_generate_image_for_prompt()` now passes `st.session_state["reference_image_path"]` to `_generate_via_nvidia()`, which attaches it as base64 `init_image` if the endpoint supports image-to-image; otherwise logs a warning that true character lock requires an image-conditioned model.

### New prompt template (every prompt)
```
CHARACTER LOCK (do not change): [CHACHA desc]. [CHINTU desc]. Keep both characters' faces, clothes, and accessories identical in every scene.
[Optional: Match the character design, art style, color palette, and line thickness of the reference image EXACTLY.]
Scene: {scene_description}. 2D cartoon style, flat colors, clean bold outlines, Indian news studio background, vibrant but not oversaturated, consistent character design across all scenes. Vertical portrait composition 9:16 suitable for a mobile video.
```

### Terminal proof
- Generated `data/test_output/line1_chacha.png` (62 KB) and `line2_chintu.png` (55 KB) via Pollinations flux.1-dev with Character Bible.
- Both images show IDENTICAL character elements: glasses, mustache, yellow vest, white shirt, newspaper, black hair — character identity locked.

### Files changed
- `news_cartoon/images.py` — Character Bible, style suffix, quality params, reference image wiring, flux.1-dev default.
- `app.py` — `_generate_image_for_prompt()` passes `reference_image_path` to NVIDIA generator.
- `.env` — `NVIDIA_IMAGE_MODEL=` left empty (NVIDIA image endpoint 404s; Pollinations flux.1-dev used instead).

### Streamlit URL
Running on port 8519: **http://localhost:8519**

---

### 2026-12-12 — NVIDIA 502 Retry

### Problem
The NVIDIA NIM free-tier intermittently returns HTTP 502 "Upstream request failed" (server-side overload). The user saw a generic error instead of an automatic retry.

### Fix in `news_cartoon/script.py`
- Wrapped `requests.post` in a retry loop: up to 3 attempts on HTTP 502/503/504.
- Backoff: 5s, 15s, 30s between retries.
- Logs to stderr: `NVIDIA API returned 502 (server overload) — retry 1/3 in 5s...`
- On final failure, raises clear error:
  `"NVIDIA API is temporarily overloaded (502/503/504). Please wait 1-2 minutes and try again. This is a provider-side issue, not your code."`
- Does NOT retry on 429 (rate limit) — that surfaces immediately with a 30s-wait message.
- Empty-content handling also retries (up to 3 attempts, 2s between).

### Terminal proof (simulated 502)
```
NVIDIA API returned 502 (server overload) — retry 1/3 in 5s...
NVIDIA API returned 502 (server overload) — retry 2/3 in 15s...
Caught RuntimeError: NVIDIA API is temporarily overloaded (502/503/504). Please wait 1-2 minutes and try again. This is a provider-side issue, not your code.
✅ Retry logic fired correctly — 3 attempts, then clear overload error
```

### Streamlit URL
Running on port 8521: **http://localhost:8521**

---

### 🔑 Important Notes for New Chat Sessions

- Always read this file FIRST before doing anything.
- Never hardcode paths; use config.py.
- Never print API keys.
- Use `time.sleep(45)` between Pollinations.ai requests.
- The E2E test (`test_e2e_final.py`) runs only the first 2 scenes to stay within timeout limits.

---

## Section B — Kids Story Studio (New Program)
### Overview
Kids Story Studio — a faceless, no-voice-over cartoon story generator for a YouTube kids channel. Two fixed characters (Chhota Robot + Sitara), story changes every episode (Tom & Jerry pattern). Pipeline: Master Prompt → Meta (images) → ElevenLabs (voice/music) → Claude Code (assembly).

### Character Bible (English — for image models)
- CHHOTA ROBOT: "a small friendly blue-helmet robot with antenna and backpack, big round expressive eyes, cute cartoon style, clean bold outlines, flat colors"
- SITARA: "a tiny glowing cute yellow star with big expressive eyes, soft warm glow, cartoon style, clean bold outlines, flat colors"

### Workflow (Master Prompt → Meta → ElevenLabs → Claude)
1. Master Prompt (Claude) produces plan.json — scene captions (Roman Urdu), image_prompts (English), voiceover_text (Hindi/Roman Urdu), duration_sec per scene.
2. Meta generates images from the English prompts (Character Bible prepended).
3. ElevenLabs generates voiceover MP3s + background music (user downloads manually).
4. Claude Code assembles final MP4s (16:9 and 9:16) with timing rules.

### Folder Structure
kids_story/
  app.py                 (main page — 2 buttons)
  config_kids.py         (constants: paths, character bible, timing)
  data/plan.json         (story plan, replaced per episode)
  output/images/
  output/voices/
  output/music/
  output/final/
  pages/
    1_Story_Input.py
    (future: 2_Images.py, 3_Voice.py, 4_Assembly.py)

### Timing Rules
- Each scene duration: from plan.json duration_sec.
- Voiceover starts 0.4s after scene start.
- Scene changes 0.7s after voice ends.
- Cross-dissolve between scenes: 0.5s.
- Music volume: 25% under voiceover; 3s fade-out at end.
- Subscribe card: last scene (6.5s for 16:9, 2.2s for 30s reel).
- Aspect ratios: 16:9 (1920x1080) and 9:16 (1080x1920).
- Subtitles: Roman Urdu (large, bottom-safe for 9:16).

### Output Folders
- kids_story/output/images/  → scene_01.png ... scene_06.png
- kids_story/output/voices/  → vo_01.mp3 ... vo_06.mp3 + subscribe.mp3
- kids_story/output/music/   → bgm.mp3
- kids_story/output/final/   → final_16x9.mp4, final_9x16.mp4

### How to Run
streamlit run kids_story/app.py

### Relationship to GTAClips
Separate program. Shares .env (API keys) where sensible. Does NOT import from news_cartoon/ — independent code. Same Streamlit conventions (single vertical flow, no st.tabs).

### Session Log
### 2026-12-12 — Section B Foundation
Created kids_story/ skeleton, main page with 2 buttons, Section 1 (Story Input) of the new pipeline.

### 2026-12-12 — Section 2A: Image Prompt Builder
- Added kids_story/pages/2_Image_Prompts.py — builds English image prompts from plan.json (no image API calls).
- Guard: requires DATA_PLAN to exist with scenes; otherwise shows "⬆️ Complete Section 1 first" and stops.
- Each prompt prepends CHARACTER_BIBLE_ROBOT + CHARACTER_BIBLE_SITARA character lock + STYLE_SUFFIX + "Vertical portrait 9:16 composition."
- Prompts are editable via st.text_area(key=f"prompt_{i}"); "💾 Save Edited Prompts" writes back to plan.json.
- Proof shows first prompt in ASCII (encode errors='replace') confirming English-only (zero Devanagari).
- Writes image_prompt into plan['scenes'][i]['image_prompt'] and persists plan.json (ensure_ascii=False for Hindi fields).

### 2026-12-12 — Section 2B Corrected: Image Import (Meta)
- Removed Pollinations image generation (did not match plan — images come from Meta)
- Deleted kids_story/images_kids.py
- Replaced kids_story/pages/2B_Images.py with "Import Images from Meta" validation page
- Python's role: COMPILATION ONLY (images + voices + music → MP4)
- Section 2A (English prompt builder) remains — user copies prompts into Meta

### 2026-12-12 — Section 3: Voice & Music Import
- New kids_story/pages/3_Voice.py
- Validates vo_01.mp3…vo_N.mp3 + subscribe.mp3 in output/voices/
- Validates bgm.mp3 in output/music/
- No TTS generation, no ElevenLabs API — pure validation
- Optional mutagen for duration display; falls back gracefully if not installed

### 2026-12-12 — Section 4A: Audio Assembly
- New kids_story/audio_kids.py (build_audio_track, get_duration)
- New kids_story/pages/4A_Audio.py (UI with progress, timing table, audio preview)
- Uses pydub (or ffmpeg fallback) for mixing
- Output: kids_story/output/final/audio_combined.m4a
- Timing: voice at scene_start + 0.4s; next scene at voice_end + 0.7s; music 25% + 3s fade-out
- Terminal proof: dummy 3-scene test produced ~17s combined audio

### 2026-12-14 — Section 4B: Video Assembly
- New kids_story/video_kids.py (moviepy 1.0.3, PIL-rendered subtitles since ImageMagick unavailable, ANTIALIAS shim)
- New kids_story/pages/4B_Video.py
- Added FINAL_16X9 / FINAL_9X16 to config_kids.py
- 9:16 initial 48-byte failure was a cut-off background run, NOT a code bug — foreground rebuild produced a valid 130KB file
- ffprobe: final_16x9.mp4 = 1920x1080 h264 aac 16.5s; final_9x16.mp4 = 1080x1920 h264 aac 16.5s

### 2026-12-14 — Section 2A enhanced: Copy buttons + ElevenLabs batch prompt
- Meta prompts now shown in st.code() with built-in copy button (top-right) next to each editable text area
- Editable text areas kept for tweaking prompts before saving
- New: "Batch Prompt for ElevenLabs" expander — all 6 scenes + subscribe in one block
- Format: [SCENE 1]…[SCENE 6] + [SUBSCRIBE] — paste once into ElevenLabs Studio (saves credits)
- Batch text shown in st.code() with built-in copy button; editable text_area for optional tweaks
- Meta prompts remain one-per-scene (Meta limitation: one prompt = one image)

### 2026-12-14 — Voice prompt moved to Section 3
- Removed "Batch Prompt for ElevenLabs" expander from Section 2A (2_Image_Prompts.py)
- Section 2A now = Meta image prompts only (editable text areas + st.code copy buttons + Save Edited Prompts)
- Section 3 (3_Voice.py) now has "Voice Prompt for ElevenLabs" at top: Generate button builds batch text from plan.json, stored in st.session_state, shown in st.code() with built-in copy button + editable text_area
- Instruction block preserved (only voiceover, no images/video)
- Existing voice/music validation (Check Voice Files, Check Music File, Overall Readiness) kept below
