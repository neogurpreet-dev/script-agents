"""Everything NeoFlow remembers, kept only on this PC.

Files live in %APPDATA%\\NeoFlow (or $NEOFLOW_HOME for tests):
    settings.json    app settings (schema below, every value validated)
    profiles.json    local profiles: name, Git identity, PIN hash, encrypted token
    workspaces.json  the folders you added

PINs are never stored, only a salted PBKDF2 hash. GitHub tokens are encrypted
with Windows DPAPI, which ties them to your Windows account: another account
or another PC cannot decrypt them.
"""

from __future__ import annotations

import base64
import ctypes
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .errors import NeoFlowError, make

PBKDF2_ROUNDS = 240_000
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
GITHUB_USER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")


def home() -> Path:
    """The folder NeoFlow keeps its files in."""
    override = os.environ.get("NEOFLOW_HOME")
    if override:
        base = Path(override)
    else:
        base = Path(os.environ.get("APPDATA") or Path.home() / ".config") / "NeoFlow"
    base.mkdir(parents=True, exist_ok=True)
    return base


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    except (OSError, json.JSONDecodeError):
        # keep the broken file for inspection instead of silently overwriting it
        path.replace(path.with_suffix(f".broken-{int(time.time())}.json"))
        return default


def write_json(path: Path, data: Any) -> None:
    """Write atomically: a crash mid-write never leaves a half-written file."""
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(path)


# ---------------------------------------------------------------- settings


@dataclass(frozen=True)
class Setting:
    key: str
    group: str
    label: str
    help: str
    kind: str  # bool, int, float, choice, text, list
    default: Any
    choices: tuple[str, ...] = ()
    low: float = 0
    high: float = 0
    locked: bool = False  # shown, but cannot be changed (a safety promise)


SCHEMA: list[Setting] = [
    Setting("theme", "Look", "Theme", "Dark, light, or follow Windows.", "choice", "dark",
            ("dark", "light", "system")),
    Setting("accent", "Look", "Accent colour", "The brand colour used for highlights.",
            "choice", "lime", ("lime", "cyan", "violet", "amber")),
    Setting("effects.trail", "Effects", "Cursor trail",
            "A soft line follows your mouse.", "bool", True),
    Setting("effects.trail_length", "Effects", "Trail length",
            "How long the trail is, in points.", "int", 26, low=6, high=60),
    Setting("effects.ripple", "Effects", "Click ripples",
            "A ring spreads out where you click.", "bool", True),
    Setting("effects.sounds", "Effects", "Sounds", "Gentle sounds for clicks and results.",
            "bool", True),
    Setting("effects.key_sounds", "Effects", "Typing sounds",
            "A very soft tick while you type.", "bool", True),
    Setting("effects.volume", "Effects", "Volume", "0 is silent, 100 is loudest.", "int", 35,
            low=0, high=100),
    Setting("effects.reduced_motion", "Effects", "Reduce motion",
            "Turns off the trail and most animation.", "bool", False),
    Setting("security.auto_lock_minutes", "Security", "Auto-lock after (minutes)",
            "Lock NeoFlow after this many idle minutes. 0 means never.", "int", 15,
            low=0, high=240),
    Setting("security.pin_attempts", "Security", "Wrong PINs before a pause",
            "After this many wrong PINs, sign-in pauses for 30 seconds.", "int", 5,
            locked=True),
    Setting("git.default_branch", "Git", "Default branch for new repos",
            "The first branch name when you initialize a folder.", "text", "main"),
    Setting("git.fetch_on_open", "Git", "Fetch when a workspace opens",
            "Ask GitHub for news each time you switch workspace.", "bool", True),
    Setting("git.confirm_push", "Git", "Confirm before Push",
            "Show what will be uploaded and ask first.", "bool", True),
    Setting("git.pull_mode", "Git", "Pull mode",
            "Pull only fast-forwards, so it never makes surprise merge commits.",
            "choice", "ff-only", ("ff-only",), locked=True),
    Setting("git.force_push", "Git", "Force-push",
            "Never. Overwriting GitHub's history loses work.", "choice", "never",
            ("never",), locked=True),
    Setting("safety.scan_contents", "Safety", "Scan files for keys",
            "Look inside files for API keys and private keys before each commit.",
            "bool", True),
    Setting("safety.block_secret_files", "Safety", "Block secret files",
            ".env, .pem, .key and SSH key files can never be committed.", "bool", True,
            locked=True),
    Setting("safety.max_file_mb", "Safety", "Largest file allowed (MB)",
            "Bigger files are refused. GitHub itself refuses files over 100 MB.",
            "float", 25.0, low=0.1, high=100),
    Setting("safety.protected_branches", "Safety", "Protected branches",
            "Comma-separated. NeoFlow refuses to commit directly on these.", "list", []),
    Setting("checks.run_before_save", "Checks", "Run checks before saving",
            "Run the workspace's check commands before each commit (you can skip per commit).",
            "bool", True),
]
SCHEMA_BY_KEY = {s.key: s for s in SCHEMA}


def validate_setting(key: str, value: Any) -> Any:
    """Return the cleaned value, or raise NF-198 explaining what is wrong."""
    spec = SCHEMA_BY_KEY.get(key)
    if spec is None:
        raise make("NF-198", f"unknown setting {key!r}")
    if spec.locked:
        raise make("NF-198", f"{spec.label} is fixed for your safety")
    bad = make("NF-198", f"{spec.label}: invalid value {value!r}")
    if spec.kind == "bool":
        if not isinstance(value, bool):
            raise bad
        return value
    if spec.kind in ("int", "float"):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise bad
        if not spec.low <= value <= spec.high:
            raise make("NF-198", f"{spec.label} must be between {spec.low:g} and {spec.high:g}")
        return int(value) if spec.kind == "int" else float(value)
    if spec.kind == "choice":
        if value not in spec.choices:
            raise bad
        return value
    if spec.kind == "text":
        if not isinstance(value, str) or not value.strip() or len(value) > 100:
            raise bad
        value = value.strip()
        if key == "git.default_branch" and not valid_branch_name(value):
            raise make("NF-154", value)
        return value
    if spec.kind == "list":
        if isinstance(value, str):
            value = [v for v in (p.strip() for p in value.split(",")) if v]
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise bad
        for name in value:
            if not valid_branch_name(name):
                raise make("NF-154", name)
        return value
    raise bad


def valid_branch_name(name: str) -> bool:
    """A conservative version of git's ref-name rules."""
    if not name or len(name) > 120 or name.startswith(("-", "/", ".")) or name.endswith(
        ("/", ".", ".lock")
    ):
        return False
    if ".." in name or "//" in name or "@{" in name:
        return False
    return re.fullmatch(r"[A-Za-z0-9._/-]+", name) is not None


class Settings:
    def __init__(self) -> None:
        self.path = home() / "settings.json"
        stored = read_json(self.path, {})
        self.values: dict[str, Any] = {}
        for spec in SCHEMA:
            value = stored.get(spec.key, spec.default) if isinstance(stored, dict) else spec.default
            try:
                self.values[spec.key] = (
                    spec.default if spec.locked else validate_setting(spec.key, value)
                )
            except NeoFlowError:
                self.values[spec.key] = spec.default  # ignore a bad hand-edit

    def get(self, key: str) -> Any:
        return self.values[key]

    def update(self, changes: dict[str, Any]) -> dict[str, Any]:
        cleaned = {k: validate_setting(k, v) for k, v in changes.items()}  # all or nothing
        self.values.update(cleaned)
        write_json(self.path, self.values)
        return self.values

    def reset(self) -> dict[str, Any]:
        self.values = {s.key: s.default for s in SCHEMA}
        write_json(self.path, self.values)
        return self.values

    def describe(self) -> list[dict[str, Any]]:
        """The schema plus current values, for the settings screen."""
        return [
            {**asdict(s), "choices": list(s.choices), "value": self.values[s.key]}
            for s in SCHEMA
        ]


# ---------------------------------------------------------------- token encryption


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_char))]


def dpapi_available() -> bool:
    return sys.platform == "win32"


def _dpapi(data: bytes, protect: bool) -> bytes:
    crypt32 = ctypes.windll.crypt32  # type: ignore[attr-defined,unused-ignore]
    kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined,unused-ignore]
    buf = ctypes.create_string_buffer(data, len(data))
    blob_in = _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    blob_out = _Blob()
    entropy_bytes = b"NeoFlow token v1"
    ebuf = ctypes.create_string_buffer(entropy_bytes, len(entropy_bytes))
    entropy = _Blob(len(entropy_bytes), ctypes.cast(ebuf, ctypes.POINTER(ctypes.c_char)))
    func = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    ok = func(
        ctypes.byref(blob_in), None, ctypes.byref(entropy), None, None, 0x1,  # UI_FORBIDDEN
        ctypes.byref(blob_out),
    )
    if not ok:
        raise make("NF-196", "Windows could not encrypt or decrypt the token")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)


def protect(secret: str) -> str:
    if not dpapi_available():
        raise make("NF-196")
    return base64.b64encode(_dpapi(secret.encode(), True)).decode()


def unprotect(blob: str) -> str:
    if not dpapi_available():
        raise make("NF-196")
    return _dpapi(base64.b64decode(blob), False).decode()


# ---------------------------------------------------------------- profiles


def hash_pin(pin: str, salt: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", pin.encode(), salt, PBKDF2_ROUNDS).hex()


@dataclass
class Profile:
    id: str
    name: str
    git_name: str
    git_email: str
    github_user: str = ""
    pin_salt: str = ""
    pin_hash: str = ""
    token: str = ""  # DPAPI-encrypted, base64
    token_hint: str = ""  # last 4 characters, to recognise it
    created: float = field(default_factory=time.time)

    def public(self) -> dict[str, Any]:
        """What the window may see: never the PIN hash or the token."""
        return {
            "id": self.id,
            "name": self.name,
            "git_name": self.git_name,
            "git_email": self.git_email,
            "github_user": self.github_user,
            "has_token": bool(self.token),
            "token_hint": self.token_hint,
            "initials": "".join(w[0] for w in self.name.split()[:2]).upper() or "?",
        }

    def check_pin(self, pin: str) -> bool:
        return hmac.compare_digest(hash_pin(pin, bytes.fromhex(self.pin_salt)), self.pin_hash)

    def set_pin(self, pin: str) -> None:
        if not isinstance(pin, str) or not 4 <= len(pin) <= 64:
            raise make("NF-194", "the PIN must be 4 to 64 characters")
        salt = secrets.token_bytes(16)
        self.pin_salt, self.pin_hash = salt.hex(), hash_pin(pin, salt)


def clean_profile_fields(data: dict[str, Any]) -> dict[str, str]:
    """Validate name, Git identity and GitHub user; raise NF-194 with the reason."""
    out: dict[str, str] = {}
    for key in ("name", "git_name", "git_email", "github_user"):
        value = data.get(key, "")
        if not isinstance(value, str):
            raise make("NF-194", f"{key} must be text")
        out[key] = value.strip()
    if not 1 <= len(out["name"]) <= 40:
        raise make("NF-194", "the profile name must be 1 to 40 characters")
    if not 1 <= len(out["git_name"]) <= 100:
        raise make("NF-194", "the commit name must be 1 to 100 characters")
    if not EMAIL_RE.match(out["git_email"]) or len(out["git_email"]) > 200:
        raise make("NF-194", "the commit email does not look like an email address")
    if out["github_user"] and not GITHUB_USER_RE.match(out["github_user"]):
        raise make("NF-194", "the GitHub username is not valid")
    return out


class Profiles:
    def __init__(self) -> None:
        self.path = home() / "profiles.json"
        raw = read_json(self.path, [])
        self.items: dict[str, Profile] = {}
        for item in raw if isinstance(raw, list) else []:
            try:
                profile = Profile(**item)
            except TypeError:
                continue
            self.items[profile.id] = profile

    def save(self) -> None:
        write_json(self.path, [asdict(p) for p in self.items.values()])

    def get(self, profile_id: str) -> Profile:
        profile = self.items.get(profile_id)
        if profile is None:
            raise make("NF-194", "that profile no longer exists")
        return profile

    def create(self, data: dict[str, Any]) -> Profile:
        fields = clean_profile_fields(data)
        if any(p.name.lower() == fields["name"].lower() for p in self.items.values()):
            raise make("NF-193")
        profile = Profile(id=uuid.uuid4().hex[:12], **fields)
        profile.set_pin(data.get("pin", ""))
        self.items[profile.id] = profile
        self.save()
        return profile

    def update(self, profile_id: str, data: dict[str, Any]) -> Profile:
        profile = self.get(profile_id)
        fields = clean_profile_fields({**self.get(profile_id).public(), **data})
        clash = [
            p for p in self.items.values()
            if p.id != profile_id and p.name.lower() == fields["name"].lower()
        ]
        if clash:
            raise make("NF-193")
        for key, value in fields.items():
            setattr(profile, key, value)
        self.save()
        return profile

    def set_token(self, profile_id: str, token: str | None) -> Profile:
        profile = self.get(profile_id)
        if token:
            token = token.strip()
            if not re.fullmatch(r"[A-Za-z0-9_]{20,255}", token):
                raise make("NF-194", "that does not look like a GitHub token")
            profile.token, profile.token_hint = protect(token), token[-4:]
        else:
            profile.token, profile.token_hint = "", ""
        self.save()
        return profile

    def token_of(self, profile_id: str) -> str:
        profile = self.get(profile_id)
        if not profile.token:
            raise make("NF-195")
        return unprotect(profile.token)

    def delete(self, profile_id: str) -> None:
        self.items.pop(profile_id, None)
        self.save()


# ---------------------------------------------------------------- workspaces


@dataclass
class Workspace:
    id: str
    name: str
    path: str
    profile_id: str = ""  # "" means: whoever is signed in
    checks: list[str] = field(default_factory=list)
    last_opened: float = 0.0

    def public(self) -> dict[str, Any]:
        return {**asdict(self), "exists": Path(self.path).is_dir()}


class Workspaces:
    def __init__(self) -> None:
        self.path = home() / "workspaces.json"
        raw = read_json(self.path, [])
        self.items: dict[str, Workspace] = {}
        for item in raw if isinstance(raw, list) else []:
            try:
                ws = Workspace(**item)
            except TypeError:
                continue
            self.items[ws.id] = ws

    def save(self) -> None:
        write_json(self.path, [asdict(w) for w in self.items.values()])

    def get(self, ws_id: str) -> Workspace:
        ws = self.items.get(ws_id)
        if ws is None:
            raise make("NF-100", "that workspace was removed")
        return ws

    def add(self, path: str, name: str = "") -> Workspace:
        folder = Path(path.strip().strip('"')).expanduser()
        if not path.strip() or not folder.is_dir():
            raise make("NF-100", str(folder))
        folder = folder.resolve()
        for ws in self.items.values():
            if Path(ws.path) == folder:
                return ws  # already added
        ws = Workspace(uuid.uuid4().hex[:12], (name.strip() or folder.name)[:60], str(folder))
        ws.checks = detect_checks(folder)
        self.items[ws.id] = ws
        self.save()
        return ws

    def update(self, ws_id: str, data: dict[str, Any]) -> Workspace:
        ws = self.get(ws_id)
        if "name" in data:
            name = data["name"]
            if not isinstance(name, str) or not 1 <= len(name.strip()) <= 60:
                raise make("NF-198", "the workspace name must be 1 to 60 characters")
            ws.name = name.strip()
        if "profile_id" in data:
            if not isinstance(data["profile_id"], str):
                raise make("NF-198", "bad profile")
            ws.profile_id = data["profile_id"]
        if "checks" in data:
            checks = data["checks"]
            if isinstance(checks, str):
                checks = [c.strip() for c in checks.splitlines() if c.strip()]
            if not isinstance(checks, list) or not all(isinstance(c, str) for c in checks):
                raise make("NF-198", "checks must be a list of commands")
            if len(checks) > 10 or any(len(c) > 300 for c in checks):
                raise make("NF-198", "at most 10 checks, each under 300 characters")
            ws.checks = checks
        self.save()
        return ws

    def touch(self, ws_id: str) -> None:
        self.get(ws_id).last_opened = time.time()
        self.save()

    def remove(self, ws_id: str) -> None:
        """Forget a workspace. The folder itself is never touched."""
        self.items.pop(ws_id, None)
        self.save()


def detect_checks(folder: Path) -> list[str]:
    """Suggest check commands from what the folder contains."""
    pyproject = folder / "pyproject.toml"
    if pyproject.is_file():
        text = pyproject.read_text(encoding="utf-8", errors="replace")
        checks = []
        if "ruff" in text:
            checks.append("uv run ruff check .")
        if "mypy" in text:
            checks.append("uv run mypy .")
        if "pytest" in text:
            checks.append("uv run pytest -q")
        return checks
    if (folder / "package.json").is_file():
        return ["npm test"]
    return []
