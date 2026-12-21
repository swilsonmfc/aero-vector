# AV-1 — ICA (pulled 2026-12-21T22:33:44Z)

## Intent

uv project with pyproject.toml, uv.lock, .python-version, src/aero_vector package, tests/ with a smoke test, pytest and ruff config, .gitignore, .editorconfig and MIT LICENSE; uv sync and uv run pytest pass.

## Context

Part of the epic **Setup Repo** (`setup-repo`), its build list, item 1.

Repo: aero-vector

## Non-Goals

- No aero-vector domain code (gravity model, QSI, calibration, schedule search); the package is an empty importable skeleton.
- No CI workflow, packaging or publishing setup, and no pre-commit hooks.

## Non-Functional

- Python version and tool configuration are pinned in files (`.python-version`, `uv.lock`) so a fresh clone reproduces the same environment.
- Runtime dependencies stay empty; only dev tools (pytest, ruff) are added, in a dev dependency group.
