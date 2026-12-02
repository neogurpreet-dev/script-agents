import json

import httpx
import pytest

from script_agents.providers.compat import (
    Message,
    ResponseShapeError,
    build_body,
    chat,
    parse_response,
)

SAMPLE = {
    "choices": [{"message": {"role": "assistant", "content": "Hello!"}, "finish_reason": "stop"}],
    "usage": {"total_tokens": 12},
}


def test_build_body_shape() -> None:
    body = build_body("m", [Message(role="user", content="Hi")], temperature=0.2, max_tokens=50)
    assert body == {
        "model": "m",
        "messages": [{"role": "user", "content": "Hi"}],
        "temperature": 0.2,
        "max_tokens": 50,
    }


def test_parse_response_reads_nested_json() -> None:
    result = parse_response(SAMPLE)
    assert result.text == "Hello!"
    assert result.finish_reason == "stop"
    assert result.total_tokens == 12


def test_parse_response_tolerates_missing_usage() -> None:
    data = {"choices": [{"message": {"content": "x"}}]}
    assert parse_response(data).total_tokens is None


def test_parse_response_explains_wrong_shape() -> None:
    with pytest.raises(ResponseShapeError, match="top-level keys"):
        parse_response({"error": {"message": "nope"}})


def test_chat_sends_auth_header_and_json_body() -> None:
    captured: dict[str, httpx.Request] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["req"] = request
        return httpx.Response(200, json=SAMPLE)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    result = chat(client, "https://api.test/v1/", "secret-key", "m", [Message(role="user", content="Hi")])
    req = captured["req"]
    assert req.method == "POST"
    assert str(req.url) == "https://api.test/v1/chat/completions"
    assert req.headers["authorization"] == "Bearer secret-key"
    assert req.headers["content-type"] == "application/json"
    assert json.loads(req.content)["messages"][0]["content"] == "Hi"
    assert result.text == "Hello!"
