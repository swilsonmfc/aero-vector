# Market-size target and error metrics

`python -m aero_vector.market_size --year 2023 --seed 0` builds the **control market size** per
CBSA pair from DB1C and reports how far a predictor is from it. Inputs are the pinned DB1C
coupon files ([db1c.md](db1c.md)) and the geography files ([geography.md](geography.md)).

## The target

- **Market.** One `(ItinID, MktID)` of DB1C. Its origin is the first coupon's origin and its
  destination the last coupon's destination, ordered by `SeqNum`.
- **Pair universe.** Every **undirected** pair of two **different** CBSAs (`cbsa_a < cbsa_b`)
  among the CBSAs of `data/geography/cbsa_distance.csv`: US domestic, one row per pair, A to B
  and B to A counted together. Same-CBSA markets and markets with an end airport in no CBSA
  (rural airports, territories) are dropped. The number of pairs for the year is
  `pair_universe.pairs` in the report file.
- **Sample scale-up.** DB1B is a 10% sample, so `SAMPLE_RATE = 0.1` and each count is
  multiplied by `1 / 0.1 = 10`. Pass `--sample-rate 1` for a full count.
- **Zero rule.** A pair in the universe with no DB1C passengers has target `0`. It is a row in
  the target file, never a missing one.
- **Year.** A single parameter, `--year` (default `DEFAULT_YEAR` in `fetch_db1b.py`), checked
  against the year in `data/db1b_pins.json` and recorded in the report.

## Metrics

`metrics()` returns `mse`, `mae` (passengers) and `log_mse`, `log_mae`. The log form is
`log1p`: a target of 0 maps to 0, so the zero rule needs no special case. Predictions are
floored at 0 before the log.

The report has two parts, both from `random.Random(seed)`, so the same seed gives identical
numbers:

- **Random pairs:** `repeats` (at least 10) random splits of pairs, 20% held out each time;
  mean and standard deviation of each metric.
- **Held-out CBSAs:** one split where 30% of CBSAs are held out. Test pairs have both CBSAs
  held out, training pairs have neither, and pairs with one held-out CBSA are in neither set,
  so no held-out CBSA appears in training.

The predictor here is only a reference: the training mean for every pair. The gravity
baseline is a later story and plugs in as a `fit` function.

## Output

`results/market_size_target_<year>.csv` and `results/market_size_report_<year>.json`
(`schema_version` 1: year, seed, sample rate, DB1B pins vintage, universe counts, the target's
SHA-256, split counts and metrics). Running needs the raw DB1C files, so a person with network
runs `fetch_db1b`, `geography --build` and this module once and commits `results/`.
