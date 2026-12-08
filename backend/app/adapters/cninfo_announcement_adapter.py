"""Fetch company announcement metadata from CNINFO's public interfaces."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from threading import Lock
from time import monotonic
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from app.adapters.eastmoney_news_adapter import RawIntelItem, normalize_stock_code


STOCKS_URL = "https://www.cninfo.com.cn/new/data/szse_stock.json"
ANNOUNCEMENT_URL = "https://www.cninfo.com.cn/new/hisAnnouncement/query"
SOURCE = "cninfo_announcement"
_stock_map: dict[str, dict[str, str]] = {}
_stock_map_loaded_at = 0.0
_stock_map_lock = Lock()


class CninfoAnnouncementError(RuntimeError):
    """Raised for CNINFO transport or response errors."""


@dataclass(frozen=True)
class Board:
    column: str
    plate: str


def board_for_code(stock_code: str) -> Board:
    code = normalize_stock_code(stock_code)
    if code.startswith("6"):
        return Board("sse", "sh")
    if code.startswith(("0", "2", "3")):
        return Board("szse", "sz")
    if code.startswith(("4", "8", "9")):
        return Board("szse", "bj")
    raise ValueError(f"暂不支持的证券代码：{code}")


def parse_stock_map(text: str) -> dict[str, dict[str, str]]:
    payload = json.loads(text)
    rows = payload.get("stockList") or []
    return {
        row["code"]: {"org_id": row["orgId"], "name": row.get("zwjc", "")}
        for row in rows
        if row.get("code") and row.get("orgId")
    }


def parse_announcements(payload: dict, stock_code: str, limit: int = 15) -> list[RawIntelItem]:
    code = normalize_stock_code(stock_code)
    items: list[RawIntelItem] = []
    for row in payload.get("announcements") or []:
        if row.get("secCode") != code:
            continue
        title = str(row.get("announcementTitle") or row.get("shortTitle") or "").strip()
        timestamp = row.get("announcementTime")
        adjunct = str(row.get("adjunctUrl") or "").strip()
        if not title or not timestamp or not adjunct:
            continue
        published_at = datetime.fromtimestamp(int(timestamp) / 1000, tz=timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M")
        name = str(row.get("secName") or "").strip()
        category = str(row.get("announcementTypeName") or "").strip()
        excerpt = "\n".join(part for part in (title, f"公司：{name}" if name else "", f"公告类别：{category}" if category else "") if part)
        items.append(RawIntelItem(
            stock_code=code,
            source=SOURCE,
            title=title,
            raw_content=excerpt,
            url=f"https://static.cninfo.com.cn/{adjunct.lstrip('/')}",
            published_at=published_at,
        ))
        if len(items) >= limit:
            break
    return items


class CninfoAnnouncementAdapter:
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
        "Referer": "https://www.cninfo.com.cn/",
        "Origin": "https://www.cninfo.com.cn",
        "X-Requested-With": "XMLHttpRequest",
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "Accept": "application/json, text/plain, */*",
    }

    def _get_stock_map(self, timeout: float) -> dict[str, dict[str, str]]:
        global _stock_map, _stock_map_loaded_at
        with _stock_map_lock:
            if _stock_map and monotonic() - _stock_map_loaded_at < 24 * 60 * 60:
                return _stock_map
            try:
                request = Request(STOCKS_URL, headers=self.headers)
                with urlopen(request, timeout=timeout) as response:
                    _stock_map = parse_stock_map(response.read().decode("utf-8", errors="replace"))
                    _stock_map_loaded_at = monotonic()
            except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
                raise CninfoAnnouncementError(f"无法获取巨潮股票映射表：{exc}") from exc
            if not _stock_map:
                raise CninfoAnnouncementError("巨潮股票映射表为空")
            return _stock_map

    def company_info(self, stock_code: str) -> dict[str, str]:
        code = normalize_stock_code(stock_code)
        info = self._get_stock_map(12.0).get(code)
        if not info:
            raise CninfoAnnouncementError(f"巨潮股票映射表中没有代码 {code}")
        return info

    def fetch(self, query: str, limit: int = 15, timeout: float = 12.0) -> tuple[list[RawIntelItem], str]:
        code = normalize_stock_code(query)
        if not 1 <= limit <= 30:
            raise ValueError("巨潮公告查询条数必须在 1 到 30 之间")
        board = board_for_code(code)
        stock = self.company_info(code)
        form = {
            "pageNum": "1", "pageSize": str(min(limit, 30)), "tabName": "fulltext",
            "column": board.column, "stock": f"{code},{stock['org_id']}", "searchkey": "",
            "secid": "", "plate": board.plate, "category": "", "trade": "",
            "seDate": "", "sortName": "", "sortType": "", "isHLtitle": "true",
        }
        request = Request(ANNOUNCEMENT_URL, data=urlencode(form).encode("utf-8"), headers=self.headers, method="POST")
        try:
            with urlopen(request, timeout=timeout) as response:
                raw_response = response.read().decode("utf-8", errors="replace")
        except (HTTPError, URLError, TimeoutError) as exc:
            raise CninfoAnnouncementError(f"巨潮公告查询失败：{exc}") from exc
        try:
            payload = json.loads(raw_response)
        except json.JSONDecodeError as exc:
            raise CninfoAnnouncementError("巨潮返回内容不是有效 JSON") from exc
        return parse_announcements(payload, code, limit), raw_response
