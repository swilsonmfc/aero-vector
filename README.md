# aero-vector

aero-vector predicts how US domestic airline passenger demand responds to a flight schedule.
For what it is for and its constraints, see [docs/index.md](docs/index.md).

## Setup

You need [uv](https://docs.astral.sh/uv/) and Python 3.12 or newer. The repo pins both in
`mise.toml`; if you use [mise](https://mise.jdx.dev/), run `mise install` first. Then, from
the repo root, install the package and its dev tools:

```sh
uv sync
```

## Run

The package has no command-line entry point yet. To check that it is installed and
importable:

```sh
uv run python -c "import aero_vector; print(aero_vector.__doc__)"
```

The Vite front end is added separately (AV-3) and is not in the repo yet.

## Test

```sh
uv run pytest
```

Lint with:

```sh
uv run ruff check .
```

## Layout

- `src/aero_vector/`: the Python package
- `tests/`: pytest tests
- `docs/`: documentation, starting at [docs/index.md](docs/index.md)
- `CLAUDE.md`: guidance for contributors and coding agents, see [CLAUDE.md](CLAUDE.md)
