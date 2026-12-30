# AV-11 — Income input: spec

Draft check against live code: AV-8, AV-9, AV-10 are on `main`. The layout is `population.py`
(loader, pins, exclusion report), `gravity_population.py` (population variant, `run_fit`/`run`),
`gravity_baseline.py`, `market_size.py` (`metrics`, splits, `METRIC_NAMES`), and the frontend reads
`variants.<name>.{mse,mae,...}` from the results file. Income copies the population shape and
reuses its model code.

## Approach

- `src/aero_vector/income.py` (new): loader for ACS 5-year B19013 (median household income),
  pinned in `data/income_pins.json` (source, table, vintage, URLs, SHA-256, same delineation as
  geography, checked the same way population does). Two API downloads: CBSA level and combined
  statistical area (CSA) level. Raw files go to `data/raw/income/` (git-ignored). Parsing drops
  Census null/negative sentinels. CBSA to CSA membership comes from the delineation file geography
  already pins (`data/raw/geography/list1_2023.xlsx`, columns `CBSA Code`, `CSA Code`).
  - Metro value: the CBSA's own median household income.
  - Wider-area value: the median household income of the CSA the CBSA belongs to; a CBSA in no CSA
    is its own wider area (wider value equals metro value). Documented in `docs/index.md`.
  - `join_income(cbsas, income, csa_of, csa_income)`: per CBSA `{"metro", "wider"}`, plus one
    exclusion row per CBSA with no metro income or no wider-area income (reason named). No zero fill.
  - `exclusion_report`, `write_exclusion_report`: counts and listing, written to
    `results/income_exclusions_<year>.json`.
- `src/aero_vector/gravity_income.py` (new): income variants through the existing
  `gravity_population.fit_population` (it takes any CBSA-to-mass table, so the same model code fits
  population, metro income and wider-area income). `run_fit` calls `gravity_population.run_fit`, then
  adds `income_metro` and `income_wider_area` variants to `variants` and `holdout_cbsas.variants`.
  Each income block is scored on held-out pairs that have population and both income values at both
  ends, with the distance-only baseline and population scored on exactly those pairs, and reports
  `gain_over_distance_only` and `gain_over_population` as absolute and percent change per metric
  (positive = lower error). Negative or null gain is a result (`beats_*` flags), never an error.
  The results file keeps the same schema; new fields `income_input` and the per-variant blocks.
  Writes the same `results/gravity_baseline_<year>.json` and the exclusion report.
- `docs/index.md`: new "Income input" section (source, table, vintage, wider-area definition, run,
  fields). `.gitignore` already covers `data/raw/`.
- No new dependency (httpx, openpyxl already present); `uv.lock` untouched.

## Acceptance to test

1. Source, table, vintage in docs and pins: `tests/test_income.py::test_repo_pins_*` (pins public
   URL, table B19013, delineation matches geography); docs read by judgment of the text only via
   the pins test, no keyword check of the docs.
2. Join reports unmatched endpoints, no zero fill: `test_join_lists_unmatched_and_never_fills_zero`.
3. Metro and wider values on a fixture endpoint: `test_metro_and_wider_values_for_an_endpoint`.
4. Loader fixture (row count, no null/negative, same CBSA code key as population):
   `test_parse_fixture_*`, `test_join_keys_match_population_keys`.
5. Three-way held-out error, income gains vs baseline and population (absolute and percent), null
   gain reported: `tests/test_gravity_income.py`.
6. Reproducibility: `test_same_seed_gives_identical_results` and `run` twice on a temp world.
7. `uv run pytest` / `uv run ruff check .` pass, public data only: judgment, no test (dec-069).

## Non-Goals held
No population or baseline changes (reused as-is), no frontend, no county/tract income, no other inputs.

## Non-Functional held
Public Census ACS API, no key or login. Tests use a checked-in fixture and temp files; no network.
