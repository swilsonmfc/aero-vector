# AV-10 — spec

AV-8, AV-9 and AV-7 are on `main`, so the layout is known: `src/aero_vector/market_size.py`
(pairs, `metrics`, `random_split`, `cbsa_holdout_split`), `gravity_baseline.py` (`assemble_inputs`,
`fit_distance_only`, `fit_constant_mass`, `run_fit`, results file `results/gravity_baseline_<year>.json`),
`geography.py` (pins pattern, `download`, delineation vintage in `data/geography_pins.json`).

## Approach

1. **`src/aero_vector/population.py`** (new): pins file `data/population_pins.json` (Census CBSA
   population estimates `cbsa-est2023-alldata.csv`, URL, vintage year 2023, sha256, and the delineation
   source/date). `--pin` / `--fetch` reuse `fetch_db1b.download` into the git-ignored `data/raw/population/`
   (`data/raw/` is already in `.gitignore`). `load_population` parses the CSV into `{cbsa: population}`
   (metro and micro rows only), verifying the checksum when pinned. `check_delineation` compares the
   delineation recorded in the population pins against `data/geography_pins.json` and raises on a
   mismatch (reported, not patched). `join_population` matches the pair-universe CBSAs to population and
   returns the exclusions; `write_exclusion_report` writes `results/population_exclusions_<year>.json`
   with count, reason and codes.
2. **`src/aero_vector/gravity_population.py`** (new): population variant
   `passengers = scale * (pop_a * pop_b) ** alpha * miles ** -decay`, fitted by least squares in logs
   (two regressors, normal equations, deterministic, no new dependency) on training pairs with passengers
   > 0 and population for both ends. It reuses `gravity_baseline.assemble_inputs`, the baseline fits and
   `market_size.metrics`, the `random_split` seed split of `run_fit`, and `cbsa_holdout_split`. The run
   writes the same `gravity_baseline_<year>.json` (same `schema_version`; additive fields): variant
   `population`, a `holdout_cbsas` block scoring every variant on the whole-CBSA split, and per metric
   `gain_over_distance_only` (baseline minus variant, scored on the same pairs) plus `beats_distance_only`.
   Pairs with an excluded CBSA are not scored by the population variant; the distance-only baseline is
   also scored on those same pairs for the gain, and the counts are recorded.
3. **Docs**: `docs/index.md` names the population input, its source, the new fields and the exclusion
   report.

## Acceptance → verification

| # | Item | Verified by |
|---|---|---|
| 0 | public source, URL, vintage, checksum, raw git-ignored | `tests/test_population.py` (pins, checksum mismatch); `.gitignore` already has `data/raw/` |
| 1 | exclusion report, no silent drop | `tests/test_population.py` (report counts/reason) |
| 2 | join on fixture incl. unmatched and same-CBSA pair | `tests/test_population.py` with `tests/fixtures/` CSV |
| 3 | population variant, same splits/universe | `tests/test_gravity_population.py` |
| 4 | MSE/MAE (passengers and log), incl. CBSA holdout, same metric code | `tests/test_gravity_population.py` |
| 5 | written to the same results file with gains | `tests/test_gravity_population.py` |
| 6 | reproducible | `tests/test_gravity_population.py` (two runs identical) |
| 7 | beats baseline or says so plainly | results file `beats_distance_only` and gain fields (a test on synthetic data that follows a gravity law); real-data outcome reported in the PR if the raw data can be fetched |
| 8 | pytest, ruff, lock | `prod-code-test` runs; no dependency change |

## Non-Goals held

No income, no results page, no change to target/splits/metrics/baseline fits; the baseline code is
imported, not edited. Non-Functional: the vintage mismatch raises; tests use fixtures, no network.
