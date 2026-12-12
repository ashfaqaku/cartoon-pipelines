"""Full end-to-end pipeline test: News -> Script -> Voice -> Images (Pollinations) -> Video."""
import json
import subprocess
import sys
from pathlib import Path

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
    print("=== SETTINGS ===")
    print(f"  Chat model: {settings.nvidia_chat_model}")
    print(f"  Image model: {settings.nvidia_image_model or '(Pollinations.ai)'}")
    print(f"  Voice Chacha: {settings.voice_chacha}")
    print(f"  Voice Chintu: {settings.voice_chintu}")
    print(f"  HF key present: {bool(settings.hf_api_key)}")
    print()

    # --- Stage 1: NEWS ---
    print("=== STAGE 1: NEWS ===")
    articles = fetch_news(topic="technology", country="us", limit=1)
    if not articles:
        print("FAIL: No articles fetched")
        sys.exit(1)
    print(f"Fetched {len(articles)} articles:")
    for a in articles:
        print(f"  - {a.title[:80]}")
    print()

    # --- Stage 2: SCRIPT ---
    print("=== STAGE 2: SCRIPT ===")
    all_lines = []
    processed = []
    for article in articles:
        try:
            script = generate_script(article, settings)
            lines = script.get("lines", [])
            print(f"  Article '{article.title[:60]}': {len(lines)} script lines")
            all_lines.extend(lines)
            processed.append(article)
        except Exception as exc:
            print(f"  Skipping article '{article.title[:60]}' due to script error: {exc}")
    if not all_lines:
        print("FAIL: No script lines generated")
        sys.exit(1)
    print(f"Total script lines: {len(all_lines)}")
    print()

    # --- Stage 3: VOICE ---
    print("=== STAGE 3: VOICE ===")
    voices_dir = Path("output/voices")
    voice_lines = generate_voices(all_lines, voices_dir, settings)
    if not voice_lines:
        print("FAIL: No voice files generated")
        sys.exit(1)
    print(f"Generated {len(voice_lines)} voice files:")
    for vl in voice_lines:
        dur = ffprobe_duration(vl.audio_path)
        print(f"  {vl.speaker:16s} | {vl.audio_path.name} | {dur:.2f}s")
    print()

    # --- Stage 4: IMAGES ---
    print("=== STAGE 4: IMAGES ===")
    images_dir = Path("output/images")
    image_paths = generate_images(all_lines, images_dir, settings, hf_token=settings.hf_api_key)
    if not image_paths:
        print("FAIL: No images generated")
        sys.exit(1)
    print(f"Generated {len(image_paths)} images:")
    from PIL import Image
    for p in image_paths:
        img = Image.open(p)
        print(f"  {p.name} | size={img.size}")
    print()

    # --- Stage 5: VIDEO ---
    print("=== STAGE 5: VIDEO ===")
    date_str = "20261126"
    topic_slug = "technology"
    final_name = f"{topic_slug}_{date_str}.mp4"
    final_path = Path("output") / final_name
    assemble_video(
        script_lines=all_lines,
        voice_lines=voice_lines,
        image_paths=image_paths,
        output_path=final_path,
        settings=settings,
    )
    print(f"VIDEO PATH: {final_path}")
    print(f"EXISTS: {final_path.exists()} SIZE: {final_path.stat().st_size if final_path.exists() else 0}")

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
