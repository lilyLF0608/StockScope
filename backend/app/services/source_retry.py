"""Small bounded retry helper for transient upstream connection failures."""

from __future__ import annotations

import logging
import socket
import ssl
import time
from typing import Callable, TypeVar
from urllib.error import HTTPError


T = TypeVar("T")
TRANSIENT_HTTP_STATUSES = {429, 502, 503}
logger = logging.getLogger(__name__)


class RetryExhaustedError(RuntimeError):
    def __init__(self, original: Exception, retries: int) -> None:
        super().__init__(str(original))
        self.original = original
        self.retries = retries


def _exception_chain(error: BaseException):
    seen: set[int] = set()
    pending: list[BaseException] = [error]
    while pending:
        current = pending.pop(0)
        if id(current) in seen:
            continue
        seen.add(id(current))
        yield current
        for nested in (current.__cause__, current.__context__, getattr(current, "reason", None)):
            if isinstance(nested, BaseException) and id(nested) not in seen:
                pending.append(nested)


def is_transient_error(error: BaseException) -> bool:
    for current in _exception_chain(error):
        if isinstance(current, HTTPError) and current.code in TRANSIENT_HTTP_STATUSES:
            return True
        if isinstance(current, (TimeoutError, socket.timeout, ConnectionError, BrokenPipeError, ssl.SSLError)):
            return True
        message = str(current).upper()
        if "UNEXPECTED_EOF_WHILE_READING" in message or "EOF OCCURRED IN VIOLATION OF PROTOCOL" in message:
            return True
    return False


def _retry_after(error: BaseException) -> float | None:
    for current in _exception_chain(error):
        if isinstance(current, HTTPError) and current.headers:
            value = current.headers.get("Retry-After")
            if value:
                try:
                    return max(0.0, float(value))
                except ValueError:
                    return None
    return None


def retry_call(
    operation: Callable[[], T],
    *,
    source: str,
    stock_code: str,
    max_attempts: int = 3,
    base_delay: float = 0.25,
    max_delay: float = 2.0,
    sleep: Callable[[float], None] = time.sleep,
) -> tuple[T, int]:
    """Call an operation with bounded exponential backoff; never alters TLS verification."""
    if max_attempts < 1:
        raise ValueError("max_attempts must be at least 1")
    retries = 0
    for attempt in range(1, max_attempts + 1):
        try:
            return operation(), retries
        except Exception as exc:
            if not is_transient_error(exc):
                raise
            if attempt >= max_attempts:
                raise RetryExhaustedError(exc, retries) from exc
            retries += 1
            delay = min(max_delay, base_delay * (2 ** (attempt - 1)))
            retry_after = _retry_after(exc)
            if retry_after is not None:
                delay = min(max_delay, retry_after)
            logger.warning(
                "intel_source_retry source=%s stock_code=%s attempt=%s/%s delay_seconds=%.2f error_type=%s error=%s",
                source, stock_code, attempt, max_attempts, delay, type(exc).__name__, exc,
            )
            sleep(delay)
    raise RuntimeError("unreachable retry state")
