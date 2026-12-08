"""Fetch individual-stock news snippets from Eastmoney's public search endpoint.

The endpoint is an undocumented web API and may intermittently reject requests.
The adapter keeps the original response available for reproducible parsing/debugging.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


SEARCH_URL = "https://search-api-web.eastmoney.com/search/jsonp"
SOURCE = "eastmoney_news"
_CALLBACK = "stockscopeEastmoneyCallback"


@dataclass(frozen=True)
class RawIntelItem:
    stock_code: str
    source: str
    title: str
    raw_content: str
    url: str
    published_at: str


class EastmoneyNewsError(RuntimeError):
    """Raised when Eastmoney returns an unusable response."""


def normalize_stock_code(value: str) -> str:
    """Normalize common A-share forms to a six-digit stock code."""
    code = value.strip().upper()
    code = re.sub(r"^(SH|SZ|BJ)", "", code)
    code = re.sub(r"\.(SH|SZ|BJ)$", "", code)
    if len(code) != 6 or not code.isdigit():
        raise ValueError("请输入六位 A 股代码，例如 600519")
    return code


def build_search_url(stock_code: str, page: int = 1, limit: int = 20) -> str:
    code = normalize_stock_code(stock_code)
    params: dict[str, Any] = {
        "uid": "",
        "keyword": code,
        "type": ["cmsArticleWebOld"],
        "client": "web",
        "clientVersion": "curr",
        "clientType": "web",
        "param": {
            "cmsArticleWebOld": {
                "searchScope": "default",
                "sort": "time",
                "pageIndex": page,
                "pageSize": limit,
                "preTag": "",
                "postTag": "",
            }
        },
    }
    return f"{SEARCH_URL}?{urlencode({'cb': _CALLBACK, 'param': json.dumps(params, ensure_ascii=False, separators=(',', ':'))})}"


def parse_response(response_text: str, stock_code: str, limit: int = 15) -> list[RawIntelItem]:
    """Parse Eastmoney JSONP into the adapter's stable raw-item structure."""
    code = normalize_stock_code(stock_code)
    match = re.fullmatch(r"\s*[\w$.]+\((.*)\)\s*;?\s*", response_text, re.DOTALL)
    payload_text = match.group(1) if match else response_text.strip()
    try:
        payload = json.loads(payload_text)
    except json.JSONDecodeError as exc:
        raise EastmoneyNewsError("东方财富返回内容不是有效 JSON/JSONP") from exc
    if payload.get("code") != 0:
        raise EastmoneyNewsError(f"东方财富接口错误：{payload.get('msg') or payload.get('code')}")

    records = (payload.get("result") or {}).get("cmsArticleWebOld") or []
    items: list[RawIntelItem] = []
    for record in records:
        title = _clean_field(record.get("title"))
        date_text = _clean_field(record.get("date"))
        content = _clean_field(record.get("content"))
        article_id = _clean_field(record.get("code"))
        if not (title and date_text and content and article_id):
            continue
        try:
            published_at = datetime.strptime(date_text, "%Y-%m-%d %H:%M:%S").strftime("%Y-%m-%d %H:%M")
        except ValueError:
            published_at = date_text
        items.append(RawIntelItem(
            stock_code=code,
            source=SOURCE,
            title=title,
            raw_content=content,
            url=f"https://finance.eastmoney.com/a/{article_id}.html",
            published_at=published_at,
        ))
        if len(items) >= limit:
            break
    return items


def _clean_field(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    # Eastmoney occasionally embeds HTML entities in search snippets.
    from html import unescape

    return unescape(value).strip()


class EastmoneyNewsAdapter:
    """Fetch recent Eastmoney news for a six-digit A-share stock code."""

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Referer": "https://www.eastmoney.com/",
        "Accept": "application/javascript, application/json, text/plain, */*",
    }

    def fetch(self, query: str, limit: int = 15, timeout: float = 12.0) -> tuple[list[RawIntelItem], str]:
        if not 1 <= limit <= 100:
            raise ValueError("limit 必须在 1 到 100 之间")
        code = normalize_stock_code(query)
        request = Request(build_search_url(code, limit=limit), headers=self.headers)
        try:
            with urlopen(request, timeout=timeout) as response:
                raw_response = response.read().decode("utf-8", errors="replace")
        except HTTPError as exc:
            raise EastmoneyNewsError(f"东方财富请求失败：HTTP {exc.code}") from exc
        except (URLError, TimeoutError) as exc:
            raise EastmoneyNewsError(f"无法连接东方财富接口：{exc}") from exc
        return parse_response(raw_response, code, limit), raw_response


def save_raw_snapshot(response_text: str, destination: Path) -> None:
    """Save the first successful source response as UTF-8 for offline iteration."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(response_text, encoding="utf-8")


def item_as_dict(item: RawIntelItem) -> dict[str, str]:
    return asdict(item)
