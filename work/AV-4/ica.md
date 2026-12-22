# AV-4 — ICA (pulled 2026-12-22T11:39:29Z)

## Intent

GitHub Actions ci.yml with a Python job (uv sync --locked, ruff, pytest) and a front-end job (npm ci, npm run build).

## Context

Part of the epic **Setup Repo** (`setup-repo`), its build list, item 4.

Comes after: 1 (AV-1), 3 (AV-3)

Repo: aero-vector

## Non-Goals

- No deploy, release or publish job.
- No matrix over multiple Python or Node versions.
- Creating the Python project (`pyproject.toml`, `uv.lock`) or the front-end app (`package.json`) is not part of this ticket. Those come from the tickets this one follows.

## Non-Functional

- Third-party actions are pinned to a major version or commit SHA, and the workflow's `permissions` are limited to `contents: read`.
- Dependency caching for uv and npm is enabled where the official setup actions support it, so a warm run needs no full reinstall.
