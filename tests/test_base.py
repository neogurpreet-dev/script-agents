import pytest

from script_agents.providers.base import (
    ChatResult,
    Message,
    Provider,
    ResponseShapeError,
)
from script_agents.providers.fake import FakeProvider, FakeProviderExhaustedError


def test_message_and_result_are_importable_from_base() -> None:
    m = Message(role="user", content="Hi")
    r = ChatResult(text="Hello", finish_reason="stop", total_tokens=3)
    assert (m.role, r.text) == ("user", "Hello")
    assert issubclass(ResponseShapeError, ValueError)


def test_fake_provider_replays_replies_in_order() -> None:
    fake = FakeProvider(["one", "two"])
    msgs = [Message(role="user", content="Hi")]
    assert fake.chat(msgs).text == "one"
    assert fake.chat(msgs).text == "two"


def test_fake_provider_records_what_it_was_sent() -> None:
    fake = FakeProvider(["ok"])
    msgs = [Message(role="user", content="secret-looking text")]
    fake.chat(msgs)
    assert fake.calls == [msgs]


def test_fake_provider_runs_out_loudly() -> None:
    fake = FakeProvider(["only"])
    fake.chat([Message(role="user", content="a")])
    with pytest.raises(FakeProviderExhaustedError):
        fake.chat([Message(role="user", content="b")])


def test_fake_provider_has_a_name_and_fits_the_provider_contract() -> None:
    fake = FakeProvider(["x"])
    assert fake.name == "fake"
    provider: Provider = fake  # type checkers (mypy) verify this line
    assert provider.chat([Message(role="user", content="Hi")]).finish_reason == "stop"
