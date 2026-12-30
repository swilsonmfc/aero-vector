# aero-vector

aero-vector predicts how US domestic airline passenger demand responds to a flight schedule
(a gravity model for market size, a vectorized QSI for itinerary share, calibrated on DOT
DB1B), and uses an LLM loop to search for better schedules. See [docs/index.md](docs/index.md).

## Commands

Run from the repo root. Needs uv and Python 3.12+ (pinned in `mise.toml`).

Setup:

```sh
uv sync
```

Run (no CLI entry point yet; this checks the package imports):

```sh
uv run python -c "import aero_vector; print(aero_vector.__doc__)"
```

Test:

```sh
uv run pytest
```

Lint:

```sh
uv run ruff check .
```

## Layout

- `src/aero_vector/`: the Python package (src layout, built with hatchling)
- `tests/`: pytest tests
- `docs/`: documentation, starting at `docs/index.md`
- `work/<TICKET>/`: plan-of-record per ticket (factory), not product code
- `frontend/`: Vite + vanilla TypeScript placeholder (npm only; Node pinned in `mise.toml`).
  From `frontend/`: `npm ci`, `npm run build` (runs `tsc` then Vite), `npm run preview`,
  `npm test` (build, then checks `dist/` is served with HTTP 200).

## Constraints

- **US domestic markets only.** International markets are out of scope.
- **Non-US place ids are allowed in the schema, but empty.** The schema accepts non-US place
  ids; in the shipped target they carry no data and nothing is scored.
- **Public data only.** No licensed sources. Every input must be freely obtainable so anyone
  can reproduce the model; schedules come from BTS On-Time Performance and T-100 Segment.
- Predict passengers and share, not fares or revenue.
- Do not hand-edit `uv.lock`; change dependencies in `pyproject.toml` and re-lock.
