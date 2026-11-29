"""Lab 6: a careful HTTP call: timeout, status check, retry with backoff.

Guide 01, sections 5, 7, 8 and 9. Every agent in the project will call the
network through this one function, so mistakes get fixed in one place.
"""

import time
from collections.abc import Callable
from typing import Any

import httpx

RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})


def status_family(code: int) -> str:
    """Name the family of a status code: success, redirect, your fault, their fault."""
    if 100 <= code < 200:
        return "informational"
    if 200 <= code < 300:
        return "success"
    if 300 <= code < 400:
        return "redirect"
    if 400 <= code < 500:
        return "client error (your request is wrong)"
    if 500 <= code < 600:
        return "server error (their side failed)"
    raise ValueError(f"not an HTTP status code: {code}")


def _retry_after_seconds(response: httpx.Response) -> float | None:
    """Read the Retry-After header when it is a plain number of seconds."""
    raw = response.headers.get("retry-after")
    if raw is None:
        return None
    try:
        return max(0.0, float(raw))
    except ValueError:
        return None


def request_with_retry(
    client: httpx.Client,
    method: str,
    url: str,
    *,
    tries: int = 4,
    base_delay: float = 1.0,
    sleep: Callable[[float], None] = time.sleep,
    **kwargs: Any,
) -> httpx.Response:
    """Send a request and retry only when waiting could fix the problem.

    Retried: timeouts, network errors, 429 and 5xx (honouring Retry-After).
    Not retried: other 4xx. Those mean your request is wrong, so repeating
    it only wastes quota. They raise httpx.HTTPStatusError straight away.
    """
    if tries < 1:
        raise ValueError("tries must be at least 1")
    for attempt in range(tries):
        is_last = attempt == tries - 1
        try:
            response = client.request(method, url, **kwargs)
        except httpx.TransportError:  # includes timeouts and connection errors
            if is_last:
                raise
            sleep(base_delay * 2**attempt)
            continue
        if response.status_code in RETRYABLE_STATUS and not is_last:
            wait = _retry_after_seconds(response)
            sleep(wait if wait is not None else base_delay * 2**attempt)
            continue
        response.raise_for_status()
        return response
    raise AssertionError("unreachable")  # the loop always returns or raises
