# Progress — news-cartoon-v2

## Settings
- OS: Windows
- News topic: Technology / Donald Trump (trending on Google News)
- Country: us (USA)
- Language: English (UK public)
- Subtitles: English
- Voices: en-GB-RyanNeural (Chacha Khabri), en-GB-SoniaNeural (Chintu)
- Image model: NVIDIA FLUX (nvidia/flux.1-schnell)
- Video: 1080x1920, 24 FPS

## Step 0 — Folder structure, requirements.txt, .env, config.yaml

### Status: COMPLETE

#### Files created in news-cartoon-v2 (copied from news-cartoon Step 0):
1. `news-cartoon-v2/.env` — NVIDIA API key placeholder, base URL, chat model, image model (FLUX), news topic/country/limit, UK voices, video dims, BGM.
2. `news-cartoon-v2/.env.example` — Same as .env with placeholder values.
3. `news-cartoon-v2/config.yaml` — App metadata, news config, NVIDIA config, TTS config, video config, character descriptions (Chacha Khabri + Chintu), output dirs.
4. `news-cartoon-v2/requirements.txt` — requests, python-dotenv, beautifulsoup4, feedparser, edge-tts, moviepy==1.0.3, numpy<1.27, Pillow, pyyaml.

#### Folders created:
- `news-cartoon-v2/src/`
- `news-cartoon-v2/output/audio/`
- `news-cartoon-v2/output/images/`
- `news-cartoon-v2/output/videos/`
- `news-cartoon-v2/temp/`

#### Previous issues fixed (from first attempt):
- English (UK) voices instead of Urdu voices.
- FLUX image model instead of SDXL.
- Topic: Technology + Donald Trump query.
- Country: us instead of in.
- Separate folder `news-cartoon-v2` so it does not clash with the other agent's `news-cartoon`.

#### Install command:
```powershell
cd news-cartoon-v2
pip install -r requirements.txt
```

#### Test command:
```powershell
python -c "import yaml; from dotenv import load_dotenv; load_dotenv('.env'); import os; print('ENV loaded:', bool(os.getenv('NVIDIA_API_KEY'))); c = yaml.safe_load(open('config.yaml', encoding='utf-8')); print('Config keys:', list(c.keys())); print('TTS voice Chacha:', c['tts']['voice_chacha']); print('News topic:', c['news']['topic']); print('Image model:', c['nvidia']['image_model'])"
```

#### Expected output:
```
ENV loaded: True
Config keys: ['app', 'news', 'nvidia', 'tts', 'video', 'characters', 'output']
TTS voice Chacha: en-GB-RyanNeural
News topic: technology
Image model: nvidia/flux.1-schnell
```

#### Known open checks before Step 1:
1. Confirm exact NVIDIA base URL (build.nvidia.com / integrate.api.nvidia.com/v1).
2. Confirm exact FLUX model name available on build.nvidia.com.
3. Confirm edge-tts UK voices en-GB-RyanNeural and en-GB-SoniaNeural are available.

#### Next step: Step 1 — NVIDIA API LLM helper (retry + JSON parse)

## STATUS
- Ban gaya: news-cartoon-v2 folder structure, .env, .env.example, config.yaml, requirements.txt, PROGRESS.md.
- Baaki: NVIDIA LLM helper, English news fetcher, script generator, English UK TTS, FLUX image gen, video maker, main.py.
- Agla step: Step 1 — NVIDIA API se LLM call helper (retry + JSON parse).
