"""Test IMAGES stage via Hugging Face Inference API."""
import json
import sys
from pathlib import Path

from news_cartoon.config import Settings
from news_cartoon.images import generate_images

settings = Settings.from_env()
print("NVIDIA_IMAGE_MODEL:", repr(settings.nvidia_image_model))
print("HUGGINGFACE_API_KEY:", "***" if settings.hf_api_key else "None")

# Load script.json
script_path = Path("output/script.json")
if not script_path.exists():
    print("FAIL: output/script.json not found")
    sys.exit(1)
script = json.loads(script_path.read_text(encoding="utf-8"))
lines = script["lines"][:2]  # first 2 scenes

out_dir = Path("output/images_hf")
try:
    image_paths = generate_images(lines[:2], out_dir, settings, hf_token=settings.hf_api_key)
    print(f"Generated {len(image_paths)} images")
    for p in image_paths:
        print(f"  {p} ({p.stat().st_size} bytes)")
    print("IMAGES STAGE: PASS")
except RuntimeError as exc:
    print(f"IMAGES STAGE: FAIL — {exc}")
    sys.exit(1)
