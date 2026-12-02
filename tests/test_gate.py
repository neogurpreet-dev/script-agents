import pytest

from script_agents.config import LiveModeRefusedError, check_live_mode

VETTED = {"gemini-paid", "fake"}


def test_dev_mode_allows_a_free_key() -> None:
    check_live_mode("dev", provider="gemini", key_tier="free", vetted=VETTED)


def test_live_mode_refuses_a_free_key() -> None:
    with pytest.raises(LiveModeRefusedError, match="paid"):
        check_live_mode("live", provider="gemini", key_tier="free", vetted=VETTED)


def test_live_mode_refuses_an_unvetted_provider() -> None:
    with pytest.raises(LiveModeRefusedError, match="vetted"):
        check_live_mode("live", provider="mystery", key_tier="paid", vetted=VETTED)


def test_live_mode_accepts_paid_and_vetted() -> None:
    check_live_mode("live", provider="gemini", key_tier="paid", vetted=VETTED | {"gemini"})


def test_unknown_mode_is_an_error_not_a_pass() -> None:
    with pytest.raises(ValueError):
        check_live_mode("prod", provider="gemini", key_tier="paid", vetted=VETTED)


def test_unknown_key_tier_is_treated_as_not_paid() -> None:
    with pytest.raises(LiveModeRefusedError):
        check_live_mode("live", provider="gemini", key_tier="???", vetted=VETTED | {"gemini"})
