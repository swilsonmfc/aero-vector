# AV-4 — tasks

- [x] 1. Add `.github/workflows/ci.yml` with triggers and `permissions: contents: read`.
- [x] 2. Add the `python` job (uv sync --locked, ruff, pytest) in the same file.
- [x] 3. Add the `frontend` job (npm ci, npm run build, working-directory `frontend`) in the same file.
- [x] 4. Run the suite locally (pytest and `npm test`, which runs the front-end build) — green.
