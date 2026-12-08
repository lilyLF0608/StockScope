"""Shared per-source fetch, retry, persistence and audit logic."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Callable, Iterable

from app.adapters.eastmoney_news_adapter import normalize_stock_code
from app.services.intel_cleaner import prepare_item
from app.services.intel_store import IntelStore
from app.services.source_retry import RetryExhaustedError, retry_call


logger = logging.getLogger(__name__)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class IntelFetchService:
    """Execute each configured source independently and persist a durable audit run."""

    def __init__(self, store: IntelStore, *, max_attempts: int = 3, retry_sleep: Callable[[float], None] | None = None) -> None:
        self.store = store
        self.max_attempts = max_attempts
        self.retry_sleep = retry_sleep

    def run(self, query: str, sources: Iterable[tuple[str, Any] | tuple[str, Any, str]], *, trigger: str = "manual", limit: int = 15) -> dict[str, Any]:
        stock_code = normalize_stock_code(query)
        source_list = [(entry[0], entry[1], entry[2] if len(entry) > 2 else None) for entry in sources]
        run_id = self.store.create_fetch_run(stock_code, trigger, [source for source, _adapter, _skip_reason in source_list])
        results: list[dict[str, Any]] = []

        for source, adapter, skip_reason in source_list:
            started_at = utc_now()
            self.store.start_fetch_source(run_id, source, started_at)
            fetched = inserted = skipped = retries = 0
            error_message: str | None = None
            status = "success"
            if adapter is None:
                status = "skipped"
                error_message = skip_reason or "数据源未配置"
            else:
                try:
                    operation = lambda: adapter.fetch(stock_code, limit=limit)
                    if self.retry_sleep is None:
                        (raw_items, _raw_response), retries = retry_call(
                            operation, source=source, stock_code=stock_code, max_attempts=self.max_attempts,
                        )
                    else:
                        (raw_items, _raw_response), retries = retry_call(
                            operation, source=source, stock_code=stock_code, max_attempts=self.max_attempts,
                            sleep=self.retry_sleep,
                        )
                    fetched = len(raw_items)
                    prepared: list[dict[str, str]] = []
                    prepare_errors = []
                    for raw_item in raw_items:
                        try:
                            prepared.append(prepare_item(raw_item))
                        except Exception as exc:
                            prepare_errors.append(f"{type(exc).__name__}: {exc}")
                    if prepared:
                        inserted, skipped = self.store.insert_items(prepared)
                    if prepare_errors:
                        status = "partial" if prepared else "failed"
                        error_message = "部分记录清洗失败：" + "; ".join(prepare_errors[:5])
                except Exception as exc:
                    status = "failed"
                    if isinstance(exc, RetryExhaustedError):
                        retries = exc.retries
                        error_message = f"{type(exc.original).__name__}: {exc.original}"
                    else:
                        error_message = f"{type(exc).__name__}: {exc}"
            ended_at = utc_now()
            result = {
                "source": source,
                "status": status,
                "started_at": started_at,
                "ended_at": ended_at,
                "fetched": fetched,
                "inserted": inserted,
                "skipped": skipped,
                "retries": retries,
                "error": error_message,
            }
            self.store.finish_fetch_source(run_id, result)
            results.append(result)
            logger.log(
                logging.INFO if status == "success" else logging.WARNING,
                "intel_source_result run_id=%s trigger=%s stock_code=%s source=%s status=%s started_at=%s ended_at=%s fetched=%s inserted=%s skipped=%s retries=%s error=%s",
                run_id, trigger, stock_code, source, status, started_at, ended_at,
                fetched, inserted, skipped, retries, error_message,
            )

        successful = sum(result["status"] == "success" for result in results)
        partial = sum(result["status"] == "partial" for result in results)
        failed = sum(result["status"] == "failed" for result in results)
        skipped_sources = sum(result["status"] == "skipped" for result in results)
        if failed == 0 and partial == 0 and skipped_sources == 0:
            overall_status = "success"
        elif successful + partial > 0:
            overall_status = "partial"
        elif failed == 0 and skipped_sources:
            overall_status = "skipped"
        else:
            overall_status = "failed"
        errors = [f"{result['source']}：{result['error']}" for result in results if result["error"]]
        summary = {
            "run_id": run_id,
            "stock_code": stock_code,
            "trigger": trigger,
            "status": overall_status,
            "started_at": min((result["started_at"] for result in results), default=utc_now()),
            "ended_at": utc_now(),
            "source_results": results,
            "fetched": sum(result["fetched"] for result in results),
            "inserted": sum(result["inserted"] for result in results),
            "skipped": sum(result["skipped"] for result in results),
            "errors": errors,
        }
        self.store.finish_fetch_run(run_id, summary)
        logger.info(
            "intel_fetch_run run_id=%s trigger=%s stock_code=%s status=%s sources=%s fetched=%s inserted=%s skipped=%s",
            run_id, trigger, stock_code, overall_status, len(results), summary["fetched"], summary["inserted"], summary["skipped"],
        )
        return summary
