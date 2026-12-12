"""Kids Story Studio — audio assembly module.

Builds a combined audio track (voices + background music) matching the
timing rules from claude.md Section B. Uses ffmpeg via subprocess
(pydub/mutagen are optional fallbacks).

Python's job: COMPILATION only — no TTS, no image generation, no API calls.
"""

import subprocess
import tempfile
from pathlib import Path

# Timing constants (mirror config_kids.py for clarity)
VOICE_DELAY = 0.4          # voiceover starts 0.4s after scene start
SCENE_TAIL = 0.7           # scene changes 0.7s after voice ends
MUSIC_VOLUME = 0.25        # music volume under voiceover
MUSIC_FADE_OUT = 3.0       # 3s fade-out at end


def get_duration(mp3_path):
    """Return audio duration in seconds using ffprobe.

    Falls back to 0.0 if ffprobe fails or file is missing.
    """
    path = Path(mp3_path)
    if not path.exists():
        return 0.0
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(path),
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        return float(result.stdout.strip())
    except (subprocess.CalledProcessError, ValueError):
        return 0.0


def _ffmpeg(cmd_parts, label="ffmpeg"):
    """Run an ffmpeg command, raising a clear error on failure."""
    cmd = ["ffmpeg", "-y", "-v", "error"] + cmd_parts
    try:
        subprocess.run(cmd, check=True, capture_output=True, text=True)
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(
            f"{label} failed (exit {exc.returncode}):\n"
            f"  cmd: {' '.join(cmd)}\n"
            f"  stderr: {(exc.stderr or '')[:500]}"
        ) from exc


def build_audio_track(plan, output_path, progress_callback=None):
    """Build a combined audio track from plan.json voices + music.

    Args:
        plan: dict loaded from kids_story/data/plan.json
        output_path: Path to write the combined m4a file
        progress_callback(scene_num, total_scenes, message) — optional

    Returns:
        dict with total_duration, scene_timings, subscribe_start
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    base_dir = Path(__file__).resolve().parent  # kids_story/
    voices_dir = base_dir / "output" / "voices"
    music_dir = base_dir / "output" / "music"

    scenes = plan.get("scenes", [])
    num_scenes = len(scenes)

    # ---- Measure durations ----
    voice_durations = {}
    for i, scene in enumerate(scenes):
        scene_no = i + 1
        voice_path = voices_dir / f"vo_{scene_no:02d}.mp3"
        voice_durations[scene_no] = get_duration(voice_path)

    subscribe_path = voices_dir / "subscribe.mp3"
    subscribe_duration = get_duration(subscribe_path)

    bgm_path = music_dir / "bgm.mp3"
    bgm_duration = get_duration(bgm_path)

    # ---- Compute scene timings ----
    scene_timings = []
    current_time = 0.0
    for i, scene in enumerate(scenes):
        scene_no = i + 1
        voice_duration = voice_durations.get(scene_no, 0.0)
        plan_duration = float(scene.get("duration_sec", 7.0))

        # Scene duration = max(plan duration, voice + delay + tail)
        scene_duration = max(plan_duration, voice_duration + VOICE_DELAY + SCENE_TAIL)
        voice_start = current_time + VOICE_DELAY
        voice_end = voice_start + voice_duration
        next_scene = current_time + scene_duration

        scene_timings.append({
            "scene": scene_no,
            "start": round(current_time, 3),
            "voice_start": round(voice_start, 3),
            "voice_end": round(voice_end, 3),
            "next_scene": round(next_scene, 3),
        })

        if progress_callback:
            progress_callback(scene_no, num_scenes, f"Processing scene {scene_no}")

        current_time = next_scene

    subscribe_start = current_time
    total_duration = current_time + subscribe_duration

    # ---- Build with ffmpeg ----
    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)

        # Step 1: Delay each voice to its scene start + VOICE_DELAY (output WAV)
        delayed_voices = []
        for i, scene in enumerate(scenes):
            scene_no = i + 1
            voice_path = voices_dir / f"vo_{scene_no:02d}.mp3"
            voice_start = scene_timings[i]["voice_start"]
            delay_ms = int(round(voice_start * 1000))
            delayed_path = tmpdir / f"delayed_voice_{scene_no}.wav"

            _ffmpeg(
                ["-i", str(voice_path), "-af", f"aresample=44100,adelay={delay_ms}:all=1", str(delayed_path)],
                label=f"delay voice {scene_no}",
            )
            delayed_voices.append(str(delayed_path))

        # Step 2: Delay subscribe to after last scene
        subscribe_delayed = tmpdir / "delayed_subscribe.wav"
        sub_delay_ms = int(round(subscribe_start * 1000))
        _ffmpeg(
            ["-i", str(subscribe_path), "-af", f"aresample=44100,adelay={sub_delay_ms}:all=1", str(subscribe_delayed)],
            label="delay subscribe",
        )

        # Step 3: Mix all delayed voices + subscribe into one WAV track
        voices_mixed = tmpdir / "voices_mixed.wav"
        inputs = []
        for dv in delayed_voices:
            inputs.extend(["-i", dv])
        inputs.extend(["-i", str(subscribe_delayed)])

        filter_parts = []
        for idx in range(len(delayed_voices) + 1):
            filter_parts.append(f"[{idx}:a]aresample=44100[a{idx}];")
        voice_inputs = "".join(f"[a{idx}]" for idx in range(len(delayed_voices) + 1))
        filter_parts.append(f"{voice_inputs}amix=inputs={len(delayed_voices) + 1}:duration=longest[voices];")

        _ffmpeg(
            inputs + [
                "-filter_complex", "".join(filter_parts),
                "-map", "[voices]",
                "-c:a", "pcm_s16le",
                str(voices_mixed),
            ],
            label="mix voices",
        )

        # Step 4: Prepare music — loop bgm to cover total duration
        music_long = tmpdir / "music_long.wav"
        _ffmpeg(
            ["-stream_loop", "-1", "-i", str(bgm_path), "-t", str(total_duration), "-c:a", "pcm_s16le", str(music_long)],
            label="loop music",
        )

        # Apply volume + fade-out
        music_prepared = tmpdir / "music_prepared.wav"
        fade_start = max(0.0, total_duration - MUSIC_FADE_OUT)
        _ffmpeg(
            [
                "-i", str(music_long),
                "-af", f"aresample=44100,volume={MUSIC_VOLUME},afade=t=out:st={fade_start}:d={MUSIC_FADE_OUT}",
                str(music_prepared),
            ],
            label="prepare music",
        )

        # Step 5: Mix voices + music → final m4a
        _ffmpeg(
            [
                "-i", str(voices_mixed),
                "-i", str(music_prepared),
                "-filter_complex", "[0:a][1:a]amix=inputs=2:duration=longest[out]",
                "-map", "[out]",
                "-c:a", "aac",
                "-b:a", "192k",
                str(output_path),
            ],
            label="final mix",
        )

    if progress_callback:
        progress_callback(num_scenes, num_scenes, "Audio assembly complete")

    return {
        "total_duration": round(total_duration, 3),
        "scene_timings": scene_timings,
        "subscribe_start": round(subscribe_start, 3),
    }
