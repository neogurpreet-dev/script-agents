"""One-command Git workflow for this repo: status, check, save, push, pull, log, sync.

Run from the code/ folder:
    uv run python scripts/gitflow.py status
    uv run python scripts/gitflow.py sync -m "Write urls.py"

It never rewrites history, never force-pushes, and refuses to commit anything
that looks like a secret (.env files, .pem or .key files).
"""

import argparse
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent  # the code/ folder
CHECKS: list[tuple[str, list[str]]] = [
    ("ruff (style and mistakes)", ["-m", "ruff", "check", "."]),
    ("mypy (type hints)", ["-m", "mypy", "src", "tests", "labs", "scripts"]),
    ("pytest (tests)", ["-m", "pytest", "-q"]),
]


class GitFlowError(RuntimeError):
    """A problem the user must fix before the workflow can continue."""


def looks_secret(path: str) -> bool:
    """True for files that must never be committed: .env variants, .pem and .key files."""
    name = Path(path).name
    if name == ".env.example":
        return False
    return name == ".env" or name.startswith(".env.") or name.endswith((".pem", ".key"))


def git(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    """Run a git command inside the repo and capture its output."""
    proc = subprocess.run(
        ["git", *args], cwd=REPO, capture_output=True, text=True, check=False
    )
    if check and proc.returncode != 0:
        message = (proc.stderr or proc.stdout).strip()
        if "dubious ownership" in message:
            message += (
                "\nFix (run once): git config --global --add safe.directory "
                + REPO.as_posix()
            )
        raise GitFlowError(f"git {' '.join(args)} failed:\n{message}")
    return proc


def git_stream(*args: str) -> int:
    """Run a git command with its output (and any password prompt) shown live."""
    return subprocess.run(["git", *args], cwd=REPO, check=False).returncode


def ensure_repo() -> str:
    """Make sure git's top folder is code/ (not an outer folder) and return the branch name."""
    top = Path(git("rev-parse", "--show-toplevel").stdout.strip()).resolve()
    if top != REPO:
        raise GitFlowError(
            f"git is working on {top}, but this script belongs to {REPO}. "
            "Run it from the code/ folder, and check that code/ has its own .git folder."
        )
    return git("branch", "--show-current").stdout.strip()


def ahead_behind() -> tuple[int, int] | None:
    """(ahead, behind) compared with the upstream branch, or None if there is no upstream."""
    if git("rev-parse", "--abbrev-ref", "@{u}", check=False).returncode != 0:
        return None
    counts = git("rev-list", "--left-right", "--count", "@{u}...HEAD").stdout.split()
    behind, ahead = int(counts[0]), int(counts[1])
    return ahead, behind


def porcelain() -> list[tuple[str, str]]:
    """Changed files as (two-letter status, path). Untracked files show as '??'."""
    out = git("status", "--porcelain=v1").stdout.splitlines()
    return [(line[:2], line[3:].strip('"')) for line in out if line]


def cmd_status(fetch: bool) -> int:
    branch = ensure_repo()
    if fetch and git("fetch", "--quiet", check=False).returncode != 0:
        print("note: could not reach GitHub to refresh; showing what is known locally")
    print(f"Folder : {REPO}")
    print(f"Branch : {branch or '(detached)'}")
    remote = git("remote", "get-url", "origin", check=False).stdout.strip()
    print(f"Remote : {remote or '(none)'}")
    counts = ahead_behind()
    if counts is None:
        print("Sync   : no upstream branch set (first push will set it)")
    else:
        ahead, behind = counts
        print(f"Sync   : {ahead} commit(s) to push, {behind} commit(s) to pull")
    changes = porcelain()
    deleted = [p for s, p in changes if "D" in s]
    untracked = [p for s, p in changes if s == "??"]
    modified = [p for s, p in changes if s != "??" and "D" not in s]
    print(f"Changes: {len(modified)} modified, {len(deleted)} deleted, {len(untracked)} new")
    for label, items in (("modified", modified), ("deleted", deleted), ("new", untracked)):
        for item in items:
            print(f"   {label:<9}{item}")
    tracked_secrets = [p for p in git("ls-files").stdout.splitlines() if looks_secret(p)]
    risky = tracked_secrets + [p for _, p in changes if looks_secret(p)]
    if risky:
        print("WARNING secret-looking files are tracked or about to be:", ", ".join(risky))
    else:
        print("Secrets: OK (no .env, .pem or .key file is tracked or waiting)")
    return 0


def cmd_check() -> int:
    results: list[tuple[str, bool]] = []
    for label, args in CHECKS:
        print(f"\n=== {label} ===", flush=True)
        code = subprocess.run([sys.executable, *args], cwd=REPO, check=False).returncode
        results.append((label, code == 0))
    print("\nSummary")
    for label, ok in results:
        print(f"  {'PASS' if ok else 'FAIL'}  {label}")
    return 0 if all(ok for _, ok in results) else 1


def stage_args(only: list[str] | None) -> list[str]:
    """The git add arguments: everything, or only the chosen paths (deletions included)."""
    if only:
        return ["add", "-A", "--", *only]
    return ["add", "-A"]


def cmd_save(
    message: str, yes: bool, skip_checks: bool, only: list[str] | None = None
) -> int:
    ensure_repo()
    if not porcelain():
        print("Nothing to commit.")
        return 0
    if not skip_checks and cmd_check() != 0:
        print("\nChecks failed, so nothing was committed. Fix them, or add --skip-checks.")
        return 1
    if only:
        git("reset", "--quiet")  # unstage leftovers so only the chosen files go in
    git(*stage_args(only))
    staged = git("diff", "--cached", "--name-status").stdout.splitlines()
    names = [line.split("\t")[-1] for line in staged]
    secrets = [n for n in names if looks_secret(n)]
    if secrets:
        git("reset", "--quiet")
        raise GitFlowError(f"refusing to commit secret-looking files: {', '.join(secrets)}")
    print("\nAbout to commit:")
    for line in staged:
        print("  ", line.replace("\t", "  "))
    removed = [line for line in staged if line.startswith("D")]
    if removed:
        print(f"\nNote: {len(removed)} file(s) will be recorded as DELETED.")
    if not yes:
        if not sys.stdin.isatty():
            git("reset", "--quiet")
            raise GitFlowError("not an interactive terminal; add --yes to confirm")
        if input("\nCommit these changes? [y/N] ").strip().lower() != "y":
            git("reset", "--quiet")
            print("Cancelled. Nothing was committed (changes are still in your folder).")
            return 1
    return git_stream("commit", "-m", message)


def cmd_push() -> int:
    branch = ensure_repo()
    if not branch:
        raise GitFlowError("you are not on a branch (detached HEAD); switch to main first")
    if git("fetch", "--quiet", check=False).returncode != 0:
        raise GitFlowError("could not reach GitHub (network or login problem)")
    counts = ahead_behind()
    if counts is None:
        print(f"No upstream yet: pushing and linking {branch} to origin/{branch}")
        return git_stream("push", "-u", "origin", branch)
    ahead, behind = counts
    if behind:
        raise GitFlowError(
            f"GitHub has {behind} commit(s) you do not have. Run 'pull' first; nothing was pushed."
        )
    if ahead == 0:
        print("Nothing to push: GitHub is already up to date.")
        return 0
    return git_stream("push")


def cmd_pull() -> int:
    ensure_repo()
    return git_stream("pull", "--ff-only")


def cmd_log() -> int:
    ensure_repo()
    return git_stream("log", "--oneline", "--decorate", "-10")


def cmd_sync(
    message: str, yes: bool, skip_checks: bool, only: list[str] | None = None
) -> int:
    """status, then save, then push, stopping at the first problem."""
    cmd_status(fetch=True)
    code = cmd_save(message, yes, skip_checks, only)
    if code != 0:
        return code
    return cmd_push()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Simple, safe Git workflow for this repo.")
    sub = parser.add_subparsers(dest="command", required=True)
    status = sub.add_parser("status", help="show branch, sync state, changes and secret check")
    status.add_argument("--fetch", action="store_true", help="ask GitHub for news first")
    sub.add_parser("check", help="run ruff, mypy and pytest")
    for name, text in (("save", "check, stage everything, commit"), ("sync", "status, save, push")):
        p = sub.add_parser(name, help=text)
        p.add_argument("-m", "--message", required=True, help="the commit message")
        p.add_argument("--yes", action="store_true", help="do not ask for confirmation")
        p.add_argument("--skip-checks", action="store_true", help="commit even if checks fail")
        p.add_argument(
            "--only", nargs="+", metavar="PATH", help="commit only these files (default: all)"
        )
    sub.add_parser("push", help="push commits to GitHub (never forces)")
    sub.add_parser("pull", help="bring in GitHub's changes (fast-forward only)")
    sub.add_parser("log", help="show the last 10 commits")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "status":
            return cmd_status(args.fetch)
        if args.command == "check":
            return cmd_check()
        if args.command == "save":
            return cmd_save(args.message, args.yes, args.skip_checks, args.only)
        if args.command == "push":
            return cmd_push()
        if args.command == "pull":
            return cmd_pull()
        if args.command == "log":
            return cmd_log()
        return cmd_sync(args.message, args.yes, args.skip_checks, args.only)
    except GitFlowError as exc:
        print(f"\nStopped: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
