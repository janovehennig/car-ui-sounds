# EV UI sound concepts: notes for coding agents

Static audition page for confirm and cancel UI sounds in an electric car. Hosted on GitHub Pages from the repo root.

## Rules

- Single static `index.html`, no build step, no dependencies.
- Content lives in `sounds.json`; adding or replacing sounds must never need an `index.html` edit.
- New per-sound or per-concept data → optional field in `sounds.json` with a sensible default, documented in `README.md`.
- Errors a non-developer can cause (bad path, bad JSON) are reported on the page in plain words.
- Copy: short plain sentences, no em-dashes, units with a space ("250 ms").
- Keep third-party recordings and private documents out of this repo: everything here is public once Pages is on.

## Commands

- Setup: `python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt && .venv/bin/python -m playwright install chromium`
- Preview: `python3 tools/serve.py` → http://localhost:8000/ (avoid plain `http.server`: its backlog of 5 drops parallel sound fetches)
- Checks before every push: `.venv/bin/python tests/check_page.py` (default, extended and truncated configs; screenshots in `tests/out/`)
- Regenerate samples: `cd tools && ../.venv/bin/python make_sounds.py`, then copy chosen files from `tools/web16/` into `sounds/` by hand
