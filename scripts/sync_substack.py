#!/usr/bin/env python3
"""Sync public Substack posts to the portfolio JSON feed.

Substack can block GitHub-hosted runner IPs with HTTP 403. Try a server-side
RSS-to-JSON relay first, then try the Substack RSS endpoint directly. If both
sources are temporarily unavailable, preserve the last good JSON and exit
successfully so the scheduled workflow does not flap on upstream outages.
"""
import json
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

FEED_URL = "https://lefa1creative.substack.com/feed"
PROXY_URL = "https://api.rss2json.com/v1/api.json?rss_url=" + quote(FEED_URL, safe="")
OUTPUT_FILE = "substack-posts.json"
USER_AGENTS = [
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "curl/8.10.1",
    "LefaPortfolioRSS/2.0 (+https://molokommelefa.github.io/)",
]


def request_bytes(url, attempts=USER_AGENTS):
    last_error = None
    for attempt, user_agent in enumerate(attempts, start=1):
        request = Request(
            url,
            headers={
                "User-Agent": user_agent,
                "Accept": "application/json, application/rss+xml, application/xml, text/xml, */*",
                "Accept-Language": "en-US,en;q=0.9",
                "Cache-Control": "no-cache",
            },
        )
        try:
            with urlopen(request, timeout=25) as response:
                return response.read()
        except (HTTPError, URLError, TimeoutError) as error:
            last_error = error
            print(f"Request {attempt}/{len(attempts)} to {url} failed: {error}")
            if attempt < len(attempts):
                time.sleep(attempt * 2)
    raise RuntimeError(f"All requests failed for {url}") from last_error


def clean(value):
    value = unescape(value or "")
    value = re.sub(r"<(script|style)[^>]*>[\s\S]*?</\1>", " ", value, flags=re.I)
    value = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def parse_date(raw_date):
    if not raw_date:
        return ""
    try:
        return parsedate_to_datetime(raw_date).strftime("%d %b %Y")
    except (TypeError, ValueError, OverflowError):
        return raw_date


def load_posts():
    # This relay fetches the feed from its own network, avoiding GitHub runner IP blocks.
    try:
        data = json.loads(request_bytes(PROXY_URL, attempts=USER_AGENTS[:2]))
        if data.get("status") == "ok":
            items = data.get("items", [])
            return [{
                "title": clean(item.get("title")),
                "link": (item.get("link") or "").strip(),
                "date": parse_date(item.get("pubDate") or item.get("published") or ""),
                "description": clean(item.get("description") or item.get("content"))[:240],
            } for item in items if clean(item.get("title")) and item.get("link")][:6]
        print(f"RSS relay returned status: {data.get('status')}; trying Substack directly.")
    except Exception as error:
        print(f"RSS relay unavailable: {error}; trying Substack directly.")

    root = ET.fromstring(request_bytes(FEED_URL))
    posts = []
    for item in root.findall("./channel/item")[:6]:
        title = clean(item.findtext("title"))
        link = (item.findtext("link") or "").strip()
        if title and link:
            posts.append({
                "title": title,
                "link": link,
                "date": parse_date(item.findtext("pubDate") or ""),
                "description": clean(item.findtext("description"))[:240],
            })
    return posts


def main():
    try:
        posts = load_posts()
    except Exception as error:
        print(f"::warning::Substack is temporarily unreachable: {error}")
        print("Keeping the last successful substack-posts.json unchanged.")
        return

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
