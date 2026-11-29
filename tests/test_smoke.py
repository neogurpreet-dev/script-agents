"""Smoke test: proves the environment and key dependencies import correctly."""

import dotenv
import httpx

import script_tool


def test_imports() -> None:
    assert httpx.__version__
    assert callable(dotenv.load_dotenv)
    assert callable(script_tool.main)
