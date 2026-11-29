"""Lab 4 and 7: build a chat request body, call the API, read the reply.

Guide 01, sections 6 and 8. This is the single door every agent will use to
reach a language model. Later, Guard will sit in front of it.
"""

from typing import Any, Literal

import httpx
from pydantic import BaseModel

from script_tool.http_client import request_with_retry


class Message(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class ChatResult(BaseModel):
    text: str
    finish_reason: str | None
    total_tokens: int | None


class ResponseShapeError(ValueError):
    """The server answered, but the JSON is not shaped the way we expect."""


def build_body(
    model: str,
    messages: list[Message],
    temperature: float = 0.7,
    max_tokens: int = 300,
) -> dict[str, Any]:
    """Build the JSON body for an OpenAI-compatible chat endpoint."""
    return {
        "model": model,
        "messages": [m.model_dump() for m in messages],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }


def parse_response(data: dict[str, Any]) -> ChatResult:
    """Pull the reply out of the nested JSON, with an error that shows what arrived."""
    try:
        choice = data["choices"][0]
        text = choice["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ResponseShapeError(
            f"unexpected response shape ({type(exc).__name__}: {exc}); "
            f"top-level keys were {sorted(data) if isinstance(data, dict) else type(data)}"
        ) from exc
    usage = data.get("usage") or {}
    return ChatResult(
        text=text,
        finish_reason=choice.get("finish_reason"),
        total_tokens=usage.get("total_tokens"),
    )


def chat(
    client: httpx.Client,
    base_url: str,
    api_key: str,
    model: str,
    messages: list[Message],
    **settings: Any,
) -> ChatResult:
    """Send one chat request and return the parsed reply."""
    response = request_with_retry(
        client,
        "POST",
        base_url.rstrip("/") + "/chat/completions",
        headers={"Authorization": f"Bearer {api_key}"},
        json=build_body(model, messages, **settings),
        timeout=30,
    )
    return parse_response(response.json())
