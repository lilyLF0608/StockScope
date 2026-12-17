"""SQLite persistence for raw and cleaned stock-intel records."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
import os
from pathlib import Path
from typing import Iterable
from uuid import uuid4


_PROJECT_DB_PATH = Path(__file__).resolve().parents[2] / "data" / "stock_intel.db"
DEFAULT_DB_PATH = Path(os.getenv("STOCKSCOPE_DB_PATH", str(_PROJECT_DB_PATH))).expanduser()


def _require_railway_volume(db_path: Path) -> None:
    """Prevent a missing Railway mount from becoming a new empty database."""
    railway_environment = any(os.getenv(name) for name in (
        "RAILWAY_ENVIRONMENT", "RAILWAY_PROJECT_ID", "RAILWAY_SERVICE_ID",
    ))
    if not railway_environment:
        return

    volume_path = Path("/app/data")
    if db_path.resolve().parent != volume_path.resolve() or not volume_path.is_mount():
        raise RuntimeError("Railway persistent volume is missing or database path is outside /app/data")


class IntelStore:
    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)
        if self.db_path.resolve() == DEFAULT_DB_PATH.resolve():
            _require_railway_volume(self.db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @contextmanager
    def _connect(self):
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS stock_intel (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    stock_code TEXT NOT NULL,
                    source TEXT NOT NULL,
                    title TEXT NOT NULL,
                    raw_content TEXT NOT NULL,
                    clean_content TEXT NOT NULL,
                    url TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    published_at TEXT NOT NULL,
                    fetched_at TEXT NOT NULL
                )
            """)
            connection.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_stock_intel_content_hash ON stock_intel(content_hash)")
            connection.execute("""
                CREATE TABLE IF NOT EXISTS intel_fetch_runs (
                    run_id TEXT PRIMARY KEY,
                    stock_code TEXT NOT NULL,
                    trigger TEXT NOT NULL,
                    status TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    ended_at TEXT,
                    fetched INTEGER NOT NULL DEFAULT 0,
                    inserted INTEGER NOT NULL DEFAULT 0,
                    skipped INTEGER NOT NULL DEFAULT 0,
                    errors_json TEXT NOT NULL DEFAULT '[]'
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS intel_fetch_sources (
                    run_id TEXT NOT NULL,
                    source TEXT NOT NULL,
                    status TEXT NOT NULL,
                    started_at TEXT,
                    ended_at TEXT,
                    fetched INTEGER NOT NULL DEFAULT 0,
                    inserted INTEGER NOT NULL DEFAULT 0,
                    skipped INTEGER NOT NULL DEFAULT 0,
                    retries INTEGER NOT NULL DEFAULT 0,
                    error TEXT,
                    PRIMARY KEY (run_id, source),
                    FOREIGN KEY (run_id) REFERENCES intel_fetch_runs(run_id) ON DELETE CASCADE
                )
            """)

    def create_fetch_run(self, stock_code: str, trigger: str, sources: Iterable[str]) -> str:
        import json

        run_id = str(uuid4())
        started_at = datetime.now(timezone.utc).isoformat()
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO intel_fetch_runs (run_id, stock_code, trigger, status, started_at) VALUES (?, ?, ?, ?, ?)",
                (run_id, stock_code, trigger, "running", started_at),
            )
            for source in sources:
                connection.execute(
                    "INSERT INTO intel_fetch_sources (run_id, source, status) VALUES (?, ?, ?)",
                    (run_id, source, "pending"),
                )
        return run_id

    def start_fetch_source(self, run_id: str, source: str, started_at: str) -> None:
        with self._connect() as connection:
            connection.execute(
                "UPDATE intel_fetch_sources SET status = ?, started_at = ? WHERE run_id = ? AND source = ?",
                ("running", started_at, run_id, source),
            )

    def finish_fetch_source(self, run_id: str, result: dict[str, object]) -> None:
        with self._connect() as connection:
            connection.execute("""
                UPDATE intel_fetch_sources SET status = ?, started_at = ?, ended_at = ?, fetched = ?, inserted = ?,
                    skipped = ?, retries = ?, error = ? WHERE run_id = ? AND source = ?
            """, (
                result["status"], result["started_at"], result["ended_at"], result["fetched"],
                result["inserted"], result["skipped"], result["retries"], result["error"],
                run_id, result["source"],
            ))

    def finish_fetch_run(self, run_id: str, summary: dict[str, object]) -> None:
        import json

        with self._connect() as connection:
            connection.execute("""
                UPDATE intel_fetch_runs SET status = ?, ended_at = ?, fetched = ?, inserted = ?, skipped = ?, errors_json = ?
                WHERE run_id = ?
            """, (
                summary["status"], summary["ended_at"], summary["fetched"], summary["inserted"],
                summary["skipped"], json.dumps(summary["errors"], ensure_ascii=False), run_id,
            ))

    def get_fetch_run(self, run_id: str) -> dict[str, object] | None:
        import json

        with self._connect() as connection:
            run = connection.execute("SELECT * FROM intel_fetch_runs WHERE run_id = ?", (run_id,)).fetchone()
            if run is None:
                return None
            sources = connection.execute(
                "SELECT source, status, started_at, ended_at, fetched, inserted, skipped, retries, error FROM intel_fetch_sources WHERE run_id = ? ORDER BY source",
                (run_id,),
            ).fetchall()
        result = dict(run)
        result["errors"] = json.loads(result.pop("errors_json"))
        result["source_results"] = [dict(source) for source in sources]
        return result

    def insert_items(self, items: Iterable[dict[str, str]]) -> tuple[int, int]:
        """Insert prepared items idempotently; return (inserted, skipped)."""
        inserted = skipped = 0
        fetched_at = datetime.now(timezone.utc).isoformat()
        with self._connect() as connection:
            for item in items:
                cursor = connection.execute("""
                    INSERT OR IGNORE INTO stock_intel
                    (stock_code, source, title, raw_content, clean_content, url,
                     content_hash, published_at, fetched_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    item["stock_code"], item["source"], item["title"], item["raw_content"],
                    item["clean_content"], item["url"], item["content_hash"],
                    item["published_at"], fetched_at,
                ))
                if cursor.rowcount:
                    inserted += 1
                else:
                    skipped += 1
        return inserted, skipped

    def list_items(self, stock_code: str | None = None) -> list[dict[str, object]]:
        with self._connect() as connection:
            if stock_code:
                rows = connection.execute(
                    "SELECT * FROM stock_intel WHERE stock_code = ? ORDER BY published_at DESC, id DESC",
                    (stock_code,),
                ).fetchall()
            else:
                rows = connection.execute("SELECT * FROM stock_intel ORDER BY published_at DESC, id DESC").fetchall()
        return [dict(row) for row in rows]
