"""Launch the local MOCK_PROVIDER browser regression with temporary storage."""

from collections import Counter
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import os
from pathlib import Path
import socket
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
from time import sleep
from unittest.mock import patch
from urllib.request import urlopen

from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from app.adapters.market_data_adapter import MarketSourceError
from app.services import market_requests
from market_stage4_harness import isolated_application
from test_market_data import quote_sample


class QuoteScenario:
    def __init__(self, source, calls):
        self.source, self.calls = source, calls

    def quote(self, symbol, exchange):
        key = self.source, symbol
        self.calls[key] += 1
        count = self.calls[key]
        if symbol == "000001" or (self.source == "sina_quote" and count == 2):
            raise TimeoutError("injected quote timeout")
        sina = self.source == "sina_quote"
        quote = quote_sample(0 if sina else 2)
        now = datetime.now(timezone.utc)
        as_of = now - timedelta(seconds=2)
        price = 1545 if not sina else (1543 if count == 1 else 1547)
        return quote.model_copy(update=dict(
            open=Decimal(1540), low=Decimal(1530), high=Decimal(1550),
            close=Decimal(price), prev_close=Decimal(1542), as_of=as_of,
            timestamp=as_of, fetched_at=now,
        ))


class DisabledHistory:
    def daily(self, *args):
        raise MarketSourceError("history disabled in browser acceptance")

    minutes = daily


def wait_for_http(url):
    for _ in range(100):
        try:
            with urlopen(url, timeout=1):
                return
        except OSError:
            sleep(0.15)
    raise RuntimeError(f"Local service did not start at {url}")


def free_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def run():
    root = Path(__file__).resolve().parents[2]
    chrome = os.environ.get("STOCKSCOPE_TEST_CHROME", r"C:\Program Files\Google\Chrome\Application\chrome.exe")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    calls = Counter()
    vite_code = """
import { createServer } from 'vite';
const server = await createServer({
  cacheDir: process.argv[1],
  server: { host: '127.0.0.1', port: Number(process.argv[2]), strictPort: true },
});
await server.listen();
"""
    with TemporaryDirectory() as directory, isolated_application() as (app, market), socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        backend = f"http://127.0.0.1:{listener.getsockname()[1]}"
        vite_port, cdp_port = free_port(), free_port()
        frontend = f"http://127.0.0.1:{vite_port}"
        cdp = f"http://127.0.0.1:{cdp_port}"
        app.add_middleware(CORSMiddleware, allow_origins=[frontend], allow_methods=["GET"])
        with patch.dict(os.environ, {"STOCKSCOPE_MARKET_DATA_ENABLED": "false"}), patch.multiple(
            market, _primary=QuoteScenario("sina_quote", calls), _backup=QuoteScenario("tencent_quote", calls),
            _history=DisabledHistory(),
        ), patch.object(market_requests, "market_data_enabled", return_value=True), patch.object(
            market_requests, "market_session", return_value="trading",
        ):
            server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
            thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
            thread.start()
            processes = []
            try:
                wait_for_http(backend + "/api/v1/health")
                processes.append(subprocess.Popen(
                    ["node", "--input-type=module", "-e", vite_code, directory + "/vite", str(vite_port)],
                    cwd=root / "frontend", env={**os.environ, "VITE_API_BASE_URL": backend + "/api/v1"},
                    creationflags=flags,
                ))
                wait_for_http(frontend)
                processes.append(subprocess.Popen(
                    [chrome, "--headless=new", "--no-sandbox", "--disable-background-networking", "--no-first-run",
                     f"--remote-debugging-port={cdp_port}", f"--user-data-dir={directory}/chrome", "about:blank"],
                    creationflags=flags, stderr=subprocess.DEVNULL,
                ))
                wait_for_http(cdp + "/json")
                subprocess.run(
                    ["node", "frontend/tests/browser-intraday.mjs", cdp, frontend, backend],
                    cwd=root, check=True, timeout=175,
                )
                print("MOCK_PROVIDER calls", dict(calls))
                with market._store._connect() as db:
                    print("MOCK_PROVIDER stored", [tuple(row) for row in db.execute(
                        "SELECT symbol, source, count(*) FROM stock_quote_snapshots GROUP BY symbol, source"
                    )])
            finally:
                for process in reversed(processes):
                    if process.poll() is None:
                        process.terminate()
                        process.wait(timeout=10)
                server.should_exit = True
                thread.join(timeout=10)


if __name__ == "__main__":
    run()
