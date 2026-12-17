from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType
from unittest.mock import patch
import sys

from app.services.intel_store import IntelStore
from app.services.market_store import MarketStore


@contextmanager
def isolated_application():
    with TemporaryDirectory() as directory:
        path = Path(directory) / "stockscope.db"
        original = IntelStore.__init__
        config = ModuleType("app.config")
        config.load_backend_env = lambda: None
        with patch.dict(sys.modules, {"app.config": config}), patch.object(
            IntelStore, "__init__", lambda store, db_path=path: original(store, db_path),
        ):
            from app.main import app, intel_scheduler
            from app.routers import market
            from app.services.market_requests import MarketRequests
            with patch.object(market, "_store", MarketStore(path)), patch.object(
                market, "_requests", MarketRequests(),
            ), patch.object(intel_scheduler, "start"), patch.object(intel_scheduler, "stop"):
                yield app, market


if __name__ == "__main__":
    import uvicorn
    from datetime import datetime, timezone
    from akshare.utils import http

    with isolated_application() as (app, market):
        original_get = http.get
        def measured_get(url, *args, **kwargs):
            from urllib.parse import urlsplit
            host = urlsplit(url).hostname
            if host not in {"finance.sina.com.cn", "stock.finance.sina.com.cn", "quotes.sina.cn"}:
                raise RuntimeError("unexpected integration host")
            if "var%20_" in url:
                raise RuntimeError("integration does not use minute retries")
            start = datetime.now(timezone.utc)
            response = original_get(url, *args, timeout=(5, 7), allow_redirects=False, **kwargs)
            print("INTEGRATION", start.isoformat(), host, response.status_code, flush=True)
            response.raise_for_status()
            return response

        original_transport = market._primary.transport
        def measured_quote(request, timeout):
            print("INTEGRATION", datetime.now(timezone.utc).isoformat(), request.host, request.selector, flush=True)
            return original_transport(request, timeout)

        with patch.object(http, "get", measured_get), patch.object(
            market._primary, "transport", measured_quote,
        ), patch.object(market._backup, "transport", measured_quote):
            uvicorn.run(app, host="127.0.0.1", port=8000, log_level="info")
