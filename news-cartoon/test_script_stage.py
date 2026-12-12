"""Test SCRIPT stage: fetch 1 real article, generate JSON script via NVIDIA LLM, validate."""
import json
import re
import sys
from pathlib import Path

import requests

from news_cartoon.news import fetch_news
from news_cartoon.config import Settings

settings = Settings.from_env()
print("Chat model:", settings.nvidia_chat_model)

# 1. Fetch 1 real article
articles = fetch_news(topic="technology", country="us", limit=1)
if not articles:
    print("FAIL: No articles fetched")
    sys.exit(1)
a = articles[0]
print("Article:", a.title[:80])
print("Source:", a.source)

# 2. Generate script via NVIDIA API
url = f"{settings.nvidia_base_url.rstrip('/')}/chat/completions"
headers = {
    "Authorization": f"Bearer {settings.nvidia_api_key}",
    "Content-Type": "application/json",
    "Accept": "application/json",
}

SYSTEM_PROMPT = """You are a professional Urdu/Hindi cartoon scriptwriter (Roman Urdu script).

Write a 60-90 second cartoon dialogue script based on ONE real news article.
Two characters only:
  1. "Chacha Khabri" — samajhdar, serious, khabar batata hai (news narrator).
  2. "Chintu" — shararti, sawal poochta hai, mazaak karta hai (playful kid).

Rules:
- Language: Roman Urdu / Urdu (written in Roman script, easy to read).
- The news facts must stay accurate — do NOT add, invent, or change any fact from the article.
- If you are unsure about a detail, keep it general rather than inventing.
- Output MUST be valid JSON only, no markdown fences, no extra text.
- JSON shape: {"lines": [{"speaker": "Chacha Khabri" or "Chintu", "text": "dialogue in Roman Urdu", "scene_description": "short visual description of the scene in Roman Urdu/English"}, ...]}
- Aim for roughly 12-18 dialogue lines so the final video is 60-90 seconds.
- Each scene_description should describe the cartoon visual for that line.
- Keep Chintu's jokes light and related to the news, not distracting from the facts."""

USER_TEMPLATE = """News article:
Title: {title}
Summary: {summary}
Source: {source}
Link: {link}

Write the cartoon dialogue script now (JSON only, Roman Urdu/Urdu)."""

user_prompt = USER_TEMPLATE.format(
    title=a.title, summary=a.summary, source=a.source, link=a.link
)

payload = {
    "model": settings.nvidia_chat_model,
    "messages": [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ],
    "temperature": 0.4,
    "max_tokens": 8000,
    "stream": False,
}


def call_llm(payload):
    resp = requests.post(url, headers=headers, json=payload, timeout=120)
    resp.raise_for_status()
    data = resp.json()
    content = data["choices"][0]["message"]["content"]
    content = content.strip()
    if content.startswith("```"):
        content = content.strip("`")
        content = re.sub(r"^(json)?\s*", "", content, flags=re.IGNORECASE)
        content = content.strip()
    return content


# First attempt
content = call_llm(payload)
print()
print("=== RAW RESPONSE (first 500 chars) ===")
print(content[:500])


def parse_json(content):
    return json.loads(content)


try:
    script = parse_json(content)
    print()
    print("JSON parse: PASS on first attempt")
except json.JSONDecodeError as e:
    print()
    print(f"JSON parse FAIL on first attempt: {e}")
    # Retry with explicit JSON-only instruction
    retry_payload = dict(payload)
    retry_payload["messages"] = [
        {
            "role": "system",
            "content": SYSTEM_PROMPT
            + "\n\nCRITICAL: Output ONLY valid JSON. No markdown fences. No explanation. No text before or after the JSON.",
        },
        {"role": "user", "content": user_prompt},
    ]
    content2 = call_llm(retry_payload)
    print()
    print("=== RAW RESPONSE (retry, first 500 chars) ===")
    print(content2[:500])
    try:
        script = parse_json(content2)
        print()
        print("JSON parse: PASS on retry")
    except json.JSONDecodeError as e2:
        print()
        print(f"JSON parse FAIL on retry too: {e2}")
        print("FULL RETRY RESPONSE:")
        print(content2)
        sys.exit(1)

# Validate structure
if "lines" not in script or not isinstance(script["lines"], list):
    print("FAIL: Script JSON missing lines list")
    sys.exit(1)

print(f"Script lines: {len(script['lines'])}")
for i, line in enumerate(script["lines"], 1):
    print(f'  {i}. [{line.get("speaker","?")}] {line.get("text","")[:70]}')

# Save to output/script.json
out_path = Path("output/script.json")
out_path.write_text(
    json.dumps(script, ensure_ascii=False, indent=2), encoding="utf-8"
)
print()
print("Saved to:", out_path)
print("SCRIPT STAGE: PASS")
