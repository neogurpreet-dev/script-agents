# Gitflow app: run it, and turn it into Gitflow.exe

## Run it (no build needed)

From the `code/` folder:

    uv run python scripts/gitflow_app.py

A Gitflow window opens. It's Edge or Chrome in app mode, so it has no address bar or tabs.
Close the window and the app stops by itself within a few seconds.

## What each button does

| Button | What happens | Changes anything? |
|---|---|---|
| Status | Shows branch, commits waiting to push or pull, changed files, secret check | No |
| Fetch | Asks GitHub for news first, then shows status | No (only refreshes what your PC knows) |
| Check | Runs ruff, mypy and pytest on the whole project | No |
| Save | You tick files and write a message, review a confirm screen, then it commits | Yes, makes a commit on your PC |
| Push | Uploads your commits to GitHub; stops if GitHub has commits you don't | Yes, on GitHub |
| Pull | Brings in GitHub's new commits, fast-forward only | Yes, on your PC |
| Log | Shows the last 10 commits | No |
| Sync | Save, then Push, in one go | Yes, both |

Save and Sync start with **deleted files unticked**, so nothing gets removed unless you
tick it. The confirm screen shows a yellow banner whenever a deletion is included.
Files that look like secrets (`.env`, `.pem`, `.key`) are blocked and can't be ticked.

## Build Gitflow.exe

You only need this once. Run it from the `code/` folder in PowerShell:

    uvx --from pyinstaller pyinstaller --onefile --windowed --name Gitflow --paths scripts --add-data "scripts/gitflow_app_ui:gitflow_app_ui" --distpath dist --workpath build --specpath build scripts/gitflow_app.py

The result is `code/dist/Gitflow.exe`. Keep it inside the `code` folder, because it finds the
project by looking upward from wherever it sits. Then right-click it and choose
**Pin to taskbar** (or **Show more options → Pin to Start**).

What each part means:

| Part | Meaning |
|---|---|
| `uvx --from pyinstaller pyinstaller` | Downloads PyInstaller from PyPI into uv's private cache and runs it once. Nothing is installed globally or added to the project. |
| `--onefile` | Packs everything into a single .exe instead of a folder of files. |
| `--windowed` | No black console window appears behind the app. |
| `--name Gitflow` | The file is called `Gitflow.exe`. |
| `--paths scripts` | Tells PyInstaller where to find `gitflow.py`, which the app imports. |
| `--add-data "scripts/gitflow_app_ui:gitflow_app_ui"` | Copies the page (HTML/CSS) into the .exe. The part before `:` is where it is now, the part after is where the app looks for it. |
| `--distpath dist` | The finished .exe goes into `code/dist/`. |
| `--workpath build` / `--specpath build` | PyInstaller's scratch files go into `code/build/`, so they don't clutter the folder. |
| `scripts/gitflow_app.py` | The program being packed. |

After building, add these two lines to `.gitignore` so the .exe and scratch files are never committed:

    dist/
    build/

The .exe is only a launcher. It still needs **Git** and **uv** installed (both already are
on this PC), because the buttons run `uv run python scripts/gitflow.py ...` inside the project.
If you change `gitflow_app.py` or the page, build the .exe again.

## Why it's safe

The app is a tiny web server that only your own window can talk to.

- It listens on `127.0.0.1` only, so other computers on your Wi-Fi can't reach it.
- It uses a new random port every time it starts.
- It makes a new random **token** at start and refuses any request without it.
- It refuses requests whose **Host** isn't exactly `127.0.0.1:<port>`, which blocks DNS-rebinding tricks.
- It refuses requests whose **Origin** is another website, so a site open in your browser can't press the buttons.
- Actions come from a fixed list (status, fetch, check, save, push, pull, log, sync). Anything else is refused.
- For Save, only files that git itself just reported as changed are accepted. Secret-looking files are always refused.
- Nothing goes through a shell. The commit message is passed as a single argument, so text like `&& del` is just text.
- All of gitflow.py's own rules still apply: no force-push, push stops if GitHub is ahead, pull is fast-forward only.
- It shuts down when the window closes, or 20 seconds after it stops hearing from the window. It never stops halfway through a running command.

## Terms explained

- **Local web server:** a small program on your own PC that serves a page to your own browser. Nothing goes to the internet.
- **127.0.0.1 / localhost:** the address that always means "this same computer".
- **Port:** a numbered door on your PC that a program listens at. Gitflow picks a free one at random.
- **Token:** a long random password the app makes at start and puts into its own window's link. Requests without it are refused.
- **Host header:** the address the browser says it's talking to. Gitflow accepts only its own exact address.
- **Origin header:** which website a request came from. Gitflow accepts only its own page.
- **DNS rebinding:** a trick where a website points its own name at 127.0.0.1 to reach programs on your PC. The Host check stops it.
- **Allowlist:** a fixed list of things that are allowed; everything else is refused.
- **Shell:** the command interpreter (like PowerShell). Passing user text through one can run hidden commands, so Gitflow never does.
- **argv / argument:** one separate piece of a command. A commit message passed as one argument can't turn into a command.
- **Heartbeat:** the window checks in every 5 seconds. If it goes quiet, the server knows the window has closed.
- **App mode (`--app`):** Edge/Chrome showing one page as a plain window with no address bar.
- **Glassmorphism:** frosted, see-through panels that blur what's behind them.
- **Neumorphism:** soft buttons that look pressed out of the surface, with a light shadow on one side and a dark shadow on the other. They sink in when clicked.
- **PyInstaller:** a tool that packs a Python program and Python itself into one .exe.
- **uvx:** runs a Python tool once from uv's cache, without installing it into the project or the system.
- **PyPI:** the official public store of Python packages.
- **.gitignore:** a list of files git should never track or commit.
- **Fast-forward only:** a pull that only moves your branch ahead and never makes a merge commit.
- **Force-push:** overwriting GitHub's history with yours. Gitflow never does it.
