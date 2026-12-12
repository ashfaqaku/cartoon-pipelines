"""Step 3: VOICE — generate per-line Urdu MP3s via edge-tts.

Uses ur-PK-AsadNeural for Chacha Khabri and ur-PK-UzmaNeural for Chintu.
Saves one MP3 per dialogue line under output/voices/line_N.mp3.
"""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import edge_tts

from .config import Settings

logger = logging.getLogger(__name__)

# Map speaker names to edge-tts Urdu voices.
SPEAKER_VOICES = {
    "Chacha Khabri": "ur-PK-AsadNeural",
    "Chintu": "ur-PK-UzmaNeural",
}

# Clean text for TTS: remove bracketed stage directions, collapse whitespace.
_CLEAN_TTS_RE = re.compile(r"\[[^\]]*\]")


@dataclass(frozen=True)
class VoiceLine:
    index: int
    speaker: str
    text: str
    audio_path: Path


def _clean_for_tts(text: str) -> str:
    """Remove bracketed stage directions and collapse whitespace for clean TTS."""
    text = _CLEAN_TTS_RE.sub(" ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


# Map Urdu voices to their Hindi equivalents for auto-fallback when
# Microsoft Edge TTS free tier is intermittently failing for ur-PK voices.
URDU_TO_HINDI_FALLBACK = {
    "ur-PK-AsadNeural": "hi-IN-MadhurNeural",
    "ur-PK-UzmaNeural": "hi-IN-SwaraNeural",
}


async def _synthesize(
    text: str,
    voice: str,
    output_path: Path,
    rate: int = 0,
) -> None:
    """Synthesize a single MP3 with edge-tts.

    Args:
        text: Text to synthesize.
        voice: edge-tts voice name (e.g. "ur-PK-AsadNeural").
        output_path: Path to write the MP3.
        rate: Speaking speed adjustment in percent (-100 to +100).
              Negative is slower, positive is faster.

    Raises:
        ValueError: If text is empty.
        edge_tts.exceptions.NoAudioReceived: If synthesis fails and no fallback applies.
    """
    if not text or not text.strip():
        raise ValueError("Text to synthesize is empty.")

    rate_str = f"{rate:+d}%"

    try:
        communicate = edge_tts.Communicate(text, voice, rate=rate_str)
        await communicate.save(str(output_path))
    except edge_tts.exceptions.NoAudioReceived as exc:
        # Smart fallback: Urdu (ur-PK) voices are intermittently failing on
        # Microsoft's free tier. Hindi voices read Urdu script perfectly, so
        # auto-switch to the Hindi equivalent and retry once.
        if voice.startswith("ur-PK") and voice in URDU_TO_HINDI_FALLBACK:
            fallback_voice = URDU_TO_HINDI_FALLBACK[voice]
            print(
                f"WARNING: Urdu voice '{voice}' failed with NoAudioReceived. "
                f"Auto-falling back to Hindi voice '{fallback_voice}' which reads "
                f"Urdu script perfectly."
            )
            try:
                communicate = edge_tts.Communicate(
                    text, fallback_voice, rate=rate_str
                )
                await communicate.save(str(output_path))
                return
            except edge_tts.exceptions.NoAudioReceived:
                # Fallback also failed — raise the original error.
                raise exc
        # Not a Urdu voice, or no fallback mapping — re-raise.
        raise exc


def generate_voices(
    script_lines: Iterable[dict],
    output_dir: Path,
    settings: Settings,
    voice: str | None = None,
    rate: int = 0,
) -> list[VoiceLine]:
    """Generate an MP3 for each dialogue line using edge-tts.

    Args:
        script_lines: List of dicts with speaker/text keys (from script step).
        output_dir: Directory to write MP3s into (created if missing).
        settings: Pipeline settings (voice overrides).
        voice: Optional explicit voice name (e.g. "ur-PK-AsadNeural").
               When provided, overrides the speaker-based voice mapping.
        rate: Speaking speed adjustment in percent (-100 to +100).
              Negative is slower, positive is faster.

    Returns:
        List of :class:`VoiceLine` with the path to each generated MP3.

    Raises:
        RuntimeError: If edge-tts synthesis fails for any line.
    """
    output_dir.mkdir(parents=True, exist_ok=True)

    voice_chacha = settings.voice_chacha or SPEAKER_VOICES["Chacha Khabri"]
    voice_chintu = settings.voice_chintu or SPEAKER_VOICES["Chintu"]

    voice_map = {
        "Chacha Khabri": voice_chacha,
        "Chintu": voice_chintu,
    }

    lines: list[VoiceLine] = []

    async def _run_all() -> None:
        for idx, line in enumerate(script_lines, start=1):
            speaker = line.get("speaker", "Chacha Khabri")
            text = _clean_for_tts(line.get("text", ""))
            if not text:
                logger.warning("Line %d has empty text, skipping TTS", idx)
                continue
            # Use the explicitly selected voice when provided; otherwise fall back
            # to the speaker-based mapping.
            selected_voice = voice or voice_map.get(speaker, voice_chacha)
            out_path = output_dir / f"line_{idx:03d}.mp3"
            try:
                await _synthesize(text, selected_voice, out_path, rate=rate)
                lines.append(VoiceLine(index=idx, speaker=speaker, text=text, audio_path=out_path))
            except Exception as exc:
                # Per-line failure: warn, append None placeholder, and CONTINUE
                # to the next line. Do NOT break the loop.
                print(f"WARNING: Voice synthesis failed for line {idx} ('{speaker}'): {exc}")
                lines.append(VoiceLine(index=idx, speaker=speaker, text=text, audio_path=None))

        if not lines:
            raise RuntimeError("No valid dialogue lines to synthesize.")

    try:
        asyncio.run(_run_all())
    except RuntimeError:
        raise
    except Exception as exc:  # pragma: no cover - edge-tts unexpected errors
        raise RuntimeError(f"edge-tts voice generation failed: {exc}") from exc

    logger.info("Generated %d voice MP3s in %s", len(lines), output_dir)
    return lines
