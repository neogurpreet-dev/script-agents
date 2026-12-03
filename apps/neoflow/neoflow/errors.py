"""Every problem NeoFlow can report, with a code, a plain title and a fix.

Git's own messages are matched against known patterns (explain_git_error) so the
user sees "GitHub has commits you don't have (NF-140)" instead of a wall of text.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any


@dataclass
class NeoFlowError(Exception):
    """A problem the user must know about. `fix` says what to do next."""

    code: str
    title: str
    fix: str = ""
    detail: str = ""
    action: str = ""  # a one-click fix the app offers, e.g. "safe_directory"

    def __str__(self) -> str:
        return f"{self.title} ({self.code})"

    def to_json(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "title": self.title,
            "fix": self.fix,
            "detail": self.detail[-2000:],
            "action": self.action,
        }


# (code, title, fix, action) for each known situation
CATALOGUE: dict[str, tuple[str, str, str]] = {
    "NF-100": ("That folder does not exist", "Pick a folder that exists on this PC.", ""),
    "NF-101": (
        "This folder is not a Git repo yet",
        "Press Initialize to start tracking it, or pick another folder.",
        "init",
    ),
    "NF-102": (
        "This folder is inside another repo",
        ("NeoFlow will work on the outer repo. To track this folder on its own, "
        "initialize it as a separate repo and ignore it in the outer one."),
        "",
    ),
    "NF-110": (
        "Git does not trust this folder (dubious ownership)",
        "Common on USB and exFAT drives. Press Trust folder to add it to safe.directory.",
        "safe_directory",
    ),
    "NF-120": (
        "No commit identity",
        "Set a name and email in your profile (Settings > Profile).",
        "",
    ),
    "NF-130": (
        "GitHub refused your login",
        ("Add or replace the GitHub token in Settings > Profile, or sign in again "
        "through Git Credential Manager."),
        "",
    ),
    "NF-131": (
        "GitHub cannot find that repo, or you have no access",
        ("Check the remote URL in Settings > Workspace, and that this profile's "
        "GitHub account can see the repo."),
        "",
    ),
    "NF-132": (
        "Could not reach GitHub",
        "Check your internet connection, then try again.",
        "",
    ),
    "NF-140": (
        "GitHub has commits you don't have",
        "Press Pull first, then Push again. Nothing was pushed.",
        "",
    ),
    "NF-141": (
        "Your branch and GitHub's have both moved on",
        ("NeoFlow only pulls when it can fast-forward. Merge or rebase in a terminal, "
        "or ask for help; nothing was changed."),
        "",
    ),
    "NF-142": (
        "This repo is not connected to GitHub",
        "Open Settings > Workspace and paste a remote URL, or create a new GitHub repo.",
        "remote",
    ),
    "NF-143": (
        "GitHub rejected the push",
        "Read the detail below. A protected branch or a file over 100 MB are common causes.",
        "",
    ),
    "NF-150": (
        "A merge is half-finished (conflicts)",
        "Resolve the conflicted files in your editor, then save again.",
        "",
    ),
    "NF-151": (
        "You are not on a branch (detached HEAD)",
        "Switch to a branch from the branch menu first.",
        "",
    ),
    "NF-152": (
        "Another Git program is using this repo",
        "Close other Git tools. If none is running, delete .git/index.lock and retry.",
        "",
    ),
    "NF-153": (
        "Nothing to commit",
        "There are no changes in this folder.",
        "",
    ),
    "NF-154": (
        "Invalid branch name",
        "Use letters, numbers, - _ / and . (no spaces, no '..').",
        "",
    ),
    "NF-155": (
        "Invalid remote URL",
        "Use https://github.com/owner/repo.git or git@github.com:owner/repo.git.",
        "",
    ),
    "NF-160": (
        "A secret was found, so nothing was committed",
        ("Remove the key from the file (keep it in .env, which is ignored), "
        "or untick the file."),
        "",
    ),
    "NF-161": (
        "A file is too large",
        "Untick it, add it to .gitignore, or raise the limit in Settings > Safety.",
        "",
    ),
    "NF-162": (
        "This branch is protected",
        "Create a new branch for your work, or change Settings > Safety.",
        "",
    ),
    "NF-163": (
        "A nested repo is not ignored",
        "Add the folder to .gitignore so it is not committed twice.",
        "",
    ),
    "NF-170": (
        "Checks failed, so nothing was committed",
        "Fix what the checks reported, or switch checks off for this commit.",
        "",
    ),
    "NF-171": (
        "A check command could not start",
        "Check the command in Settings > Workspace; the program may not be installed.",
        "",
    ),
    "NF-180": (
        "Git is not installed",
        "Install Git for Windows from git-scm.com, then reopen NeoFlow.",
        "",
    ),
    "NF-181": (
        "A Git command took too long",
        "It was stopped. Check your connection and try again.",
        "",
    ),
    "NF-190": (
        "Too many wrong PINs",
        "Wait a moment before trying again.",
        "",
    ),
    "NF-191": ("Wrong PIN", "Try again. PINs are case-sensitive.", ""),
    "NF-192": ("NeoFlow is locked", "Sign in to continue.", "login"),
    "NF-193": ("That profile already exists", "Pick a different profile name.", ""),
    "NF-194": ("Profile details are not valid", "See the detail below.", ""),
    "NF-195": (
        "No GitHub token in this profile",
        "Paste a token in Settings > Profile. It is encrypted for your Windows account.",
        "",
    ),
    "NF-196": (
        "Tokens can't be stored safely on this system",
        "NeoFlow only stores tokens with Windows encryption (DPAPI).",
        "",
    ),
    "NF-197": ("GitHub refused to create the repo", "See the detail below.", ""),
    "NF-198": ("Setting not valid", "See the detail below.", ""),
    "NF-199": ("Git reported a problem", "See the detail below.", ""),
}


def make(code: str, detail: str = "") -> NeoFlowError:
    """Build the error for `code` from the catalogue."""
    title, fix, action = CATALOGUE[code]
    return NeoFlowError(code, title, fix, detail.strip(), action)


# (regex on lower-cased git output, code) in priority order
PATTERNS: list[tuple[str, str]] = [
    (r"dubious ownership", "NF-110"),
    (r"not a git repository", "NF-101"),
    (r"index\.lock", "NF-152"),
    (r"please tell me who you are|unable to auto-detect email", "NF-120"),
    ((r"authentication failed|invalid username or (password|token)|returned error: 403|"
     r"could not read username|terminal prompts disabled|permission denied \(publickey\)"),
     "NF-130"),
    (r"repository not found|returned error: 404", "NF-131"),
    (r"'origin' does not appear to be a git repository", "NF-142"),
    (r"does not appear to be a git repository", "NF-131"),
    ((r"could not resolve host|failed to connect|connection timed out|"
     r"unable to access|network is unreachable"), "NF-132"),
    (r"\[rejected\].*\(fetch first\)|updates were rejected because the remote", "NF-140"),
    (r"not possible to fast-forward|diverging branches|non-fast-forward", "NF-141"),
    ((r"no upstream|no configured push destination|'origin' does not appear|"
     r"no such remote"), "NF-142"),
    (r"exceeds github's file size limit|gh001|large files detected", "NF-161"),
    (r"protected branch|gh006", "NF-162"),
    (r"remote rejected|pre-receive hook declined", "NF-143"),
    (r"unmerged files|you have not concluded your merge|fix conflicts", "NF-150"),
    (r"not currently on a branch|head detached", "NF-151"),
    (r"nothing to commit", "NF-153"),
    (r"is not a valid branch name", "NF-154"),
]


def explain_git_error(output: str) -> NeoFlowError:
    """Turn raw git output into the matching NeoFlowError (NF-199 if unknown)."""
    low = output.lower()
    for pattern, code in PATTERNS:
        if re.search(pattern, low, re.MULTILINE):
            return make(code, output)
    return make("NF-199", output)
