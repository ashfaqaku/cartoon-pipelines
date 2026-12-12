"""Test IMAGES stage: generate 2 images for first 2 scenes from script.json."""
import json
import sys
from pathlib import Path

import requests

from news_cartoon.config import Settings

settings = Settings.from_env()
print("Image model:", repr(settings.nvidia_image_model))

if not settings.nvidia_image_model:
    print("IMAGES STAGE: SKIPPED — no image generation model configured (NVIDIA_IMAGE_MODEL is empty)")
    print("Root cause: /v1/models on this account has NO Flux/SDXL/image model.")
    print("Available models are only chat/VLM/reasoning models.")
    sys.exit(0)

# Load script.json
script_path = Path("output/script.json")
if not script_path.exists():
    print("FAIL: output/script.json not found. Run script stage first.")
    sys.exit(1)
script = json.loads(script_path.read_text(encoding="utf-8"))
lines = script["lines"][:2]  # first 2 scenes

url = f"{settings.nvidia_base_url.rstrip('/')}/images/generations"
headers = {
    "Authorization": f"Bearer {settings.nvidia_api_key}",
    "Content-Type": "application/json",
    "Accept": "application/json",
}

output_dir = Path("output/images")
output_dir.mkdir(parents=True, exist_ok=True)

image_paths = []
for idx, line in enumerate(lines, start=1):
    scene_description = line.get("scene_description", "")
    if not scene_description:
        print(f"Line {idx} has no scene_description, skipping")
        continue

    prompt = (
        f"2D flat cartoon animation style, bold clean outlines, bright vibrant colors, "
        f"Chacha Khabri: an elderly wise South Asian man, wearing a traditional white kurta, "
        f"a black waistcoat, round spectacles, white beard, holding a newspaper, kind serious expression. "
        f"Chintu: a young playful South Asian boy, wearing a colorful t-shirt and shorts, "
        f"mischievous grin, holding a cricket bat. "
        f"Both characters appear together in every scene, consistent character design, "
        f"simple clean cartoon background, high quality, 4k. "
        f"Scene: {scene_description}. Vertical portrait composition 9:16 suitable for a mobile video."
    )
    payload = {
        "model": settings.nvidia_image_model,
        "prompt": prompt,
        "width": 1080,
        "height": 1920,
        "format": "png",
        "response_format": "b64_json",
    }
    out_path = output_dir / f"scene_{idx:03d}.png"
    print(f"Generating image {idx}: {scene_description[:60]}...")

    try:
        response = requests.post(url, headers=headers, json=payload, timeout=180)
        response.raise_for_status()
    except requests.RequestException as exc:
        print(f"FAIL: NVIDIA image API error for scene {idx}: {exc}")
        if hasattr(exc, "response") and exc.response is not None:
            print(f"  Response body: {exc.response.text[:500]}")
        sys.exit(1)

    try:
        data = response.json()
    except ValueError as exc:
        print(f"FAIL: Non-JSON response for scene {idx}: {exc}")
        sys.exit(1)

    try:
        image_data = data["data"][0]
    except (KeyError, IndexError, TypeError) as exc:
        print(f"FAIL: Unexpected response shape for scene {idx}: {data!r}")
        sys.exit(1)

    b64 = image_data.get("b64_json")
    if b64:
        import base64
        image_bytes = base64.b64decode(b64)
        out_path.write_bytes(image_bytes)
    else:
        image_url = image_data.get("url")
        if not image_url:
            print(f"FAIL: No image data or URL for scene {idx}: {data!r}")
            sys.exit(1)
        img_resp = requests.get(image_url, timeout=60)
        img_resp.raise_for_status()
        out_path.write_bytes(img_resp.content)

    if not out_path.exists() or out_path.stat().st_size == 0:
        print(f"FAIL: Image file not written for scene {idx}: {out_path}")
        sys.exit(1)

    image_paths.append(out_path)
    print(f"  Saved: {out_path} ({out_path.stat().st_size} bytes)")

print(f"\nGenerated {len(image_paths)} images")
print("IMAGES STAGE: PASS")
