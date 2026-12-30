# AV-8 — Market-size target and error metrics: spec

## Approach

One new stdlib-only module, `src/aero_vector/market_size.py` (no new dependency, so no
re-lock). It reuses `fetch_db1b` (`load_pins`, `check_year`, pinned DB1C coupon file names) and
reads `data/geography/airport_cbsa.csv` and `cbsa_distance.csv` from AV-7.

- Market = `(ItinID, MktID)` of DB1C; origin = first coupon's origin, destination = last
  coupon's destination. Airports map to CBSAs; unmapped or same-CBSA markets are dropped.
- Pair universe: undirected pairs of two different CBSAs in `cbsa_distance.csv`.
- Target: sampled count times `1 / sample_rate` (0.1 gives x10); universe pairs with no
  passengers get 0.
- `metrics()`: MSE/MAE in passengers and on `log1p` scale (predictions floored at 0).
- `run_report()`: >= 10 random-pair splits plus one hold-out-CBSAs split, all from one
  `random.Random(seed)`; the predictor is a pluggable `fit` (default: training mean, a
  reference only, not a gravity fit).
- `build_all()` writes `results/market_size_target_<year>.csv` and
  `results/market_size_report_<year>.json` (`schema_version` 1).
- Docs: `docs/market_size.md`, linked from `docs/index.md`.

## Acceptance to test (`tests/test_market_size.py`)

1. Scale-up: `test_scale_up_by_sampling_rate`.
2. Universe documented in code and docs, and counted: module docstring, `docs/market_size.md`,
   `test_universe_is_undirected_distinct_cbsas`, `pair_universe.pairs` in
   `test_end_to_end_writes_versioned_files`.
3. Zero rule: `test_zero_rule_pair_with_no_passengers_is_zero_not_missing`.
4. Year parameter recorded: `test_end_to_end_writes_versioned_files`, `test_wrong_year_rejected`.
5. Four metrics against hand values: `test_metrics_match_hand_computed_values`.
6. Repeated splits, mean and std, >= 10: `test_report_has_repeats_mean_and_std`,
   `test_fewer_than_ten_repeats_rejected`.
7. CBSA hold-out: `test_holdout_cbsas_never_appear_in_training`.
8. Same seed, same numbers: `test_same_seed_gives_identical_numbers` and the byte-identical
   check in the end-to-end test.
9. Results file with year, seed, split counts, metrics: end-to-end test.

## Non-Goals / Non-Functional

No gravity fit, QSI, fares or international markets. Public DB1B files only. All randomness
comes from the seed.

## Known limit of this build

The build environment has no network and no raw DB1C, so the real `results/` files are not
committed; a person with network runs `fetch_db1b --pin`, `geography --build`, then this
module, and commits the result (see `docs/market_size.md`). Tests run the whole pipeline on
fixtures.
