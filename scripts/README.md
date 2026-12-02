# scripts

## gitflow.py: one-command Git workflow

Run everything from the `code/` folder:

    uv run python scripts/gitflow.py status          # branch, sync state, changes, secret check
    uv run python scripts/gitflow.py status --fetch  # same, after asking GitHub for news
    uv run python scripts/gitflow.py check           # ruff + mypy + pytest
    uv run python scripts/gitflow.py save -m "msg"   # check, stage, show list, confirm, commit
    uv run python scripts/gitflow.py push            # push (never forces; stops if GitHub is ahead)
    uv run python scripts/gitflow.py pull            # bring in GitHub's changes (fast-forward only)
    uv run python scripts/gitflow.py log             # last 10 commits
    uv run python scripts/gitflow.py sync -m "msg"   # status, save, push in one go

Safety rules built in: it stops if Git's top folder is not `code/`, refuses to commit `.env`, `.pem` or `.key` files,
never force-pushes, lists every change (and flags deletions) before committing, and runs the checks first.
A commit message is required. Add `--yes` to skip the confirmation question and `--skip-checks` to commit while checks fail.

To commit only some files, add `--only path1 path2` to `save` or `sync`.

## gitflow_app.py: the same workflow as a desktop app

    uv run python scripts/gitflow_app.py

Opens a window with a button for each command, live output, and a file picker with a
confirm step for Save and Sync. See `build_exe.md` for how it works, why it's safe, and how to
turn it into `Gitflow.exe`.

## CI on GitHub

`.github/workflows/ci.yml` runs the same three checks on every push to `main` and on every pull request.
Results appear under the Actions tab of the repository and as a green tick or red cross next to each commit.

## Terms explained
- **CI (continuous integration):** a robot that runs your checks automatically each time you push.
- **GitHub Actions:** GitHub's built-in CI service; its recipes are YAML files in `.github/workflows/`.
- **Fast-forward only:** a pull that only moves your branch ahead and never creates a merge commit.
- **Force-push:** overwriting GitHub's history with yours. This script never does it.
- **Staging:** choosing which changes go into the next commit.
- **Upstream:** the GitHub branch your local branch is linked to.
