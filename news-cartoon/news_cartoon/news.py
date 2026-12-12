"""Step 1: NEWS — fetch top latest articles from Google News RSS.

Returns a list of dicts, each with: title, summary, source, link.
"""

from __future__ import annotations

import logging
import re
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Optional

import requests
from bs4 import BeautifulSoup

from .config import Settings

logger = logging.getLogger(__name__)

# Google News RSS endpoint. ``hl`` sets language, ``gl`` sets country.
GOOGLE_NEWS_RSS = "https://news.google.com/rss/search"

# Strip HTML tags from summaries.
_HTML_RE = re.compile(r"<[^>]+>")


def _clean_html(text: Optional[str]) -> str:
    """Remove HTML tags and collapse whitespace."""
    if not text:
        return ""
    text = BeautifulSoup(text, "html.parser").get_text(" ")
    text = _HTML_RE.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip()


@dataclass(frozen=True)
class Article:
    title: str
    summary: str
    source: str
    link: str


def fetch_news(
    topic: str,
    country: str = "in",
    limit: int = 3,
) -> list[Article]:
    """Fetch top ``limit`` latest articles for ``topic`` from Google News RSS.

    Args:
        topic: Search topic (e.g. "technology", "cricket", "bollywood").
        country: Google News country code (e.g. "in", "pk", "us").
        limit: Maximum number of articles to return.

    Returns:
        List of :class:`Article` objects.

    Raises:
        RuntimeError: If the RSS feed cannot be fetched or parsed.
    """
    query = f"{topic} {country}".strip()
    params = {
        "q": query,
        "hl": f"{country}-IN" if country.lower() == "in" else f"{country}-{country.upper()}",
        "gl": country,
        "ceid": f"{country}:{('en' if country.lower() in ('in', 'us') else 'en')}",
    }

    logger.info("Fetching Google News RSS for topic=%r country=%r", topic, country)

    # Retry on 429 (rate-limited) with increasing backoff — Google News RSS
    # temporarily rate-limits when hit too frequently.
    last_exc: requests.RequestException | None = None
    for attempt in range(3):
        try:
            response = requests.get(GOOGLE_NEWS_RSS, params=params, timeout=20)
            response.raise_for_status()
            break
        except requests.RequestException as exc:
            last_exc = exc
            if attempt < 2:
                wait = (attempt + 1) * 10  # 10s, 20s
                logger.warning(
                    "Google News request failed (attempt %d/3), retrying in %ds: %s",
                    attempt + 1,
                    wait,
                    exc,
                )
                time.sleep(wait)
    else:
        raise RuntimeError(f"Failed to fetch Google News RSS after retries: {last_exc}") from last_exc

    try:
        root = ET.fromstring(response.content)
    except ET.ParseError as exc:
        raise RuntimeError(f"Failed to parse Google News RSS XML: {exc}") from exc

    items = root.findall(".//item")
    if not items:
        logger.warning("No news items found for topic=%r country=%r", topic, country)
        return []

    articles: list[Article] = []
    for item in items[:limit]:
        title = _clean_html(item.findtext("title") or "")
        summary = _clean_html(item.findtext("description") or "")
        source = _clean_html(item.findtext("source") or "")
        link = item.findtext("link") or ""

        # Google News links are redirect URLs; keep them as-is.
        articles.append(Article(title=title, summary=summary, source=source, link=link))
        logger.debug("Article: %s | source: %s", title[:80], source)

    logger.info("Fetched %d articles for topic=%r", len(articles), topic)
    return articles
