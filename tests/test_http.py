import httpx
import pytest

from script_agents.providers.http import request_with_retry, status_family


def make_client(*responses: httpx.Response | Exception) -> tuple[httpx.Client, list[httpx.Request]]:
    """A client that replays the given responses in order, with no network at all."""
    queue = list(responses)
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    return httpx.Client(transport=httpx.MockTransport(handler)), seen


def test_status_family() -> None:
    assert status_family(200) == "success"
    assert status_family(404).startswith("client error")
    assert status_family(503).startswith("server error")
    with pytest.raises(ValueError):
        status_family(99)


def test_success_first_try() -> None:
    client, seen = make_client(httpx.Response(200, json={"ok": True}))
    r = request_with_retry(client, "GET", "https://x.dev/a", sleep=lambda s: None)
    assert r.json() == {"ok": True}
    assert len(seen) == 1


def test_retries_429_then_succeeds_with_backoff() -> None:
    client, seen = make_client(httpx.Response(429), httpx.Response(503), httpx.Response(200))
    waits: list[float] = []
    r = request_with_retry(client, "GET", "https://x.dev/a", sleep=waits.append)
    assert r.status_code == 200
    assert len(seen) == 3
    assert waits == [1.0, 2.0]  # doubles each time


def test_honours_retry_after_header() -> None:
    client, _ = make_client(httpx.Response(429, headers={"retry-after": "7"}), httpx.Response(200))
    waits: list[float] = []
    request_with_retry(client, "GET", "https://x.dev/a", sleep=waits.append)
    assert waits == [7.0]


def test_does_not_retry_400() -> None:
    client, seen = make_client(httpx.Response(400, json={"error": "bad body"}))
    with pytest.raises(httpx.HTTPStatusError):
        request_with_retry(client, "POST", "https://x.dev/a", sleep=lambda s: None)
    assert len(seen) == 1


def test_gives_up_after_all_tries() -> None:
    client, seen = make_client(*[httpx.Response(500)] * 3)
    with pytest.raises(httpx.HTTPStatusError):
        request_with_retry(client, "GET", "https://x.dev/a", tries=3, sleep=lambda s: None)
    assert len(seen) == 3


def test_retries_timeouts_then_raises() -> None:
    client, seen = make_client(httpx.ReadTimeout("slow"), httpx.ReadTimeout("slow"))
    with pytest.raises(httpx.ReadTimeout):
        request_with_retry(client, "GET", "https://x.dev/a", tries=2, sleep=lambda s: None)
    assert len(seen) == 2
