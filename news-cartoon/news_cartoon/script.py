"""Step 2: SCRIPT — generate a 60-90 second cartoon dialogue script via NVIDIA API.

Two characters:
  * Chacha Khabri — samajhdar, serious, khabar batata hai
  * Chintu — shararti, sawal poochta hai, mazaak karta hai

Output: JSON with a list of lines, each having speaker, text, scene_description.
Zubaan: Roman Urdu / Urdu. Khabar sahi rahe, kuch ghalat na jorna.
"""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any

import requests

from .config import Settings
from .news import Article

logger = logging.getLogger(__name__)

def _build_system_prompt(language: str) -> str:
    """Build the strict SYSTEM_PROMPT for script generation."""
    base_rules = [
        "- The news facts must stay accurate — do NOT add, invent, or change any fact from the article.",
        "- Output MUST be ONLY a valid JSON object with a 'lines' array.",
        "- Each line object MUST have exactly three keys: 'speaker' (Chacha Khabri or Chintu), 'text', and 'scene_description'.",
        "- EVERY scene object MUST contain all three keys. Do NOT omit 'scene_description'.",
        "- Aim for roughly 12-15 dialogue lines.",
        "- Each scene_description should describe the cartoon visual for that line.",
    ]

    if language == "English":
        language_instruction = "- Language: English."
        intro = (
            "You are a professional cartoon scriptwriter.\n"
            "Write a 60-90 second cartoon dialogue script based on ONE real news article.\n"
            "Two characters only: Chacha Khabri (serious narrator) and Chintu (playful kid).\n"
        )
    elif "Hindi" in language:
        language_instruction = (
            "- Language: Hindi (हिंदी). You MUST write the 'text' and 'scene_description' fields in PURE HINDI DEVANAGARI SCRIPT (e.g., सुनो चिंटू, आज एक बड़ी खबर है). "
            "CRITICAL: DO NOT use Urdu script (اردو), DO NOT use Roman Hindi/Hinglish, and DO NOT use English words."
        )
        intro = (
            "You are a professional Hindi cartoon scriptwriter.\n"
            "Write a 60-90 second cartoon dialogue script based on ONE real news article.\n"
            "Two characters only:\n"
            '  1. "Chacha Khabri" — samajhdar, serious, khabar batata hai (news narrator).\n'
            '  2. "Chintu" — shararti, sawal poochta hai, mazaak karta hai (playful kid).\n'
        )
    else:  # Urdu (اردو)
        language_instruction = (
            "- Language: Urdu (اردو). CRITICAL RULE: You MUST write the 'text' and 'scene_description' fields in 100% PURE URDU SCRIPT (اردو). "
            "DO NOT use ANY English words. DO NOT use Roman Urdu. DO NOT transliterate names."
        )
        intro = (
            "You are a professional Urdu cartoon scriptwriter.\n"
            "Write a 60-90 second cartoon dialogue script based on ONE real news article.\n"
            "Two characters only: Chacha Khabri (serious narrator) and Chintu (playful kid).\n"
        )

    return (
        intro
        + "You are a professional cartoon scriptwriter. Based on the provided news, generate a script with 12-15 lines. "
        "Output MUST be ONLY a valid JSON object with a 'lines' array. "
        "Each line object MUST have exactly three keys: 'speaker' (Chacha Khabri or Chintu), 'text', "
        "and 'scene_description'. "
        "CRITICAL: Output ONLY the raw JSON. DO NOT use markdown formatting (no ```json). "
        "DO NOT output any explanations or thinking process.\n\n"
        + "Rules:\n"
        + language_instruction
        + "\n"
        + "\n".join(base_rules)
    )


USER_TEMPLATE = """News article:
Title: {title}
Summary: {summary}
Source: {source}
Link: {link}

Write the cartoon dialogue script now (JSON only, {language})."""


def generate_script(
    article: Article, settings: Settings, language: str = "Urdu"
) -> dict[str, Any]:
    """Generate a cartoon dialogue script for a single news article.

    Args:
        article: The :class:`Article` to base the script on.
        settings: Pipeline settings (NVIDIA API key, base URL, model).
        language: Script language — either "Urdu (اردو)" or "English".

    Returns:
        Parsed JSON dict with a ``lines`` key.

    Raises:
        RuntimeError: If the API call fails or the response is not valid JSON.
    """
    url = f"{settings.nvidia_base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.nvidia_api_key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }

    system_prompt = _build_system_prompt(language)

    user_prompt = USER_TEMPLATE.format(
        title=article.title,
        summary=article.summary,
        source=article.source,
        link=article.link,
        language=language,
    )

    payload = {
        "model": settings.nvidia_chat_model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.4,
        "max_tokens": 8192,
        "stream": False,
    }

    logger.info("Generating script for article: %s", article.title[:80])

    content = None
    response = None
    data = None

    # Retry up to 3 times on NVIDIA server overload (502/503/504).
    # Backoff: 5s, 15s, 30s between retries.
    _RETRY_BACKOFF = [5, 15, 30]
    _RETRYABLE_STATUS = {502, 503, 504}

    response = None
    data = None
    content = None
    finish_reason = None

    for attempt in range(3):
        try:
            response = requests.post(url, headers=headers, json=payload, timeout=120)
            response.raise_for_status()
        except requests.RequestException as exc:
            # Determine the HTTP status code if available.
            status = getattr(getattr(exc, "response", None), "status_code", None)
            is_server_overload = status in _RETRYABLE_STATUS
            is_rate_limit = status == 429

            if is_rate_limit:
                # Do NOT retry on 429 — needs a longer wait; surface immediately.
                raise RuntimeError(
                    "NVIDIA API rate-limited (429). Please wait 30 seconds "
                    "and try again."
                ) from exc

            if is_server_overload and attempt < 2:
                wait = _RETRY_BACKOFF[attempt]
                print(
                    f"NVIDIA API returned {status} (server overload) — "
                    f"retry {attempt + 1}/3 in {wait}s...",
                    file=__import__("sys").stderr,
                )
                time.sleep(wait)
                continue

            # Final failure or non-retryable error.
            if is_server_overload:
                raise RuntimeError(
                    "NVIDIA API is temporarily overloaded (502/503/504). "
                    "Please wait 1-2 minutes and try again. "
                    "This is a provider-side issue, not your code."
                ) from exc
            raise RuntimeError(f"NVIDIA API script generation failed: {exc}") from exc

        try:
            data = response.json()
        except ValueError as exc:
            raise RuntimeError(f"NVIDIA API returned non-JSON response: {exc}") from exc

        try:
            content = data["choices"][0]["message"]["content"]
            finish_reason = data["choices"][0]["message"].get("finish_reason")
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError(
                f"Unexpected NVIDIA API response shape: {data!r}"
            ) from exc

        # Check finish_reason for truncation. If "length", the model ran out of
        # max_tokens mid-generation — the JSON will be truncated.
        if finish_reason == "length":
            logger.warning(
                "NVIDIA API response truncated (finish_reason='length') — "
                "max_tokens=%d may be too low. Increase it and retry.",
                payload.get("max_tokens"),
            )

        # Reasoning-model fallback: NVIDIA Nemotron reasoning models may spend
        # all tokens on `reasoning_content` and return `content` as null. If
        # content is empty, try to extract JSON from the reasoning block.
        if not content:
            reasoning = data["choices"][0]["message"].get("reasoning_content", "")
            if reasoning:
                json_match = re.search(r"\{[\s\S]*\}", reasoning)
                if json_match:
                    content = json_match.group(0)
                    logger.info(
                        "Successfully extracted JSON from reasoning_content fallback."
                    )

        if content:
            break

        # Empty content — log debug info, then retry once more.
        logger.warning("LLM API returned empty content on attempt %d/3.", attempt + 1)
        if response is not None:
            logger.debug(
                "Raw API response status=%s body=%s",
                response.status_code,
                response.text[:1000],
            )
        if attempt < 2:
            time.sleep(2)
            continue
        # All attempts exhausted with empty content — fall through and raise below.
        break

    # Debug logging right before raising ValueError, per spec.
    if not content:
        if response is not None:
            print(f"DEBUG RAW NVIDIA RESPONSE: {response.text}", file=__import__("sys").stderr)
            print(f"DEBUG STATUS CODE: {response.status_code}", file=__import__("sys").stderr)
        logger.error("LLM API empty content — final response status=%s body=%s", response.status_code, response.text[:1000])
        raise ValueError("LLM API returned empty content. Please try again or check API limits.")

    # Debug logging right before raising ValueError, per spec.
    if not content:
        if response is not None:
            print(f"DEBUG RAW NVIDIA RESPONSE: {response.text}")
            print(f"DEBUG STATUS CODE: {response.status_code}")
            logger.error("LLM API empty content — final response status=%s body=%s", response.status_code, response.text[:1000])
        raise ValueError("LLM API returned empty content. Please try again or check API limits.")

    # Strip possible markdown fences just in case.
    content = content.strip()
    if content.startswith("```"):
        content = content.strip("`")
        # remove optional language tag like ```json
        content = re.sub(r"^(json)?\s*", "", content, flags=re.IGNORECASE)
        content = content.strip()

    # Forcefully extract only the JSON object, ignoring any surrounding text or markdown.
    start_idx = content.find("{")
    end_idx = content.rfind("}")
    if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
        content = content[start_idx : end_idx + 1]
    else:
        raise RuntimeError(
            f"No valid JSON braces found in response: {content[:200]}"
        )

    try:
        script = json.loads(content)
    except json.JSONDecodeError:
        # The model may truncate the response mid-stream. Attempt to repair
        # by closing any open JSON structures and re-parsing.
        # Use ASCII-safe copy for all string operations to avoid Windows
        # console encoding (cp1252) crashes on Devanagari/Urdu characters.
        safe_content = content.encode("ascii", errors="replace").decode("ascii")
        repaired = safe_content
        # Count open brackets/braces and close them.
        open_braces = repaired.count("{") - repaired.count("}")
        open_brackets = repaired.count("[") - repaired.count("]")
        repaired += "}" * open_braces
        repaired += "]" * open_brackets
        # Strip any trailing incomplete object (e.g. `"speaker` without value).
        repaired = re.sub(r",?\s*\{[^{}]*$", "", repaired)
        repaired = re.sub(r",?\s*\[[^\[\]]*$", "", repaired)
        # Ensure arrays/objects are properly closed.
        if repaired.rstrip().endswith("["):
            repaired = repaired.rstrip() + "]"
        if repaired.rstrip().endswith("{"):
            repaired = repaired.rstrip() + "}"
        try:
            script = json.loads(repaired)
        except json.JSONDecodeError as exc:
            truncation_hint = ""
            if finish_reason == "length":
                truncation_hint = (
                    " (finish_reason='length' — max_tokens too low, increase it)"
                )
            raise RuntimeError(
                f"NVIDIA API returned invalid JSON: truncated response{truncation_hint}. "
                f"Content preview (ASCII-safe): {safe_content[:300]}"
            ) from exc

    if "lines" not in script or not isinstance(script["lines"], list):
        raise RuntimeError(
            f"Script JSON missing 'lines' list: {script!r}"
        )

    # Console debug: print full generated script so we can verify line count
    # and pure Urdu/Hindi content. Guard against Windows console encoding
    # errors (cp1252) when printing Devanagari/Urdu characters.
    try:
        safe_script = json.dumps(script, indent=2, ensure_ascii=True)
        print("\n=== GENERATED SCRIPT DEBUG ===")
        print(safe_script.encode("ascii", errors="replace").decode("ascii"))
        print("==========================\n")
    except UnicodeEncodeError:
        print("\n=== GENERATED SCRIPT DEBUG (console encoding limited) ===")
        print(f"Lines: {len(script['lines'])}")
        for line in script["lines"]:
            speaker = str(line.get("speaker", ""))
            text = str(line.get("text", ""))[:60]
            safe_line = f"  [{speaker}] {text}".encode("ascii", errors="replace").decode("ascii")
            print(safe_line)
        print("==========================\n")

    # Ensure every line has a scene_description; fill a default if missing so
    # the image stage never skips a scene.
    for line in script["lines"]:
        if not line.get("scene_description"):
            line["scene_description"] = "News studio background"

    logger.info("Generated script with %d lines for article: %s", len(script["lines"]), article.title[:80])
    return script
