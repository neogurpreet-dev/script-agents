# Script Agents

A team of single-purpose AI agents (Finder, Learner, Maker, Critic, Editor) that turns a video topic and a rough draft into a shoot-ready script.

**Status:** in progress, built for MDG Season of Code.

**Made by:** NeoGurpreet ([Instagram](https://www.instagram.com/neogurpreet/))

---

Only the program lives here. Lessons and notes go in `../lessons/` and `../notes/`.

Typical layout once you start (Claude will scaffold it with you):
```
code/
  .env          <- your API keys. NEVER share or upload this file
  .gitignore    <- tells Git which files to never save (already includes .env)
  pyproject.toml
  src/          <- the Python source code
  tests/        <- pytest tests
  web/          <- the custom page (HTML, CSS, JavaScript)
```

## Terms explained
- **API key:** a secret password that lets your code use an online service such as an LLM. Treat it like a bank PIN.
- **.env:** a file holding secret settings such as API keys, loaded into your program at start.
- **Git / .gitignore:** Git saves versions of your code; `.gitignore` lists files Git must ignore, so secrets never get uploaded.
- **pyproject.toml:** the file that describes a Python project: its name and the libraries it needs.
- **src / tests:** `src` (source) holds the real code; `tests` holds code that checks the real code works.
- **pytest:** a Python tool that runs your tests.
- **HTML, CSS, JavaScript:** HTML is a web page's content, CSS its look, JavaScript its behaviour.
- **Scaffold:** create the starting files and folders for you to fill in.
