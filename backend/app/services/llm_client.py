"""Shared OpenAI-compatible JSON client and safe configuration probe."""

import argparse
import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from app.config import configuration_status


class LLMRequestError(RuntimeError):
    """Safe diagnostic containing neither credentials nor upstream response text."""


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request_json(messages: list[dict[str, str]], *, timeout: int, require_reported_model: bool = False) -> tuple[str, dict]:
    if not configuration_status()["complete"]:
        raise LLMRequestError("configuration_incomplete")
    endpoint = os.environ["STOCKSCOPE_LLM_ENDPOINT"].strip()
    model = os.environ["STOCKSCOPE_LLM_MODEL"].strip()
    try:
        url = urlsplit(endpoint)
        if url.scheme != "https" or not url.hostname or url.username or url.password or url.fragment:
            raise ValueError
        path = url.path.rstrip("/")
        if path in ("", "/v1"):
            endpoint = url._replace(path="/v1/chat/completions").geturl()
        body = json.dumps({
            "model": model, "temperature": 0, "response_format": {"type": "json_object"},
            "messages": messages,
        }).encode("utf-8")
        request = Request(endpoint, data=body, method="POST", headers={
            "Authorization": "Bearer " + os.environ["STOCKSCOPE_LLM_API_KEY"].strip(),
            "Content-Type": "application/json",
        })
        with build_opener(NoRedirects()).open(request, timeout=timeout) as response:
            payload = json.load(response)
        content = json.loads(payload["choices"][0]["message"]["content"])
        if not isinstance(content, dict):
            raise ValueError
    except HTTPError as error:
        raise LLMRequestError(f"http_{error.code}") from None
    except TimeoutError:
        raise LLMRequestError("timeout") from None
    except URLError as error:
        reason = "timeout" if isinstance(error.reason, TimeoutError) else "transport_failed"
        raise LLMRequestError(reason) from None
    except OSError:
        raise LLMRequestError("transport_failed") from None
    except (ValueError, KeyError, TypeError, IndexError):
        raise LLMRequestError("invalid_endpoint_or_response") from None
    returned_model = payload.get("model")
    if require_reported_model and not (isinstance(returned_model, str) and returned_model.strip()):
        raise LLMRequestError("missing_provider_model")
    return (returned_model if isinstance(returned_model, str) and returned_model else model), content


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe", action="store_true", help="Send one real minimal JSON request.")
    args = parser.parse_args()
    status = configuration_status()
    print(json.dumps(status))
    if not args.probe:
        return 0
    try:
        _, result = request_json(
            [{"role": "user", "content": 'Return only this JSON object: {"ok": true}'}],
            timeout=30,
        )
        if result.get("ok") is not True:
            raise LLMRequestError("unexpected_probe_content")
    except LLMRequestError as error:
        print(json.dumps({"probe": "failed", "reason": str(error)}))
        return 1
    print(json.dumps({"probe": "passed", "http": "success", "json_parsed": True}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
