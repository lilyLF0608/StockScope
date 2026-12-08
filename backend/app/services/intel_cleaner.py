"""Normalize scraped A-share news text while preserving its original snippet."""

from __future__ import annotations

import hashlib
import re
from datetime import datetime
from html.parser import HTMLParser
from typing import Iterable

from app.adapters.eastmoney_news_adapter import RawIntelItem, normalize_stock_code


NOISE_PATTERNS = (
    re.compile(r"[（(]\s*文章来源[:：][^）)]*[）)]", re.IGNORECASE),
    re.compile(r"免责声明[:：]?.*$", re.IGNORECASE | re.DOTALL),
    re.compile(r"点击查看原文.*$", re.IGNORECASE | re.DOTALL),
)


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in {"script", "style"}:
            self._skip_depth += 1
        elif not self._skip_depth and tag.lower() in {"br", "p", "div", "li", "tr", "h1", "h2", "h3"}:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {"script", "style"} and self._skip_depth:
            self._skip_depth -= 1
        elif not self._skip_depth and tag.lower() in {"p", "div", "li", "tr", "h1", "h2", "h3"}:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip_depth:
            self.parts.append(data)


def clean_text(raw: str | None) -> str:
    """Remove HTML, common boilerplate, and excess whitespace as plain text."""
    parser = _TextExtractor()
    parser.feed(raw or "")
    text = "\n".join(parser.parts)
    for pattern in NOISE_PATTERNS:
        text = pattern.sub("", text)
    text = re.sub(r"[ \t\u3000\xa0]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{2,}", "\n", text)
    return text.strip()


def normalize_published_at(value: str) -> str:
    """Normalize common Eastmoney timestamps to YYYY-MM-DD HH:MM."""
    value = value.strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M:%S", "%Y/%m/%d %H:%M"):
        try:
            return datetime.strptime(value, fmt).strftime("%Y-%m-%d %H:%M")
        except ValueError:
            pass
    return value


def make_content_hash(stock_code: str, title: str, published_at: str) -> str:
    key = "|".join((normalize_stock_code(stock_code), title.strip(), normalize_published_at(published_at)[:10]))
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def prepare_item(item: RawIntelItem) -> dict[str, str]:
    return {
        "stock_code": normalize_stock_code(item.stock_code),
        "source": item.source.strip(),
        "title": clean_text(item.title),
        "raw_content": item.raw_content,
        "clean_content": clean_text(item.raw_content),
        "url": item.url.strip(),
        "published_at": normalize_published_at(item.published_at),
        "content_hash": make_content_hash(item.stock_code, item.title, item.published_at),
    }


def prepare_items(items: Iterable[RawIntelItem]) -> list[dict[str, str]]:
    return [prepare_item(item) for item in items]
