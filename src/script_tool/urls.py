"""Lab 1: take a URL apart and build one safely.

Guide 01, section 3 (URLs). Pure functions: no network, easy to test.
"""

from dataclasses import dataclass
from urllib.parse import parse_qs, urlencode, urlsplit

DEFAULT_PORTS = {"http": 80, "https": 443}


@dataclass(frozen=True)
class UrlParts:
    scheme: str
    host: str
    port: int
    path: str
    query: dict[str, list[str]]


def dissect(url: str) -> UrlParts:
    """Split a URL into scheme, host, port, path and query.

    The port is filled in from the scheme when the URL leaves it out.
    """
    parts = urlsplit(url)
    if not parts.scheme or not parts.hostname:
        raise ValueError(f"not an absolute URL: {url!r}")
    port = parts.port or DEFAULT_PORTS.get(parts.scheme)
    if port is None:
        raise ValueError(f"unknown scheme {parts.scheme!r} and no port given")
    return UrlParts(
        scheme=parts.scheme,
        host=parts.hostname,
        port=port,
        path=parts.path or "/",
        query=parse_qs(parts.query),
    )


def build_url(base: str, path: str, params: dict[str, str | int] | None = None) -> str:
    """Join a base URL, a path and query parameters.

    Special characters in params are percent-encoded for you,
    so a space becomes '+' and '&' becomes '%26'.
    """
    base = base.rstrip("/")
    path = "/" + path.lstrip("/")
    url = base + path
    if params:
        url += "?" + urlencode(params)
    return url
