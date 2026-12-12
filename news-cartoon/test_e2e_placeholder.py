"""End-to-end test: News -> Script -> Voice -> Placeholder Images -> Video."""
import json
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from news_cartoon.config import Settings
from news_cartoon.video import assemble_video
from news_cartoon.voice import VoiceLine


def load_font(size: int):
    for path in (
        "arial.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/Arial.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/calibri.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


COLORS = ["#3498db", "#2ecc71", "#e74c3c", "#f39c12", "#9b59b6", "#1abc9c"]


def make_placeholder(scene_description: str, index: int, out_path: Path, size=(1080, 1920)):
    color = COLORS[(index - 1) % len(COLORS)]
    img = Image.new("RGB", size, color=color)
    draw = ImageDraw.Draw(img)
    font = load_font(60)
    text = f"Scene {index}\n{scene_description[:60]}"
    bbox = draw.textbbox((0, 0), text, font=font, stroke_width=2)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    x = (size[0] - tw) / 2
    y = (size[1] - th) / 2
    draw.text(
        (x, y), text, font=font, fill=(255, 255, 255),
        stroke_width=2, stroke_fill=(0, 0, 0),
    )
    img.save(out_path)
    print(f"Placeholder: {out_path} size={size} color={color}")


def ffprobe_duration(path: Path) -> float:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True, check=True,
    )
    return float(r.stdout.strip())


def main():
    # Load script.json
    script_path = Path("output/script.json")
    if not script_path.exists():
        print("FAIL: output/script.json not found")
        sys.exit(1)
    script = json.loads(script_path.read_text(encoding="utf-8"))
    lines = script["lines"]
    print(f"Script lines: {len(lines)}")

    # Voice files from earlier test
    v1 = Path("output/voices/line_001.mp3")
    v2 = Path("output/voices/line_002.mp3")
    if not v1.exists() or not v2.exists():
        print("FAIL: voice mp3s not found")
        sys.exit(1)

    voice_lines = [
        VoiceLine(index=1, speaker="Chacha Khabri",
                  text=lines[0]["text"], audio_path=v1),
        VoiceLine(index=2, speaker="Chintu",
                  text=lines[1]["text"], audio_path=v2),
    ]
    for vl in voice_lines:
        dur = ffprobe_duration(vl.audio_path)
        print(f"Voice {vl.index}: {vl.audio_path} duration={dur:.2f}s")

    # Placeholder images
    img_dir = Path("output/images")
    img_dir.mkdir(parents=True, exist_ok=True)
    image_paths = []
    for idx, line in enumerate(lines[:2], start=1):
        p = img_dir / f"scene_{idx:03d}.png"
        make_placeholder(line["scene_description"], idx, p)
        image_paths.append(p)

    # Assemble video
    settings = Settings.from_env()
    out_path = Path("output/e2e_output.mp4")
    assemble_video(lines[:2], voice_lines, image_paths, out_path, settings)
    print()
    print("VIDEO PATH:", out_path)
    print("EXISTS:", out_path.exists(), "SIZE:", out_path.stat().st_size if out_path.exists() else 0)

    # ffprobe verification
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(out_path)],
        capture_output=True, text=True, check=True,
    )
    import json as _json
    d = _json.loads(r.stdout)
    for s in d["streams"]:
        print(f"  Stream {s['index']}: {s['codec_type']} {s.get('codec_name')} "
              f"{s.get('width')}x{s.get('height')} {s.get('sample_rate','')} {s.get('channels','')}")
    # duration from format
    r2 = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(out_path)],
        capture_output=True, text=True, check=True,
    )
    print(f"  Duration: {r2.stdout.strip()}s")
    print("E2E TEST: PASS")


if __name__ == "__main__":
    main()
