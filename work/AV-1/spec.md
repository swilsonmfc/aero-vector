# AV-1 — spec

The repo holds only `README.md` and `.git`, so everything is new. No drift from the draft.

## Changes
- `pyproject.toml`: src layout (hatchling), empty runtime deps, `[dependency-groups] dev` with pytest and ruff, pytest and ruff config.
- `.python-version` (3.12), `src/aero_vector/__init__.py` (docstring only), `tests/test_smoke.py`.
- `.gitignore`, `.editorconfig`, `LICENSE` (MIT).
- `uv.lock` generated with `prod-code-test --lock`.

## Verification per acceptance item
1. `uv sync` exits 0: the lock is generated and the suite runs in the synced env.
2. `uv run pytest` runs `tests/test_smoke.py`: the full-suite run.
3. Smoke test imports `aero_vector` and asserts it: `tests/test_smoke.py`.
4. `uv run ruff check .` exits 0: the lint run.
5. pytest and ruff config in `pyproject.toml`, interpreter pinned in `.python-version`: judgment, read the files; no test.
6. `uv.lock` committed and in sync: `--lock` output, checked in the commit.
7. `.gitignore`, `.editorconfig`: read the files; no test.
8. `LICENSE` is the MIT text: read the file; no test.

## Non-Goals and Non-Functional
No domain code, CI, packaging or hooks. Python and tools are pinned in files, and runtime dependencies are empty.
