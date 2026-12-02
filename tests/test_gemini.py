import json

import httpx

from script_agents.providers.base import Message
from script_agents.providers.gemini import GEMINI_BASE_URL, GeminiProvider

SAMPLE = {
    "choices": [{"message": {"role": "assistant", "content": "Hi there"}, "finish_reason": "stop"}],
    "usage": {"total_tokens": 9},
}


def make(handler):
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return GeminiProvider(client, api_key="test-key", model="some-model")


def test_gemini_uses_the_openai_compatible_endpoint() -> None:
    assert GEMINI_BASE_URL.startswith("https://generativelanguage.googleapis.com/")
    assert GEMINI_BASE_URL.endswith("/")


def test_gemini_sends_key_model_and_messages() -> None:
    seen: dict[str, httpx.Request] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["req"] = request
        return httpx.Response(200, json=SAMPLE)

    result = make(handler).chat([Message(role="user", content="Hi")])
    req = seen["req"]
    assert str(req.url) == GEMINI_BASE_URL + "chat/completions"
    assert req.headers["authorization"] == "Bearer test-key"
    body = json.loads(req.content)
    assert body["model"] == "some-model"
    assert body["messages"][0]["content"] == "Hi"
    assert result.text == "Hi there"


def test_gemini_has_a_name() -> None:
    assert make(lambda r: httpx.Response(200, json=SAMPLE)).name == "gemini"


def test_gemini_never_puts_the_key_in_the_url() -> None:
    seen: dict[str, httpx.Request] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["req"] = request
        return httpx.Response(200, json=SAMPLE)

    make(handler).chat([Message(role="user", content="Hi")])
    assert "test-key" not in str(seen["req"].url)
