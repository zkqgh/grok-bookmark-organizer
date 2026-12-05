"""Small JSON HTTP helper with retries for 429 and 5xx.

Both the xAI client and the optional X bookmarks client use this so rate-limit
handling lives in one place.
"""

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

from bookmark_organizer.errors import AppError, HttpStatusError, TransientError

SendFunc = Callable[[str, str, dict[str, str], str | None, float], tuple[int, dict, str]]

# Status codes that usually succeed if we wait and try again.
_RETRY_STATUSES = {408, 429, 500, 502, 503, 504}


def request_json(
    method: str,
    url: str,
    *,
    headers: dict[str, str],
    payload: dict | None = None,
    timeout: float = 60,
    max_retries: int = 2,
    sleep: Callable[[float], None] = time.sleep,
    send: SendFunc | None = None,
) -> Any:
    """Send one JSON request. Retry rate limits and server errors.

    ``max_retries`` is the number of *extra* attempts after the first try.
    """
    sender = send or urllib_send
    body = None if payload is None else json.dumps(payload, ensure_ascii=False)
    last_error: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            status, response_headers, text = sender(method, url, headers, body, timeout)
        except TransientError as exc:
            last_error = exc
            if attempt >= max_retries:
                break
            sleep(_backoff(attempt, None))
            continue
        if status in _RETRY_STATUSES:
            delay = _retry_after(response_headers)
            snippet = " ".join(text.split())[:200]
            last_error = AppError(f"HTTP {status}: {snippet}")
            if attempt >= max_retries:
                break
            sleep(_backoff(attempt, delay))
            continue
        if status >= 400:
            raise HttpStatusError(status, text, _friendly_http_error(status, text, url))
        if not text:
            return {}
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise AppError(f"Response was not JSON (HTTP {status}).") from exc
    raise AppError(f"Request failed after {max_retries + 1} attempts: {last_error}")


def urllib_send(
    method: str,
    url: str,
    headers: dict[str, str],
    body: str | None,
    timeout: float,
) -> tuple[int, dict, str]:
    data = None if body is None else body.encode("utf-8")
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
            return response.status, _header_map(response.headers), raw
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        return exc.code, _header_map(exc.headers), raw
    except urllib.error.URLError as exc:
        reason = getattr(exc, "reason", exc)
        raise TransientError(f"Network error calling {url}: {reason}") from exc


def _header_map(headers: object) -> dict[str, str]:
    if headers is None:
        return {}
    items = headers.items() if hasattr(headers, "items") else []
    return {str(key): str(value) for key, value in items}


def _retry_after(headers: dict) -> float | None:
    value = None
    for key, raw in headers.items():
        if str(key).lower() == "retry-after":
            value = str(raw).strip()
            break
    if value is None:
        return None
    try:
        return float(value)
    except ValueError:
        return None


def _backoff(attempt: int, retry_after: float | None) -> float:
    if retry_after is not None:
        return max(0.0, min(retry_after, 30.0))
    return float(min(2**attempt, 30))


def _friendly_http_error(status: int, body: str, url: str) -> str:
    snippet = " ".join(body.split())[:300]
    host = urllib.parse.urlparse(url).netloc
    if status in (401, 403) and "x.ai" in host:
        return (
            f"xAI API returned {status}. Check that XAI_API_KEY is set and can call "
            f"this model. Response: {snippet}"
        )
    if status in (401, 403) and ("x.com" in host or "twitter.com" in host):
        return (
            f"X API returned {status}. Bookmarks need a user-context OAuth 2.0 "
            "access token with bookmark.read, tweet.read, and users.read. "
            f"An app-only bearer token cannot read bookmarks. Response: {snippet}"
        )
    return f"HTTP {status} from {host}: {snippet}"
