# AV-4 — spec

One new file, `.github/workflows/ci.yml`. Checked against the live repo: `pyproject.toml`
(dev group has pytest and ruff; `uv.lock` committed), `frontend/package.json` (`build` =
`tsc && vite build`, `frontend/package-lock.json` committed), `mise.toml` (uv 0.8.22,
Node 22.12.0), `.python-version`.

- Triggers: `push` to `main`, and `pull_request`. Top-level `permissions: contents: read`.
- `python` job: checkout, `astral-sh/setup-uv@v6` (pinned uv 0.8.22 as in `mise.toml`,
  `enable-cache: true`), then `uv sync --locked`, `uv run ruff check .`, `uv run pytest`
  (the commands in `CLAUDE.md`). `--locked` fails when `uv.lock` is stale.
- `frontend` job: `defaults.run.working-directory: frontend`, checkout,
  `actions/setup-node@v4` (Node 22.12.0, `cache: npm` keyed on
  `frontend/package-lock.json`), `npm ci`, `npm run build`.
- No `needs:` anywhere, no matrix, no deploy job (Non-Goals). Actions pinned to majors.

## Verification per acceptance item

1. File exists, triggers, YAML: read from the file; GitHub validates the YAML on the first run; no repo test (adding
   PyYAML would change the lockfile for a one-file config).
2. Python step order and fail-on-nonzero: GitHub's default step behavior; order read from the file.
3. Front-end steps: same.
4. No `needs:`: read from the file.
5. Green on the PR head commit: shown by the first Actions run on the draft PR.
6. `--locked` enforcement: behavior of `uv sync --locked`, which the job runs.
