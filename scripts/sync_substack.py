#!/usr/bin/env python3
"""Fetch the latest public posts from Lefa 1 Creative and write the portfolio feed."""
import json
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

FEED_URL = "https://lefa1creative.substack.com/feed"
OUTPUT_FILE = "substack-posts.json"
USER_AGENTS = [
    # Try a conventional browser identity first, then a lightweight HTTP client.
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "curl/8.10.1",
    "LefaPortfolioRSS/2.0 (+https://molokommelefa.github.io/)",
]


def fetch_feed():
    last_error = None
    for attempt, user_agent in enumerate(USER_AGENTS, start=1):
        request = Request(
            FEED_URL,
            headers={
                "User-Agent": user_agent,
                "Accept": "application/rss+xml, application/xml, text/xml, */*",
                "Accept-Language": "en-US,en;q=0.9",
                "Cache-Control": "no-cache",
            },
        )
        try:
            with urlopen(request, timeout=30) as response:
                return response.read()
        except (HTTPError, URLError, TimeoutError) as error:
            last_error = error
            print(f"Feed request attempt {attempt}/{len(USER_AGENTS)} failed: {error}")
            if attempt < len(USER_AGENTS):
                time.sleep(attempt * 2)
    raise RuntimeError(
        f"Unable to retrieve {FEED_URL} after {len(USER_AGENTS)} user-agent attempts. "
        "Substack may be blocking GitHub-hosted runner traffic."
    ) from last_error


def clean(value):
    value = unescape(value or "")
    value = re.sub(r"<(script|style)[^>]*>[\s\S]*?</\1>", " ", value, flags=re.I)
    value = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def main():
    root = ET.fromstring(fetch_feed())
    posts = []

    for item in root.findall("./channel/item")[:6]:
        title = clean(item.findtext("title"))
        link = (item.findtext("link") or "").strip()
        if not title or not link:
            continue

        raw_date = item.findtext("pubDate") or ""
        try:
            date = parsedate_to_datetime(raw_date).strftime("%d %b %Y")
        except (TypeError, ValueError, OverflowError):
            date = raw_date

        posts.append({
            "title": title,
            "link": link,
            "date": date,
            "description": clean(item.findtext("description"))[:240],
        })

    payload = {
        "updated": datetime.now(timezone.utc).strftime("%d %b %Y"),
        "posts": posts,
    }
    with open(OUTPUT_FILE, "w", encoding="utf-8") as output:
        json.dump(payload, output, ensure_ascii=False, indent=2)
        output.write("\n")

    print(f"Successfully synced {len(posts)} Substack posts.")


if __name__ == "__main__":
    main()
