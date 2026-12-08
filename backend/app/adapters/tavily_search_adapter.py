"""Optional Tavily news search adapter; API calls happen only on manual fetch."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone, timedelta
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.config import load_backend_env
from app.adapters.cninfo_announcement_adapter import CninfoAnnouncementAdapter
from app.adapters.eastmoney_news_adapter import RawIntelItem, normalize_stock_code


TAVILY_URL = "https://api.tavily.com/search"
SOURCE = "tavily_search"
load_backend_env()


class TavilySearchError(RuntimeError):
    """Raised when optional Tavily search cannot be completed."""


def parse_search_results(payload: dict, stock_code: str, limit: int = 8) -> list[RawIntelItem]:
    code = normalize_stock_code(stock_code)
    tz_shanghai = timezone(timedelta(hours=8))
    items = []
    for result in payload.get("results") or []:
        title = str(result.get("title") or "").strip()
        url = str(result.get("url") or "").strip()
        content = str(result.get("content") or "").strip()
        if not title or not url or not content:
            continue
        pubdate = result.get("published_date")
        try:
            published_at = datetime.fromisoformat(str(pubdate).replace("Z", "+00:00")).astimezone(tz_shanghai).strftime("%Y-%m-%d %H:%M")
        except (ValueError, TypeError):
            published_at = datetime.now(tz_shanghai).strftime("%Y-%m-%d %H:%M")
        items.append(RawIntelItem(code, SOURCE, title, content, url, published_at))
        if len(items) >= limit:
            break
    return items


class TavilySearchAdapter:
    def __init__(self, api_key: str | None = None, cninfo_adapter: CninfoAnnouncementAdapter | None = None) -> None:
        self.api_key = (api_key if api_key is not None else os.getenv("TAVILY_API_KEY", "")).strip()
        self.cninfo_adapter = cninfo_adapter or CninfoAnnouncementAdapter()

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def fetch(self, query: str, limit: int = 8, timeout: float = 20.0) -> tuple[list[RawIntelItem], str]:
        if not self.configured:
            raise TavilySearchError("未配置 TAVILY_API_KEY，已跳过全网热点搜索；东方财富和巨潮来源不受影响")
        code = normalize_stock_code(query)
        info = self.cninfo_adapter.company_info(code)
        company_name = info.get("name", "")
        search_query = f"{code} {company_name} A股 最新新闻".strip()
        body = json.dumps({
            "query": search_query,
            "topic": "news",
            "time_range": "week",
            "search_depth": "basic",
            "max_results": min(max(limit, 1), 10),
            "include_answer": False,
            "include_raw_content": False,
        }).encode("utf-8")
        request = Request(TAVILY_URL, data=body, method="POST", headers={
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "StockScope/1.0",
        })
        try:
            with urlopen(request, timeout=timeout) as response:
                raw_response = response.read().decode("utf-8", errors="replace")
        except HTTPError as exc:
            raise TavilySearchError(f"Tavily 搜索请求失败：HTTP {exc.code}") from exc
        except (URLError, TimeoutError) as exc:
            raise TavilySearchError(f"无法连接 Tavily 搜索 API：{exc}") from exc
        try:
            payload = json.loads(raw_response)
        except json.JSONDecodeError as exc:
            raise TavilySearchError("Tavily 返回内容不是有效 JSON") from exc

        return parse_search_results(payload, code, limit), raw_response
