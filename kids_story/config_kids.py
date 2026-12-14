"""Kids Story Studio — constants and configuration.

Independent of news_cartoon/. All paths resolved from this file's location.
"""

from pathlib import Path

# ---------------------------------------------------------------------------
# Base directories
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent

DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output"
OUTPUT_IMAGES = OUTPUT_DIR / "images"
OUTPUT_VOICES = OUTPUT_DIR / "voices"
OUTPUT_MUSIC = OUTPUT_DIR / "music"
OUTPUT_FINAL = OUTPUT_DIR / "final"
AUDIO_COMBINED = OUTPUT_FINAL / "audio_combined.m4a"
FINAL_16X9 = OUTPUT_FINAL / "final_16x9.mp4"
FINAL_9X16 = OUTPUT_FINAL / "final_9x16.mp4"
PAGES_DIR = BASE_DIR / "pages"

DATA_PLAN = DATA_DIR / "plan.json"

# ---------------------------------------------------------------------------
# Character Bible (English — prepended to every image prompt)
# ---------------------------------------------------------------------------
CHARACTER_BIBLE_ROBOT = (
    "a small friendly blue-helmet robot with antenna and backpack, "
    "big round expressive eyes, cute cartoon style, clean bold outlines, flat colors"
)

CHARACTER_BIBLE_SITARA = (
    "a tiny glowing cute yellow star with big expressive eyes, "
    "soft warm glow, cartoon style, clean bold outlines, flat colors"
)

STYLE_SUFFIX = (
    "2D cartoon style, flat colors, clean bold outlines, "
    "vibrant but not oversaturated, consistent character design across all scenes"
)

# ---------------------------------------------------------------------------
# Timing rules (seconds)
# ---------------------------------------------------------------------------
DEFAULT_SCENE_DURATION = 7.0
VOICE_DELAY = 0.4          # voiceover starts 0.4s after scene start
SCENE_TAIL = 0.7           # scene changes 0.7s after voice ends
CROSSFADE = 0.5            # cross-dissolve between scenes
MUSIC_VOLUME = 0.25        # 25% under voiceover
MUSIC_FADE_OUT = 3.0       # 3s fade-out at end

# ---------------------------------------------------------------------------
# Aspect ratios: (width, height)
# ---------------------------------------------------------------------------
ASPECT_RATIOS = {
    "16:9": (1920, 1080),
    "9:16": (1080, 1920),
}

# Default story defaults
DEFAULT_STORY_TITLE = "Chhota Robot aur Khoya Hua Sitara"
DEFAULT_NUM_SCENES = 6
MIN_NUM_SCENES = 3
MAX_NUM_SCENES = 10
