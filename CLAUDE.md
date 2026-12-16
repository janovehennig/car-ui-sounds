# Car UI sounds: notes for coding agents

Static audition page for confirm and cancel UI sounds in a car. Hosted on GitHub Pages from the repo root.

## Rules

- Single static `index.html`, no build step, no dependencies.
- No requests to outside servers: fonts are self-hosted in `fonts/` (keep the OFL files next to them).
- Content lives in `sounds.json`; adding or replacing sounds must never need an `index.html` edit.
- New per-sound or per-concept data → optional field in `sounds.json` with a sensible default, documented in `README.md`.
- Errors a non-developer can cause (bad path, bad JSON) are reported on the page in plain words.
- Copy: short plain sentences, no em-dashes, units with a space ("250 ms").
- Keep third-party recordings and private documents out of this repo: everything here is public once Pages is on.

## Commands

- Setup: `python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt && .venv/bin/python -m playwright install chromium`
- Preview: `python3 tools/serve.py` → http://localhost:8000/ (avoid plain `http.server`: its backlog of 5 drops parallel sound fetches)
- Checks before every push: `.venv/bin/python tests/check_page.py` (default, extended and truncated configs; screenshots in `tests/out/`)
- Regenerate samples: `cd tools && ../.venv/bin/python make_sounds.py` (all banks; bank a must stay byte-identical to `sounds/*.wav`), then copy chosen files from `tools/web16/` (bank a) and `tools/web16/b/`, `tools/web16/c/` into `sounds/`, `sounds/b/`, `sounds/c/` by hand
- Submission: `tools/selection.py join|slice` (see README). The shared page plays `submission/`; dev banks keep the originals
- The brief and the bank b/c briefs (`bank_briefs_b_c.md`) live in `private/` (git-ignored, never commit them)
