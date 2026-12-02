import importlib.util
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))  # the app imports gitflow from the same folder
spec = importlib.util.spec_from_file_location("gitflow_app", SCRIPTS / "gitflow_app.py")
assert spec is not None and spec.loader is not None
app = importlib.util.module_from_spec(spec)
sys.modules["gitflow_app"] = app  # dataclasses need the module registered
spec.loader.exec_module(app)

import gitflow  # found through the sys.path line above

TOKEN = "s3cret-token"
PORT = 50123
HOST = f"127.0.0.1:{PORT}"
ORIGIN = f"http://{HOST}"


# ---------- security: who may talk to the local server ----------


@pytest.mark.parametrize(
    "host, origin, token, allowed",
    [
        (HOST, ORIGIN, TOKEN, True),  # our own window
        (HOST, None, TOKEN, True),  # same-origin GET sends no Origin
        (HOST, ORIGIN, None, False),  # no token
        (HOST, ORIGIN, "wrong", False),  # wrong token
        (HOST, "https://evil.example", TOKEN, False),  # another website
        ("evil.example:50123", ORIGIN, TOKEN, False),  # DNS rebinding
        ("localhost:50123", ORIGIN, TOKEN, False),  # only the exact address
        ("127.0.0.1:9999", ORIGIN, TOKEN, False),  # another port
        (None, None, TOKEN, False),  # no Host header
    ],
)
def test_is_allowed_request(
    host: str | None, origin: str | None, token: str | None, allowed: bool
) -> None:
    assert app.is_allowed_request(host, origin, token, TOKEN, PORT) is allowed


# ---------- the action allowlist ----------


KNOWN = {"a.py", "src/b.py", "old.py"}


@pytest.mark.parametrize(
    "action, expected",
    [
        ("status", ["status"]),
        ("fetch", ["status", "--fetch"]),
        ("check", ["check"]),
        ("push", ["push"]),
        ("pull", ["pull"]),
        ("log", ["log"]),
    ],
)
def test_simple_actions(action: str, expected: list[str]) -> None:
    assert app.build_action_args(action, {}, KNOWN) == expected


@pytest.mark.parametrize("action", ["rm", "status; rm -rf /", "commit", "", "PUSH"])
def test_unknown_actions_are_refused(action: str) -> None:
    with pytest.raises(ValueError):
        app.build_action_args(action, {}, KNOWN)


def test_save_args_keep_message_as_one_item() -> None:
    payload = {"message": '  Fix "urls" && echo hi  ', "only": ["a.py", "src/b.py"]}
    assert app.build_action_args("save", payload, KNOWN) == [
        "save", '--message=Fix "urls" && echo hi', "--yes", "--only", "a.py", "src/b.py",
    ]


def test_sync_with_skip_checks() -> None:
    payload = {"message": "Ship", "only": ["a.py"], "skip_checks": True}
    assert app.build_action_args("sync", payload, KNOWN) == [
        "sync", "--message=Ship", "--yes", "--skip-checks", "--only", "a.py",
    ]


@pytest.mark.parametrize(
    "payload",
    [
        {"only": ["a.py"]},  # no message
        {"message": "   ", "only": ["a.py"]},  # blank message
        {"message": "x" * 501, "only": ["a.py"]},  # too long
        {"message": "ok", "only": []},  # no files
        {"message": "ok", "only": "a.py"},  # not a list
        {"message": "ok", "only": ["README.md"]},  # not a changed file
        {"message": "ok", "only": ["../../Windows/system.ini"]},  # made-up path
        {"message": "ok", "only": [".env"]},  # secret (even if git listed it)
    ],
)
def test_bad_save_requests_are_refused(payload: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        app.build_action_args("save", payload, KNOWN | {".env"})


def test_message_that_looks_like_an_option_still_parses() -> None:
    args = app.build_action_args("save", {"message": "--yes", "only": ["a.py"]}, KNOWN)
    parsed = gitflow.build_parser().parse_args(args)
    assert parsed.message == "--yes"
    assert parsed.only == ["a.py"]


# ---------- git status parsing and other helpers ----------


def test_parse_porcelain_z_kinds() -> None:
    data = " M README.md\0?? scripts/new file.py\0 D src/a.py\0R  b.py\0old.py\0"
    changes = app.parse_porcelain_z(data)
    assert [(c.path, c.kind) for c in changes] == [
        ("README.md", "modified"),
        ("scripts/new file.py", "new"),
        ("src/a.py", "deleted"),
        ("b.py", "renamed"),
    ]
    assert changes[3].orig == "old.py"


def test_secret_files_are_flagged() -> None:
    (change,) = app.parse_porcelain_z("?? .env\0")
    assert change.to_json()["secret"] is True


def test_gitflow_command() -> None:
    assert app.gitflow_command("uv", ["push"]) == [
        "uv", "run", "--quiet", "python", "-u", "scripts/gitflow.py", "push",
    ]


def test_find_repo(tmp_path: Path) -> None:
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "gitflow.py").write_text("")
    deep = tmp_path / "dist" / "inner"
    deep.mkdir(parents=True)
    assert app.find_repo(deep) == tmp_path
    assert app.find_repo(tmp_path.parent) is None


@pytest.mark.parametrize(
    "line, tag",
    [
        ("$ gitflow push", "cmd"),
        ("=== ruff (style and mistakes) ===", "head"),
        ("  FAIL  pytest (tests)", "bad"),
        ("! [remote rejected] main -> main", "bad"),
        ("WARNING secret-looking files", "warn"),
        ("  PASS  ruff", "ok"),
        ("Branch : main", ""),
    ],
)
def test_line_tag(line: str, tag: str) -> None:
    assert app.line_tag(line) == tag


def test_ui_page_has_token_placeholder() -> None:
    page = (app.ui_dir() / "index.html").read_text(encoding="utf-8")
    assert "__GITFLOW_TOKEN__" in page


# ---------- gitflow.py --only ----------


def test_stage_args_only_and_all() -> None:
    assert gitflow.stage_args(None) == ["add", "-A"]
    assert gitflow.stage_args(["a.py", "b.py"]) == ["add", "-A", "--", "a.py", "b.py"]


def test_parser_accepts_only() -> None:
    args = gitflow.build_parser().parse_args(["save", "-m", "x", "--only", "a.py", "b.py"])
    assert args.only == ["a.py", "b.py"]
