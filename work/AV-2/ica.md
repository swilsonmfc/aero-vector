# AV-2 — ICA (pulled 2026-12-21T23:25:36Z)

## Intent

docs/index.md, a README with setup/run/test commands for the Python package (AV-1) and the Vite front end (AV-3), and the repo's CLAUDE.md.

## Context

Part of the epic **Setup Repo** (`setup-repo`), its build list, item 2.

Comes after: 1 (AV-1)

Repo: aero-vector

## Non-Goals

- Scaffolding the Python package, its tooling or tests (that is AV-1; this ticket documents what AV-1 produces).
- Documenting the gravity model, QSI, DB1B calibration or the schedule-search loop in depth; `docs/index.md` orients and links, it does not specify the model.
- Any change to code, CI or dependencies.

## Non-Functional

- Docs only: no source, config or dependency changes.
- Use public-data-only language consistent with `knowledge/repos/aero-vector/alignment.md`; do not mention licensed sources as inputs.
