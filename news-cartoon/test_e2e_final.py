"""Final end-to-end test: News -> Script -> Voice -> 2 Pollinations Images -> Video."""
import json
import subprocess
import sys
from pathlib import Path

from PIL import Image

from news_cartoon.config import Settings
from news_cartoon.news import fetch_news
from news_cartoon.script import generate_script
from news_cartoon.voice import generate_voices, VoiceLine
from news_cartoon.images import generate_images
from news_cartoon.video import assemble_video


def ffprobe_duration(path: Path) -> float:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True, check=True,
    )
    return float(r.stdout.strip())


def main():
    settings = Settings.from_env()

    # --- Stage 1: NEWS ---
    print("=== STAGE 1: NEWS ===")
    articles = fetch_news(topic="technology", country="us", limit=1)
    if not articles:
        print("FAIL: No articles fetched")
        sys.exit(1)
    article = articles[0]
    print(f"  Article: {article.title[:80]}")
    print()

    # --- Stage 2: SCRIPT ---
    print("=== STAGE 2: SCRIPT ===")
    script = generate_script(article, settings)
    all_lines = script.get("lines", [])
    if not all_lines:
        print("FAIL: No script lines generated")
        sys.exit(1)
    print(f"  Script lines: {len(all_lines)}")
    print()

    # --- Stage 3: VOICE (first 2 scenes only) ---
    print("=== STAGE 3: VOICE ===")
    voices_dir = Path("output/voices")
    voice_lines = generate_voices(all_lines[:2], voices_dir, settings)
    if not voice_lines:
        print("FAIL: No voice files generated")
        sys.exit(1)
    print(f"  Generated {len(voice_lines)} voice files:")
    for vl in voice_lines[:5]:
        dur = ffprobe_duration(vl.audio_path)
        print(f"    {vl.speaker:16s} | {vl.audio_path.name} | {dur:.2f}s")
    print()

    # --- Stage 4: IMAGES (2 images via Pollinations.ai) ---
    print("=== STAGE 4: IMAGES ===")
    images_dir = Path("output/images")
    # Generate images for just first 2 scenes (video uses round-robin)
    image_paths = generate_images(all_lines[:2], images_dir, settings, hf_token=settings.hf_api_key)
    if not image_paths:
        print("FAIL: No images generated")
        sys.exit(1)
    print(f"  Generated {len(image_paths)} images:")
    for p in image_paths:
        img = Image.open(p)
        print(f"    {p.name} | size={img.size}")
    print()

    # --- Stage 5: VIDEO (first 2 scenes only) ---
    print("=== STAGE 5: VIDEO ===")
    from datetime import datetime
    date_str = datetime.now().strftime("%Y%m%d")
    topic_slug = "technology"
    final_name = "e2e_output.mp4"
    final_path = Path("output") / final_name
    assemble_video(
        script_lines=all_lines[:2],
        voice_lines=voice_lines,
        image_paths=image_paths,
        output_path=final_path,
        settings=settings,
    )
    print(f"  VIDEO PATH: {final_path}")
    print(f"  EXISTS: {final_path.exists()} SIZE: {final_path.stat().st_size if final_path.exists() else 0}")

    # ffprobe verification
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(final_path)],
        capture_output=True, text=True, check=True,
    )
    import json as _json
    d = _json.loads(r.stdout)
    for s in d["streams"]:
        print(f"  Stream {s['index']}: {s['codec_type']} {s.get('codec_name')} "
              f"{s.get('width')}x{s.get('height')} {s.get('sample_rate','')} {s.get('channels','')}")
    r2 = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(final_path)],
        capture_output=True, text=True, check=True,
    )
    print(f"  Duration: {r2.stdout.strip()}s")
    print()
    print("=== FULL PIPELINE: PASS ===")
    print(f"Final video: {final_path.resolve()}")


if __name__ == "__main__":
    main()
