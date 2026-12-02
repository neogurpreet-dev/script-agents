from pathlib import Path

import pytest

from script_agents.config import MissingSecretError, get_secret, mask


def test_get_secret_reads_value() -> None:
    assert get_secret("K", {"K": " abc "}) == "abc"


def test_get_secret_missing_explains_fix() -> None:
    with pytest.raises(MissingSecretError, match=r"code/\.env"):
        get_secret("GEMINI_API_KEY", {})


def test_blank_secret_counts_as_missing() -> None:
    with pytest.raises(MissingSecretError):
        get_secret("K", {"K": "   "})


def test_mask_hides_most_of_the_key() -> None:
    assert mask("AIza_abcdefghij") == "AIza****"
    assert mask("short") == "****"


def test_env_file_is_git_ignored() -> None:
    """Guard against the classic leak: .env must be listed in .gitignore."""
    gitignore = Path(__file__).resolve().parent.parent / ".gitignore"
    lines = {line.strip() for line in gitignore.read_text().splitlines()}
    assert ".env" in lines
