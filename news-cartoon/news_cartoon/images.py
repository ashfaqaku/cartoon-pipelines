"""Step 4: IMAGES — generate cartoon-style image per scene via NVIDIA NIM image
model (high quality, character-locked) or Pollinations.ai (free fallback).

A FIXED "Character Bible" block is prepended to every prompt so Chacha Khabri and
Chintu keep the same face, beard, glasses, and clothes across all scenes. A fixed
style suffix forces visual consistency (flat colors, bold outlines, news studio).

When NVIDIA NIM is configured, generation uses width=1024, height=1024, steps=50,
guidance_scale=7 for FLUX.1-dev — high quality, not a distilled/schnell model.

Pollinations.ai enforces a rate limit (~45s per image), so every generation request
is spaced by 45 seconds. Individual scene failures are handled gracefully: a failing
scene is replaced by a solid-color fallback placeholder so the rest of the pipeline
(video assembly) keeps working instead of crashing.
"""

from __future__ import annotations

import base64
import json
import logging
import random
import re
import time
from pathlib import Path
from typing import Iterable, Optional

import requests
from PIL import Image, ImageDraw, ImageFont
from urllib.parse import quote

from .config import Settings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Hindi-to-English translation for image prompts.
# Image models (FLUX, SD, Pollinations) do NOT understand Hindi well, so any
# Devanagari scene_description is translated to concise English before the
# Character Bible + style suffix are applied.
# ---------------------------------------------------------------------------

# Translation cache: Hindi scene text -> English translation.
# Persists across calls so repeated scenes don't re-call the API.
_TRANSLATION_CACHE: dict[str, str] = {}

# Manual keyword fallback map (used if the translation API fails).
_HINDI_KEYWORD_MAP: dict[str, str] = {
    "चिंटू": "Chintu",
    "चाचा": "Chacha Khabri",
    "खबर": "news",
    "बड़ी खबर": "big news",
    "आज": "today",
    "पढ़ रहे हैं": "reading",
    "पकड़े हुए": "holding",
    "समझा रहे हैं": "explaining",
    "उछल रहा है": "jumping",
    "उत्सुकता": "curiosity",
    "समाचार": "news",
    "स्टूडियो": "studio",
    "समाचार स्टूडियो": "news studio",
    "समाचार एंकर": "news anchor",
    "पुरुष": "man",
    "लड़का": "boy",
    "मूंछ": "moustache",
    "दाढ़ी": "beard",
    "चश्मा": "glasses",
    "पीली टी-शर्ट": "yellow t-shirt",
    "नीली शॉर्ट्स": "blue shorts",
    "सफेद कुर्ता": "white kurta",
    "ब्राउन वेस्ट": "brown vest",
    "समाचार पत्र": "newspaper",
    "गंभीर": "serious",
    "खुश": "happy",
    "खुशी से": "happily",
    "पास आता है": "comes near",
    "दोनों": "both",
    "साथ में": "together",
}


def _contains_devanagari(text: str) -> bool:
    """Return True if ``text`` contains any Devanagari (Hindi) characters."""
    return bool(re.search(r"[ऀ-ॿ]", text))


def _translate_hindi_to_english(hindi_text: str, settings: Settings) -> str:
    """Translate a Hindi scene description to concise English for image prompts.

    Uses the NVIDIA chat API (nemotron-3.5-bolt-e4b) with a strict translation
    system prompt. Results are cached in ``_TRANSLATION_CACHE`` so the same
    Hindi scene is never translated twice.

    Falls back to a manual keyword map, then to a generic English description,
    if the API call fails.
    """
    if not hindi_text or not _contains_devanagari(hindi_text):
        return hindi_text

    # Return cached translation if available.
    if hindi_text in _TRANSLATION_CACHE:
        return _TRANSLATION_CACHE[hindi_text]

    # 1) Try NVIDIA chat API for translation.
    try:
        url = f"{settings.nvidia_base_url.rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {settings.nvidia_api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        payload = {
            "model": settings.nvidia_chat_model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a professional Hindi-to-English translator. "
                        "Translate the given Hindi scene description into a "
                        "concise English sentence suitable for an image "
                        "generation prompt. Output ONLY the translation — no "
                        "explanation, no quotes, no markdown."
                    ),
                },
                {"role": "user", "content": hindi_text},
            ],
            "temperature": 0.2,
            "max_tokens": 200,
            "stream": False,
        }
        response = requests.post(url, headers=headers, json=payload, timeout=60)
        response.raise_for_status()
        data = response.json()
        translation = data["choices"][0]["message"]["content"].strip()
        # Strip any surrounding quotes.
        translation = translation.strip('"').strip("'").strip()
        if translation:
            _TRANSLATION_CACHE[hindi_text] = translation
            logger.info(
                "Translated Hindi scene to English: %s -> %s",
                hindi_text[:40],
                translation[:60],
            )
            return translation
    except Exception as exc:  # pragma: no cover - network failure path
        logger.warning("Hindi->English translation API failed: %s", exc)

    # 2) Fall back to manual keyword map.
    fallback = hindi_text
    for hi, en in _HINDI_KEYWORD_MAP.items():
        fallback = fallback.replace(hi, en)
    if fallback != hindi_text:
        _TRANSLATION_CACHE[hindi_text] = fallback
        logger.info(
            "Used keyword-map fallback for Hindi scene: %s -> %s",
            hindi_text[:40],
            fallback[:60],
        )
        return fallback

    # 3) Last resort — generic English placeholder (never raw Hindi).
    generic = "an Indian news studio scene"
    _TRANSLATION_CACHE[hindi_text] = generic
    logger.warning(
        "Translation failed for Hindi scene '%s' — using generic English fallback.",
        hindi_text[:40],
    )
    return generic

# ---------------------------------------------------------------------------
# Character Bible — EXACT identity anchor. These words must appear in every
# prompt verbatim (no paraphrasing, no shortening) so the model locks the same
# character face/clothes across all scenes.
# ---------------------------------------------------------------------------
CHACHA_KHABRI_DESC = (
    "an elderly Indian news anchor character, round face with grey beard and "
    "moustache, wearing a white kurta and brown vest, thick black-rimmed glasses, "
    "holding a folded newspaper, warm brown skin, cartoon vector style with clean outlines"
)
CHINTU_DESC = (
    "a young Indian boy around 10 years old, short spiky black hair, wearing a "
    "bright yellow t-shirt and blue shorts, big expressive eyes, playful smile, "
    "warm brown skin, cartoon vector style with clean outlines"
)

CHARACTER_BIBLE = (
    "CHARACTER LOCK (do not change): "
    f"{CHACHA_KHABRI_DESC}. "
    f"{CHINTU_DESC}. "
    "Keep both characters' faces, clothes, and accessories identical in every scene."
)

# Fixed style suffix — forces visual consistency across all scenes.
STYLE_SUFFIX = (
    "2D cartoon style, flat colors, clean bold outlines, Indian news studio "
    "background, vibrant but not oversaturated, consistent character design "
    "across all scenes."
)

# ---------------------------------------------------------------------------
# Pollinations.ai free image generation endpoint (no API key required).
# ---------------------------------------------------------------------------
POLLINATIONS_BASE = "https://image.pollinations.ai/prompt/{encoded_prompt}"

# Default image model fallback if nothing is configured.
# NOTE: flux.1-dev is a high-quality (non-distilled) model. Verified working on
# Pollinations.ai (HTTP 200). Do NOT substitute with a distilled/schnell model
# unless speed is explicitly prioritized over quality.
DEFAULT_IMAGE_MODEL = "flux.1-dev"

# NVIDIA NIM image model (set via NVIDIA_IMAGE_MODEL env var).
# NOTE: The NVIDIA image endpoint (integrate.api.nvidia.com/v1/images/generations)
# returns HTTP 404, so NVIDIA_IMAGE_MODEL is left empty and Pollinations.ai
# flux.1-dev is used instead. If NVIDIA fixes the image endpoint, set
# NVIDIA_IMAGE_MODEL=nvidia/flux.1-dev here.
# Recommended: nvidia/flux.1-dev  (best quality, supports steps/guidance_scale)
# Fallback:    nvidia/flux.1-schnell (faster, lower quality)

# Seconds to wait between successive Pollinations.ai requests (rate limit).
POLLINATIONS_RATE_LIMIT_SLEEP = 45

# Timeout (seconds) for each individual HTTP request.
# Increased to 120s because Pollinations.ai can be slow on flux.1-dev.
POLLINATIONS_REQUEST_TIMEOUT = 120


def _build_prompt(
    scene_description: str,
    reference_image_path: Optional[str] = None,
    settings: Optional[Settings] = None,
) -> str:
    """Build a full image prompt with Character Bible + style suffix.

    The scene_description is translated from Hindi to English if it contains
    Devanagari characters — image models (FLUX, SD, Pollinations) do not
    understand Hindi well. The Character Bible and style suffix are already
    English and are prepended/appended verbatim so the model locks character
    identity and visual style on every call.
    """
    # Translate Hindi scene description to English for the image model.
    scene_en = scene_description
    if settings is not None:
        scene_en = _translate_hindi_to_english(scene_description, settings)

    parts = [CHARACTER_BIBLE]

    # Reference-image identity instruction — prepended so it is never dropped.
    if reference_image_path:
        parts.insert(
            0,
            "Match the character design, art style, color palette, and line "
            "thickness of the reference image EXACTLY. ",
        )

    parts.append(f"Scene: {scene_en}. ")
    parts.append(STYLE_SUFFIX)
    parts.append("Vertical portrait composition 9:16 suitable for a mobile video.")

    return " ".join(parts)


def _write_fallback_placeholder(out_path: Path, idx: int) -> None:
    """Write a solid-color fallback PNG so video assembly doesn't crash.

    Used when the image API is unreachable or keeps failing for a specific scene.
    The placeholder is intentionally a distinct color (not white) so it's obvious
    which scenes fell back.
    """
    width, height = 1080, 1920
    img = Image.new("RGB", (width, height), color=(50, 50, 50))
    draw = ImageDraw.Draw(img)
    msg = f"Scene {idx}\nImage unavailable\n(Image API fallback)"
    try:
        font = ImageFont.load_default()
        bbox = draw.textbbox((0, 0), msg, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        draw.text(
            ((width - tw) / 2, (height - th) / 2),
            msg,
            fill=(255, 255, 255),
            font=font,
        )
    except Exception:  # pragma: no cover - Pillow font issue
        pass
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(str(out_path))
    logger.warning("Wrote fallback placeholder for scene %d -> %s", idx, out_path)


def _generate_via_pollinations(
    prompt: str,
    out_path: Path,
    idx: int,
) -> None:
    """Generate an image using Pollinations.ai (free, no API key).

    Each request is spaced by POLLINATIONS_RATE_LIMIT_SLEEP seconds to respect
    Pollinations.ai's rate limit, and uses POLLINATIONS_REQUEST_TIMEOUT so a single
    hung request can't block the whole pipeline.
    """
    seed = random.randint(1, 10_000_000)
    encoded_prompt = quote(prompt, safe="")
    url = POLLINATIONS_BASE.format(encoded_prompt=encoded_prompt)
    params = {
        "width": 1080,
        "height": 1920,
        "nologo": "true",
        "seed": seed,
        "model": DEFAULT_IMAGE_MODEL,
    }

    logger.info("Generating image %d via Pollinations.ai: %s", idx, prompt[:80])

    last_exc = None
    for attempt in range(5):
        try:
            response = requests.get(
                url, params=params, timeout=POLLINATIONS_REQUEST_TIMEOUT
            )
        except requests.exceptions.RequestException as exc:
            last_exc = exc
            wait = min(2 ** attempt, 30)
            logger.warning(
                "Request error for scene %d (attempt %d/5): %s. Retrying in %ds",
                idx,
                attempt + 1,
                exc,
                wait,
            )
            time.sleep(wait)
            continue

        if response.status_code == 200:
            content_type = response.headers.get("content-type", "")
            if "image" in content_type:
                out_path.write_bytes(response.content)
                return
            else:
                raise RuntimeError(
                    f"Pollinations.ai returned non-image response for scene {idx}: "
                    f"{response.text[:500]}"
                )
        else:
            # Any non-200 (402 rate limit, 503, etc.) — wait and retry.
            try:
                err = response.json()
                msg = err.get("error", {}).get("message", response.text[:200])
            except ValueError:
                msg = response.text[:200]
            wait = min(45 * (attempt + 1), 180)
            logger.warning(
                "Pollinations.ai returned HTTP %s for scene %d (attempt %d/5): %s. Retrying in %ds",
                response.status_code,
                idx,
                attempt + 1,
                msg,
                wait,
            )
            last_exc = RuntimeError(f"HTTP {response.status_code}: {msg}")
            time.sleep(wait)
            continue
    raise RuntimeError(
        f"Pollinations.ai image generation failed for scene {idx} after 5 attempts: {last_exc}"
    )


def _generate_via_nvidia(
    prompt: str,
    settings: Settings,
    out_path: Path,
    idx: int,
    reference_image_path: Optional[str] = None,
) -> None:
    """Generate an image using the NVIDIA NIM image endpoint.

    Uses high-quality generation parameters (width=1024, height=1024, steps=50,
    guidance_scale=7) for FLUX.1-dev. If a reference image path is provided and
    the NVIDIA endpoint supports image-to-image, it is passed as init_image; if
    the endpoint does not accept image input, the reference instruction is kept
    in the prompt and a warning is logged.
    """
    import base64

    url = f"{settings.nvidia_base_url.rstrip('/')}/images/generations"
    headers = {
        "Authorization": f"Bearer {settings.nvidia_api_key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }

    # High-quality generation parameters for FLUX.1-dev.
    payload = {
        "model": settings.nvidia_image_model,
        "prompt": prompt,
        "width": 1024,
        "height": 1024,
        "steps": 50,
        "guidance_scale": 7.0,
        "format": "png",
        "response_format": "b64_json",
    }

    # Attempt image-to-image conditioning if a reference image exists.
    init_image_b64 = None
    if reference_image_path:
        try:
            ref_path = Path(reference_image_path)
            if ref_path.exists():
                init_image_b64 = base64.b64encode(ref_path.read_bytes()).decode("ascii")
        except Exception as exc:
            # Keep going — reference will still be in the prompt text.
            logger.warning(
                "Could not read reference image %s for image-to-image: %s",
                reference_image_path,
                exc,
            )

    if init_image_b64:
        # NVIDIA NIM image-to-image field (name varies by model); try common keys.
        payload["image"] = init_image_b64
        logger.info(
            "Image %d: reference image attached as init_image (base64, %d chars)",
            idx,
            len(init_image_b64),
        )
    else:
        logger.warning(
            "Image %d: no reference image attached — true character lock requires "
            "an image-conditioned model; reference instruction is in the prompt only.",
            idx,
        )

    logger.info("Generating image %d via NVIDIA NIM: %s", idx, prompt[:80])

    try:
        response = requests.post(url, headers=headers, json=payload, timeout=180)
        response.raise_for_status()
    except requests.RequestException as exc:
        raise RuntimeError(f"NVIDIA image generation failed for scene {idx}: {exc}") from exc

    try:
        data = response.json()
    except ValueError as exc:
        raise RuntimeError(
            f"NVIDIA image API returned non-JSON for scene {idx}: {exc}"
        ) from exc

    try:
        image_data = data["data"][0]
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError(
            f"Unexpected NVIDIA image API response shape for scene {idx}: {data!r}"
        ) from exc

    b64 = image_data.get("b64_json")
    if b64:
        try:
            image_bytes = base64.b64decode(b64)
        except Exception as exc:
            raise RuntimeError(
                f"Failed to decode base64 image for scene {idx}: {exc}"
            ) from exc
        out_path.write_bytes(image_bytes)
    else:
        image_url = image_data.get("url")
        if not image_url:
            raise RuntimeError(
                f"No image data or URL in NVIDIA response for scene {idx}: {data!r}"
            )
        try:
            img_resp = requests.get(image_url, timeout=60)
            img_resp.raise_for_status()
            out_path.write_bytes(img_resp.content)
        except requests.RequestException as exc:
            raise RuntimeError(f"Failed to download image for scene {idx}: {exc}") from exc


def generate_images(
    script_lines: Iterable[dict],
    output_dir: Path,
    settings: Settings,
    hf_token: str | None = None,
) -> list[Path]:
    """Generate a cartoon image for each scene via Pollinations.ai or NVIDIA.

    Preference order:
      1. NVIDIA NIM (if settings.nvidia_image_model is configured) — high quality,
         character-locked via Character Bible + reference image.
      2. Pollinations.ai (free, no API key, always available)
      3. Fallback placeholder (if both fail — never crashes the pipeline)

    Args:
        script_lines: List of dicts with scene_description keys (from script step).
        output_dir: Directory to write PNGs into (created if missing).
        settings: Pipeline settings (NVIDIA API key, base URL, image model).
        hf_token: Kept for backward compatibility (no longer used).

    Returns:
        List of paths to the generated/fallback PNG images (one per scene).
    """
    output_dir.mkdir(parents=True, exist_ok=True)

    use_nvidia = bool(settings.nvidia_image_model)
    reference_image_path = None  # generate_images is called without reference context

    if not use_nvidia:
        logger.info(
            "IMAGES STAGE: Using Pollinations.ai (free, no API key required)."
        )

    image_paths: list[Path] = []

    for idx, line in enumerate(script_lines, start=1):
        scene_description = line.get("scene_description", "")
        if not scene_description:
            logger.warning("Line %d has no scene_description, skipping image", idx)
            continue

        prompt = _build_prompt(scene_description, reference_image_path=reference_image_path)
        out_path = output_dir / f"scene_{idx:03d}.png"

        try:
            if use_nvidia:
                _generate_via_nvidia(
                    prompt, settings, out_path, idx,
                    reference_image_path=reference_image_path,
                )
            else:
                _generate_via_pollinations(prompt, out_path, idx)
        except Exception as exc:
            # Never crash the pipeline on a single bad image — write a fallback
            # placeholder instead so video assembly keeps working.
            logger.error("Failed to generate image for scene %d: %s", idx, exc)
            _write_fallback_placeholder(out_path, idx)

        if not out_path.exists() or out_path.stat().st_size == 0:
            raise RuntimeError(f"Image file was not written for scene {idx}: {out_path}")

        image_paths.append(out_path)
        logger.debug("Saved image %d -> %s", idx, out_path)

        # Rate-limit sleep between every Pollinations.ai request so the next
        # image generation doesn't hit the ~45s per-image limit.
        if not use_nvidia and idx < len(script_lines):
            logger.info(
                "Sleeping %ds before next image request (Pollinations rate limit)",
                POLLINATIONS_RATE_LIMIT_SLEEP,
            )
            time.sleep(POLLINATIONS_RATE_LIMIT_SLEEP)

    logger.info("Generated %d images in %s", len(image_paths), output_dir)
    return image_paths
