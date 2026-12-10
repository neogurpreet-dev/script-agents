# Script Agents

A team of single-purpose AI agents (Finder, Learner, Maker, Critic, Editor) that turns a video topic and a rough draft into a shoot-ready script.

**Status:** in progress, built for MDG Season of Code.

**Made by:** NeoGurpreet ([Instagram](https://www.instagram.com/neogurpreet/))

---

Layout:
```
src/script_agents/   <- the Python source (providers, config, settings.toml)
tests/               <- pytest tests
labs/                <- small practice scripts from the guides
scripts/             <- git workflow tools (gitflow, gitflow app)
apps/neoflow/        <- NeoFlow desktop git helper (kept for now)
web/                 <- the custom page (HTML, CSS, JavaScript)
.env                 <- your API keys, never uploaded (copy .env.example)
```

## Pre-commit hooks
Before every `git commit`, two checks run on the files you are committing: ruff (style and mistakes) and gitleaks (secrets such as API keys). If one fails, the commit is refused, so a leaked key never enters history.

Turn it on once per computer, from the repo folder:
```
uv tool install pre-commit
pre-commit install
```
Run all hooks on every file by hand with `pre-commit run --all-files`. Settings live in `.pre-commit-config.yaml`; both hooks are pinned to exact commits.

## Terms explained
- **API key:** a secret password that lets your code use an online service such as an LLM. Treat it like a bank PIN.
- **.env:** a file holding secret settings such as API keys, loaded into your program at start.
- **Git / .gitignore:** Git saves versions of your code; `.gitignore` lists files Git must ignore, so secrets never get uploaded.
- **pyproject.toml:** the file that describes a Python project: its name and the libraries it needs.
- **src / tests:** `src` (source) holds the real code; `tests` holds code that checks the real code works.
- **pytest:** a Python tool that runs your tests.
- **HTML, CSS, JavaScript:** HTML is a web page's content, CSS its look, JavaScript its behaviour.
- **Scaffold:** create the starting files and folders for you to fill in.
