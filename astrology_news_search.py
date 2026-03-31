#!/usr/bin/env python3
"""搜尋全球網上資源中與占星相關嘅最新新聞。"""

from __future__ import annotations

import argparse
import datetime as dt
import email.utils
import json
import textwrap
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Iterable


USER_AGENT = "Mozilla/5.0 (compatible; AstrologyNewsBot/1.0; +https://example.com/bot)"

# 用多語言 Google News RSS 提高「世界各地」覆蓋率。
GOOGLE_NEWS_FEEDS = [
    {
        "name": "English",
        "lang": "en",
        "country": "US",
        "query": "astrology OR horoscope",
    },
    {
        "name": "Español",
        "lang": "es",
        "country": "ES",
        "query": "astrología OR horóscopo",
    },
    {
        "name": "Français",
        "lang": "fr",
        "country": "FR",
        "query": "astrologie OR horoscope",
    },
    {
        "name": "Deutsch",
        "lang": "de",
        "country": "DE",
        "query": "Astrologie OR Horoskop",
    },
    {
        "name": "日本語",
        "lang": "ja",
        "country": "JP",
        "query": "占星術 OR 星占い",
    },
    {
        "name": "한국어",
        "lang": "ko",
        "country": "KR",
        "query": "점성술 OR 운세",
    },
    {
        "name": "العربية",
        "lang": "ar",
        "country": "SA",
        "query": "التنجيم OR الأبراج",
    },
    {
        "name": "हिन्दी",
        "lang": "hi",
        "country": "IN",
        "query": "ज्योतिष OR राशिफल",
    },
]


@dataclass
class NewsItem:
    topic_original: str
    topic_zh_hk: str
    summary: str
    link: str
    published_at: dt.datetime
    language_hint: str


def fetch_text(url: str, timeout: int = 20) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/rss+xml, application/xml;q=0.9, */*;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def build_google_news_rss(query: str, lang: str, country: str) -> str:
    encoded = urllib.parse.quote_plus(query)
    return (
        "https://news.google.com/rss/search"
        f"?q={encoded}&hl={lang}&gl={country}&ceid={country}:{lang}"
    )


def parse_rss_items(xml_text: str, language_hint: str) -> list[NewsItem]:
    root = ET.fromstring(xml_text)
    items: list[NewsItem] = []
    for item in root.findall("./channel/item"):
        title = (item.findtext("title") or "").strip()
        if not title:
            continue

        link = (item.findtext("link") or "").strip()
        if not link:
            continue

        description = (item.findtext("description") or "").strip()
        pub_date_text = (item.findtext("pubDate") or "").strip()

        pub_date = parse_pub_date(pub_date_text)
        translated_title = translate_to_traditional_cantonese(title)

        summary = clean_summary(description)
        if not summary:
            summary = "（暫時攞唔到簡略內容）"

        items.append(
            NewsItem(
                topic_original=title,
                topic_zh_hk=translated_title,
                summary=summary,
                link=link,
                published_at=pub_date,
                language_hint=language_hint,
            )
        )
    return items


def parse_pub_date(value: str) -> dt.datetime:
    parsed = email.utils.parsedate_to_datetime(value)
    if parsed is None:
        return dt.datetime(1970, 1, 1, tzinfo=dt.timezone.utc)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)


def clean_summary(raw: str) -> str:
    text = " ".join(raw.replace("\n", " ").split())
    return textwrap.shorten(text, width=170, placeholder="…")


def translate_to_traditional_cantonese(text: str) -> str:
    """用免費 Google Translate endpoint 翻譯成繁體中文。失敗就返回原文。"""
    params = urllib.parse.urlencode(
        {
            "client": "gtx",
            "sl": "auto",
            "tl": "zh-TW",
            "dt": "t",
            "q": text,
        }
    )
    url = f"https://translate.googleapis.com/translate_a/single?{params}"

    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            payload = json.loads(resp.read().decode("utf-8", errors="replace"))
    except Exception:
        return text

    translated_chunks: list[str] = []
    for segment in payload[0]:
        if segment and segment[0]:
            translated_chunks.append(segment[0])

    translated = "".join(translated_chunks).strip()
    if not translated:
        return text

    # 小量字眼調整，令語氣更貼近香港用語。
    return (
        translated.replace("視頻", "影片")
        .replace("信息", "資訊")
        .replace("網絡", "網上")
    )


def dedupe_by_link(items: Iterable[NewsItem]) -> list[NewsItem]:
    seen: set[str] = set()
    out: list[NewsItem] = []
    for item in items:
        if item.link in seen:
            continue
        seen.add(item.link)
        out.append(item)
    return out


def fetch_latest_astrology_news(limit: int) -> list[NewsItem]:
    combined: list[NewsItem] = []

    for feed in GOOGLE_NEWS_FEEDS:
        rss_url = build_google_news_rss(feed["query"], feed["lang"], feed["country"])
        try:
            xml_text = fetch_text(rss_url)
            combined.extend(parse_rss_items(xml_text, feed["name"]))
        except Exception as exc:
            print(f"[WARN] 讀取 {feed['name']} feed 失敗: {exc}")

    combined = dedupe_by_link(combined)
    combined.sort(key=lambda x: x.published_at, reverse=True)
    return combined[:limit]


def print_news(items: list[NewsItem]) -> None:
    if not items:
        print("搵唔到結果，請稍後再試。")
        return

    print(f"\n占星最新新聞（共 {len(items)} 則）\n")
    for idx, item in enumerate(items, start=1):
        when = item.published_at.strftime("%Y-%m-%d %H:%M UTC")
        print(f"{idx}. 原文 topic: {item.topic_original}")
        print(f"   繁中（廣東話）: {item.topic_zh_hk}")
        print(f"   簡略內容: {item.summary}")
        print(f"   原文連結: {item.link}")
        print(f"   時間/語言: {when} / {item.language_hint}")
        print()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="搜尋世界各地網上資源，列出占星最新新聞（預設 10 則）。"
    )
    parser.add_argument("--limit", type=int, default=10, help="要顯示幾多則新聞（預設: 10）")
    args = parser.parse_args()

    limit = max(1, args.limit)
    items = fetch_latest_astrology_news(limit)
    print_news(items)


if __name__ == "__main__":
    main()
