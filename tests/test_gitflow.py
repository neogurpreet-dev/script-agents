import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "gitflow.py"
spec = importlib.util.spec_from_file_location("gitflow", SCRIPT)
assert spec is not None and spec.loader is not None
gitflow = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gitflow)


@pytest.mark.parametrize(
    "path, expected",
    [
        (".env", True),
        ("code/.env", True),
        (".env.local", True),
        ("keys/server.pem", True),
        ("secret.key", True),
        (".env.example", False),
        ("src/script_agents/config.py", False),
        ("README.md", False),
    ],
)
def test_looks_secret(path: str, expected: bool) -> None:
    assert gitflow.looks_secret(path) is expected
