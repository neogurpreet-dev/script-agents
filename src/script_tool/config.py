"""Lab 5: read secrets from the environment, never from source code.

Guide 01, section 7 (API keys). The key lives in code/.env, which Git ignores.
"""

import os
from collections.abc import Mapping

from dotenv import find_dotenv, load_dotenv


class MissingSecretError(RuntimeError):
    """Raised when a required secret is not set."""


def load_env() -> None:
    """Load code/.env into environment variables (does nothing if it is absent).

    It looks for .env starting from the folder you ran the command in,
    so run commands from the code/ folder.
    """
    load_dotenv(find_dotenv(usecwd=True))


def get_secret(name: str, env: Mapping[str, str] | None = None) -> str:
    """Return a secret by name or raise a message that says how to fix it."""
    source = os.environ if env is None else env
    value = source.get(name, "").strip()
    if not value:
        raise MissingSecretError(
            f"{name} is not set. Add a line {name}=... to code/.env "
            f"(see .env.example) and run again."
        )
    return value


def mask(secret: str) -> str:
    """Show just enough of a key to recognise it in logs: 'gsk_****'."""
    if len(secret) <= 8:
        return "****"
    return secret[:4] + "****"
