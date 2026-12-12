"""Kids Story Studio — image generation helper.

Uses Pollinations.ai flux.1-dev. Independent of news_cartoon/.
"""

import time
from pathlib import Path
from urllib.parse import quote

import requests
from PIL import Image

# ---------------------------------------------------------------------------
# Pollinations.ai endpoint (flux.1-dev)
# ---------------------------------------------------------------------------
POLLINATIONS_BASE = "https://image.pollinations.ai/prompt/{encoded}?model=flux.1-dev&width=1024&height=1024&nologo=true"

# Retry backoff (seconds) for HTTP 429 / connection errors
RETRY_BACKOFF = [5, 10, 20]
MAX_RETRIES = 3

# Placeholder solid gray (1080x1920 vertical)
PLACEHOLDER_SIZE = (1080, 1920)
PLACEHOLDER_COLOR = (50, 50, 50)

REQUEST_TIMEOUT = 120


def build_full_prompt(scene_image_prompt: str, ref_image_path: str | None = None) -> str:
    """Build the final prompt sent to the image model.

    The scene_image_prompt from plan.json already has the Character Bible +
    style suffix baked in (Section 2A). Here we only prepend the optional
    reference-image hint. We do NOT double-prepend the Character Bible.
    """
    prompt = scene_image_prompt
    if ref_image_path:
        hint = (
            "Match the visual style, color palette and character design of the reference image EXACTLY. "
        )
        prompt = hint + prompt
    return prompt


def _write_placeholder(out_path: Path) -> None:
    """Write a solid gray placeholder so the pipeline never crashes."""
    img = Image.new("RGB", PLACEHOLDER_SIZE, color=PLACEHOLDER_COLOR)
    img.save(str(out_path))


def generate_image(
    prompt: str,
    out_path: Path,
    ref_image_path: str | None = None,
) -> bool:
    """Generate one image via Pollinations.ai flux.1-dev.

    Returns True on success, False on final failure (placeholder written).
    Retries on HTTP 429 or connection errors with backoff.
    """
    full_prompt = build_full_prompt(prompt, ref_image_path)
    encoded = quote(full_prompt, safe="")
    url = POLLINATIONS_BASE.format(encoded=encoded)

    out_path.parent.mkdir(parents=True, exist_ok=True)

    last_error = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = requests.get(url, timeout=REQUEST_TIMEOUT)
            if resp.status_code == 200 and resp.content:
                out_path.write_bytes(resp.content)
                return True
            if resp.status_code == 429:
                last_error = f"HTTP 429 rate-limited"
            else:
                last_error = f"HTTP {resp.status_code}"
        except requests.exceptions.RequestException as exc:  # noqa: BLE001
            last_error = f"connection error: {exc}"

        if attempt < MAX_RETRIES:
            backoff = RETRY_BACKOFF[attempt - 1] if attempt - 1 < len(RETRY_BACKOFF) else RETRY_BACKOFF[-1]
            print(f"  Waiting {backoff}s before retry {attempt + 1}/{MAX_RETRIES} ({last_error})...")
            time.sleep(backoff)

    # Final failure — write placeholder so pipeline doesn't crash
    print(f"  Image generation failed after {MAX_RETRIES} attempts ({last_error}); writing placeholder.")
    _write_placeholder(out_path)
    return False
