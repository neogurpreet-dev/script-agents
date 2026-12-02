"""Checks that run before every commit: secret files, secrets inside files, file size."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

SECRET_SUFFIXES = (".pem", ".key", ".p12", ".pfx", ".keystore", ".jks")
SECRET_NAMES = {"id_rsa", "id_ed25519", "id_ecdsa", "id_dsa", ".npmrc", ".pypirc", ".netrc"}

# Each pattern only matches real-length keys, so a word like "api_key" or a
# short fake such as "gsk_abc" in a lesson does not trigger it.
TOKEN_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("GitHub token", re.compile(r"\b(ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}")),
    ("GitHub fine-grained token", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{40,}")),
    ("Groq key", re.compile(r"\bgsk_[A-Za-z0-9]{30,}")),
    ("OpenAI/Anthropic-style key", re.compile(r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{30,}")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Slack token", re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{20,}")),
    ("Private key block", re.compile(r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----")),
]
MAX_SCAN_BYTES = 2 * 1024 * 1024  # files bigger than this are not read for secrets


def looks_secret(path: str) -> bool:
    """True for file names that must never be committed (.env variants, keys)."""
    name = PurePosixPath(path.replace("\\", "/")).name
    if name in (".env.example", ".env.sample", ".env.template"):
        return False
    if name == ".env" or name.startswith(".env."):
        return True
    return name in SECRET_NAMES or name.lower().endswith(SECRET_SUFFIXES)


def find_tokens(text: str) -> list[str]:
    """Names of the kinds of secret found in text (never the secret itself)."""
    return [label for label, pattern in TOKEN_PATTERNS if pattern.search(text)]


@dataclass(frozen=True)
class Finding:
    path: str
    problem: str  # "secret-name", "secret-content" or "too-large"
    detail: str

    def line(self) -> str:
        return f"{self.path}: {self.detail}"


def scan_paths(root: Path, paths: list[str], max_mb: float) -> list[Finding]:
    """Check files about to be committed. Deleted files (missing on disk) are skipped."""
    findings: list[Finding] = []
    limit = int(max_mb * 1024 * 1024)
    for rel in paths:
        if looks_secret(rel):
            findings.append(Finding(rel, "secret-name", "file name looks like a secret"))
            continue
        full = root / rel
        if not full.is_file():
            continue
        size = full.stat().st_size
        if limit > 0 and size > limit:
            findings.append(
                Finding(rel, "too-large", f"{size / 1024 / 1024:.1f} MB is over {max_mb:g} MB")
            )
            continue
        if size > MAX_SCAN_BYTES:
            continue
        try:
            data = full.read_bytes()
        except OSError:
            continue
        if b"\0" in data[:8000]:
            continue  # binary file
        kinds = find_tokens(data.decode("utf-8", errors="replace"))
        if kinds:
            findings.append(Finding(rel, "secret-content", "contains a " + ", ".join(kinds)))
    return findings
