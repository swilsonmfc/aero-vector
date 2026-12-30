# AV-9 — Spec

Draft check against live code: AV-8's `src/aero_vector/market_size.py` already provides the target
CSV writer (`results/market_size_target_<year>.csv`), `metrics`, `random_split`, `SCHEMA_VERSION`;
`geography.py` writes `data/geography/cbsa_distance.csv` (`cbsa_a,cbsa_b,miles`). The draft's
"touches `__init__.py` / `tests/test_smoke.py`" is off: the new code is one new module and one
new test module. No numerical dependency is needed: both fits are closed-form least squares in
pure Python, so `pyproject.toml` and `uv.lock` are unchanged.

## Approach

New module `src/aero_vector/gravity_baseline.py`:

- `load_target(path)` / `load_distances(path)` read the two CSVs; a missing file raises
  `GravityError`.
- `assemble_inputs(target, distances)` returns `{pair: (miles, passengers)}` for every target pair;
  a target pair with no distance (or a non-positive distance) raises `GravityError` naming the pairs.
  Empty input raises too.
- Split: `market_size.random_split` with `random.Random(seed)` (fixed seed, `TEST_FRACTION`).
- Distance-only: `passengers = a + b * ln(miles)`, ordinary least squares on the training pairs
  (`a`, `b` recorded).
- Constant-mass: `passengers = G * miles^-beta` (all masses folded into the constant `G`),
  least squares of `ln(passengers)` on `ln(miles)` over training pairs with passengers > 0
  (zero pairs cannot be logged; the count used is recorded). `G`, `beta` recorded.
- Metrics: `market_size.metrics` on held-out pairs (no reimplementation); results record
  `mse`, `mae` (and the log-scale pair AV-8 also returns).
- `run(target_path, distance_path, out_path, seed)` builds the results dict and writes
  `results/gravity_baseline_<year>.json` (sorted keys) with `schema_version`, seed, counts and per
  variant `parameters`, `mse`, `mae`, `heldout_pairs`; CLI `python -m aero_vector.gravity_baseline`.

`docs/index.md` gets a "Gravity baseline results file" section with the layout.

## Acceptance → verification

1. Inputs step + clear error on missing input: `tests/test_gravity_baseline.py` (assemble, missing distance, missing file).
2. Distance-only fit recorded: test recovers known `a`, `b` from exact synthetic data.
3. Constant-mass fit recorded: test recovers known `G`, `beta` from exact synthetic data.
4. Metrics from AV-8: test patches/compares held-out result against `market_size.metrics` output.
5. Reproducible: test runs twice and compares results equal.
6. Results file: test loads written JSON and checks the fields.
7. Synthetic fixture, `uv run pytest` / `ruff check .`: run in the build.
8. Docs layout: judgment, no test (dec-069).

Non-Goals held: no QSI, no per-CBSA masses, no results view, target/metrics not rebuilt.
Non-Functional: public data only, deterministic (seeded split, closed-form fits), no new dependency.
