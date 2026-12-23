"""Load simple backend/.env settings without requiring third-party packages."""

from __future__ import annotations

import os
from pathlib import Path


def load_backend_env() -> None:
    env_path = Path(__file__).resolve().parents[1] / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8-sig").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        key, value = key.strip(), value.strip().strip("\"'")
        if key:
            os.environ.setdefault(key, value)


load_backend_env()


def configuration_status() -> dict[str, bool]:
    status = {
        "endpoint": bool(os.getenv("STOCKSCOPE_LLM_ENDPOINT", "").strip()),
        "api_key": bool(os.getenv("STOCKSCOPE_LLM_API_KEY", "").strip()),
        "model": bool(os.getenv("STOCKSCOPE_LLM_MODEL", "").strip()),
    }
    return {**status, "complete": all(status.values())}
