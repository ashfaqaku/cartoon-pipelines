"""Configuration loader for the news-cartoon pipeline.

Reads environment variables from a ``.env`` file (via python-dotenv) and
exposes typed, validated settings used by every pipeline step.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

try:
    from dotenv import load_dotenv
except ImportError as exc:  # pragma: no cover - dependency error
    raise ImportError(
        "python-dotenv is required. Install it with: pip install python-dotenv"
    ) from exc

# Load .env from the project root (parent of the news_cartoon package).
load_dotenv()


def _getenv(key: str, default: str | None = None) -> str | None:
    """Read an env var, returning ``default`` when missing or empty."""
    value = os.getenv(key)
    return value if value not in (None, "") else default


def _require(key: str) -> str:
    """Read a required env var or raise a clear error."""
    value = _getenv(key)
    if value is None:
        raise RuntimeError(
            f"Missing required environment variable: {key}. "
            f"Copy .env.example to .env and fill it in."
        )
    return value


@dataclass(frozen=True)
class Settings:
    """All pipeline configuration."""

    # --- NVIDIA API ---
    nvidia_api_key: str
    nvidia_base_url: str
    nvidia_chat_model: str
    nvidia_image_model: str

    # --- Hugging Face API ---
    hf_api_key: str | None

    # --- News ---
    topic: str
    country: str
    limit: int

    # --- Voices (edge-tts) ---
    voice_chacha: str
    voice_chintu: str

    # --- Video ---
    video_width: int
    video_height: int
    video_fps: int

    # --- Background music ---
    background_music: str | None
    bgm_volume: float

    @classmethod
    def from_env(cls) -> "Settings":
        """Build settings from environment variables with sensible defaults."""
        return cls(
            nvidia_api_key=_require("NVIDIA_API_KEY"),
            nvidia_base_url=_getenv("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1"),
            nvidia_chat_model=_getenv("NVIDIA_CHAT_MODEL", "nvidia/nemotron-3.5-bolt-e4b"),
            nvidia_image_model=_getenv("NVIDIA_IMAGE_MODEL", ""),
            hf_api_key=_getenv("HUGGINGFACE_API_KEY"),
            topic=_getenv("NEWS_TOPIC", "technology"),
            country=_getenv("NEWS_COUNTRY", "in"),
            limit=int(_getenv("NEWS_LIMIT", "3") or 3),
            voice_chacha=_getenv("VOICE_CHAKHA", "hi-IN-MadhurNeural"),
            voice_chintu=_getenv("VOICE_CHINTU", "hi-IN-SwaraNeural"),
            video_width=int(_getenv("VIDEO_WIDTH", "1080") or 1080),
            video_height=int(_getenv("VIDEO_HEIGHT", "1920") or 1920),
            video_fps=int(_getenv("VIDEO_FPS", "24") or 24),
            background_music=_getenv("BACKGROUND_MUSIC", None),
            bgm_volume=float(_getenv("BGM_VOLUME", "0.12") or 0.12),
        )


def load_settings() -> Settings:
    """Public entry point to load and validate settings."""
    return Settings.from_env()
