# AV-2 — spec

Drift from the draft: AV-1 has landed (`pyproject.toml`, `uv.lock`, `mise.toml`, `src/aero_vector/`, `tests/`). It ships no CLI or entry point, and the Vite front end (AV-3) is not on this branch. So commands are written only for what exists: `uv sync`, `uv run pytest`, `uv run ruff check .`, and a one-line import for Run. The front end is named as arriving with AV-3, with no commands invented for it.

## Changes
- `README.md`: Setup, Run, Test (+ Lint) sections with the exact commands; link to `docs/index.md`.
- `docs/index.md` (new): one-screen orientation, purpose and constraints, per `knowledge/repos/aero-vector/alignment.md`. Public-data-only language; no licensed sources named as inputs.
- `CLAUDE.md` (new): the same command block as README, package layout, constraints.

## Verification per acceptance item
1. README commands: ran each from the synced worktree (`uv sync`, the import one-liner, `uv run pytest`).
2. `docs/index.md` length and content: read the file; short enough for one screen.
3. Links: checked every relative link resolves with a file listing.
4. `CLAUDE.md` content: read the file.
5. Command parity: the command block is copied verbatim into both files and compared by reading.
6. README clarity: judgment, no test (dec-069).

## Non-Goals and Non-Functional
Docs only: no source, config or dependency changes. No model detail beyond a short orientation.
