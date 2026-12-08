"""Opt-in periodic refresh for configured A-share stocks."""

from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime, timezone

from app.config import load_backend_env
from app.adapters.cninfo_announcement_adapter import CninfoAnnouncementAdapter
from app.adapters.eastmoney_news_adapter import EastmoneyNewsAdapter
from app.services.intel_fetch import IntelFetchService
from app.services.intel_store import IntelStore


logger = logging.getLogger(__name__)
load_backend_env()


class IntelScheduler:
    def __init__(self) -> None:
        self.enabled = os.getenv("INTEL_SCHEDULER_ENABLED", "false").lower() in {"1", "true", "yes", "on"}
        self.interval_seconds = max(60, int(os.getenv("INTEL_SCHEDULER_INTERVAL_SECONDS", "300")))
        self.stock_codes = [code.strip() for code in os.getenv("INTEL_SCHEDULER_CODES", "600519,300750,601318,000333,000001").split(",") if code.strip()]
        self.last_run_at: str | None = None
        self.last_inserted = 0
        self.last_error: str | None = None
        self.last_run_id: str | None = None
        self.last_status: str | None = None
        self.last_source_results: list[dict[str, object]] = []
        self._task: asyncio.Task | None = None
        self._store = IntelStore()
        self._eastmoney = EastmoneyNewsAdapter()
        self._cninfo = CninfoAnnouncementAdapter()
        self._tavily = None
        self._fetch_service = IntelFetchService(self._store)

    def start(self) -> None:
        if self.enabled and self._task is None:
            self._task = asyncio.create_task(self._run_loop(), name="stock-intel-scheduler")
            logger.info("Stock intel scheduler enabled: interval=%ss codes=%s", self.interval_seconds, self.stock_codes)

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _run_loop(self) -> None:
        while True:
            await asyncio.sleep(self.interval_seconds)
            try:
                self.last_inserted = await asyncio.to_thread(self.run_once)
                self.last_run_at = datetime.now(timezone.utc).isoformat()
            except Exception as exc:  # keep the periodic loop alive on transient source failures
                self.last_run_at = datetime.now(timezone.utc).isoformat()
                self.last_error = str(exc)
                logger.exception("Scheduled stock intel refresh failed")

    def run_once(self) -> int:
        inserted_total = 0
        errors = []
        for raw_code in self.stock_codes:
            result = self._fetch_service.run(raw_code, [
                ("eastmoney_news", self._eastmoney),
                ("cninfo_announcement", self._cninfo),
                ("tavily_search", self._tavily, "定时抓取不调用 Tavily，仅手动抓取触发"),
            ], trigger="scheduled", limit=15)
            inserted_total += int(result["inserted"])
            self.last_run_id = str(result["run_id"])
            self.last_status = str(result["status"])
            self.last_source_results = result["source_results"]
            errors.extend(f"{raw_code}: {message}" for message in result["errors"] if "定时抓取不调用 Tavily" not in message)
        self.last_error = "; ".join(errors) if errors else None
        self.last_inserted = inserted_total
        self.last_run_at = datetime.now(timezone.utc).isoformat()
        return inserted_total

    def status(self) -> dict[str, object]:
        return {
            "enabled": self.enabled,
            "interval_seconds": self.interval_seconds,
            "stock_codes": self.stock_codes,
            "last_run_at": self.last_run_at,
            "last_inserted": self.last_inserted,
            "last_error": self.last_error,
            "last_run_id": self.last_run_id,
            "last_status": self.last_status,
            "last_source_results": self.last_source_results,
        }


intel_scheduler = IntelScheduler()
