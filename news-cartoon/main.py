#!/usr/bin/env python3
"""News Cartoon Video Pipeline — single command entry point.

Usage:
    python main.py --topic "technology"
    python main.py --topic "cricket" --country pk --limit 3

Steps:
  1. NEWS   — fetch top N articles from Google News RSS
  2. SCRIPT — generate cartoon dialogue script via NVIDIA/Claude API
  3. VOICE  — generate Urdu MP3 per line via edge-tts
  4. IMAGES — generate cartoon image per scene via NVIDIA image model
  5. VIDEO  — assemble vertical 1080x1920 MP4 with subtitles + BGM

Output goes to output/. Config lives in .env.
"""

from __future__ import annotations

import argparse
import logging
import re
import sys
from datetime import datetime
from pathlib import Path

from news_cartoon.config import load_settings
from news_cartoon.news import fetch_news, Article
from news_cartoon.script import generate_script
from news_cartoon.voice import generate_voices
from news_cartoon.images import generate_images
from news_cartoon.video import assemble_video

logger = logging.getLogger("newscartoon")

# Sanitize topic for use in filenames.
_FILENAME_SAFE_RE = re.compile(r"[^a-zA-Z0-9_\-]+")


def setup_logging(verbose: bool = False) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
        ],
    )


def slugify(topic: str) -> str:
    return _FILENAME_SAFE_RE.sub("_", topic.strip()).strip("_") or "news"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate a cartoon video from the latest news on a topic."
    )
    parser.add_argument(
        "--topic",
        default=None,
        help="News topic (e.g. technology, cricket, bollywood). Overrides .env NEWS_TOPIC.",
    )
    parser.add_argument(
        "--country",
        default=None,
        help="Google News country code (e.g. in, pk, us). Overrides .env NEWS_COUNTRY.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Number of top articles to process. Overrides .env NEWS_LIMIT.",
    )
    parser.add_argument(
        "--output-dir",
        default="output",
        help="Output directory (default: output).",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Debug-level logging.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    setup_logging(verbose=args.verbose)

    settings = load_settings()
    topic = args.topic or settings.topic
    country = args.country or settings.country
    limit = args.limit if args.limit is not None else settings.limit

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    date_str = datetime.now().strftime("%Y%m%d")
    topic_slug = slugify(topic)

    logger.info("=" * 60)
    logger.info("NEWS CARTOON PIPELINE")
    logger.info("Topic: %s | Country: %s | Limit: %d", topic, country, limit)
    logger.info("=" * 60)

    try:
        # --- Step 1: NEWS ---
        logger.info("[1/5] NEWS — fetching top %d articles for '%s' (country=%s)",
                    limit, topic, country)
        articles = fetch_news(topic=topic, country=country, limit=limit)
        if not articles:
            logger.error("No news articles found. Aborting.")
            return 1
        logger.info("Got %d articles", len(articles))

        # --- Step 2: SCRIPT ---
        logger.info("[2/5] SCRIPT — generating cartoon dialogue scripts")
        all_script_lines: list[dict] = []
        processed_articles: list[Article] = []
        for article in articles:
            try:
                script = generate_script(article, settings)
                lines = script.get("lines", [])
                logger.info("  Article '%s': %d script lines", article.title[:60], len(lines))
                all_script_lines.extend(lines)
                processed_articles.append(article)
            except Exception as exc:
                logger.warning("  Skipping article '%s' due to script error: %s",
                               article.title[:60], exc)

        if not all_script_lines:
            logger.error("No script lines generated. Aborting.")
            return 1
        logger.info("Total script lines: %d", len(all_script_lines))

        # --- Step 3: VOICE ---
        voices_dir = output_dir / "voices"
        logger.info("[3/5] VOICE — generating Urdu MP3s into %s", voices_dir)
        voice_lines = generate_voices(all_script_lines, voices_dir, settings)
        if not voice_lines:
            logger.error("No voice files generated. Aborting.")
            return 1
        logger.info("Generated %d voice files", len(voice_lines))

        # --- Step 4: IMAGES ---
        images_dir = output_dir / "images"
        logger.info("[4/5] IMAGES — generating cartoon images into %s", images_dir)
        image_paths = generate_images(all_script_lines, images_dir, settings, hf_token=settings.hf_api_key)
        if not image_paths:
            logger.error("No images generated. Aborting.")
            return 1
        logger.info("Generated %d images", len(image_paths))

        # --- Step 5: VIDEO ---
        final_name = f"{topic_slug}_{date_str}.mp4"
        final_path = output_dir / final_name
        logger.info("[5/5] VIDEO — assembling final MP4 -> %s", final_path)
        assemble_video(
            script_lines=all_script_lines,
            voice_lines=voice_lines,
            image_paths=image_paths,
            output_path=final_path,
            settings=settings,
        )

        logger.info("=" * 60)
        logger.info("DONE! Final video: %s", final_path)
        logger.info("=" * 60)
        return 0

    except KeyboardInterrupt:
        logger.warning("Interrupted by user.")
        return 130
    except Exception as exc:
        logger.exception("Pipeline failed: %s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
