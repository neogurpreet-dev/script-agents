import pytest

from script_agents.providers.urls import build_url, dissect


def test_dissect_full_url() -> None:
    p = dissect("https://api.example.com:8443/v1/search?topic=sleep&limit=5")
    assert (p.scheme, p.host, p.port, p.path) == ("https", "api.example.com", 8443, "/v1/search")
    assert p.query == {"topic": ["sleep"], "limit": ["5"]}


def test_dissect_fills_default_port() -> None:
    assert dissect("https://example.com/").port == 443
    assert dissect("http://example.com/").port == 80


def test_dissect_rejects_relative() -> None:
    with pytest.raises(ValueError):
        dissect("/just/a/path")


def test_build_url_encodes_special_characters() -> None:
    url = build_url("https://x.dev/", "search", {"q": "hello world & more", "n": 3})
    assert url == "https://x.dev/search?q=hello+world+%26+more&n=3"


def test_build_url_without_params() -> None:
    assert build_url("https://x.dev", "/a/b") == "https://x.dev/a/b"
