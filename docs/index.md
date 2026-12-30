# aero-vector

aero-vector predicts how US domestic airline passenger demand responds to a flight
schedule, so a proposed schedule change can be scored by its effect on demand before anyone
commits to it. It is built for airline network planners: the people who decide which routes
to fly, how often, and at what times.

## How it works

1. **Market demand:** a gravity model estimates travel between two cities from their size and
   the distance between them.
2. **Share of demand:** a vectorized QSI (Quality of Service Index) scores each itinerary in a
   market and splits the market's demand in proportion, computed for all markets at once.
3. **Calibration:** the QSI weights are fitted so predicted itinerary shares match the
   observed shares in DB1B, the US DOT Origin and Destination Survey (a 10% sample of
   domestic tickets).

On top of the model, an LLM searches for better schedules in a loop: it proposes a change,
the model scores it, and the change is kept only if it beats the best schedule so far.

## Constraints

- **US domestic only.** This matches DB1B's coverage.
- **Non-US place ids are allowed in the schema, but empty.** The schema accepts non-US place
  ids; in the shipped target they carry no data and nothing is scored.
- **Public data only.** Every input is freely obtainable, so anyone can reproduce the model.
  Schedules come from two BTS (Bureau of Transportation Statistics) datasets: On-Time
  Performance and T-100 Segment.

## Data

- What DB1B and DB1C are, and how they are fetched: [db1c.md](db1c.md)
- How airports map to CBSAs, how CBSA distances are measured, and the rules for rural
  airports, territories and same-CBSA pairs: [geography.md](geography.md)
- The market-size target (pair universe, zero rule, year) and the error metrics:
  [market_size.md](market_size.md)

## Gravity baseline results

`uv run python -m aero_vector.gravity_baseline --year 2023 --seed 0` fits two gravity variants
against the market-size target and writes `results/gravity_baseline_<year>.json`. It needs the
target (`market_size`) and the CBSA distances (`geography --build`). The same inputs and seed
always give the same file.

- `schema_version`: integer, currently `1`; bumped when a field is renamed, removed or changes meaning.
- `year`, `seed`, `target_file`: what the run used.
- `test_fraction`: share of pairs held out; `pairs`, `train_pairs`, `heldout_pairs`: pair counts.
- `variants`: an object keyed by variant name, `distance_only` and `constant_mass`. Each holds:
  - `parameters`: the fitted values. `distance_only`: `intercept`, `slope`, with
    `passengers = intercept + slope * ln(miles)`. `constant_mass`: `scale`, `decay`, with
    `passengers = scale * miles ** -decay` (masses held constant), plus `train_pairs_fitted`, the
    training pairs with passengers above zero that the log fit used. Both also carry `train_pairs`.
  - `mse`, `mae`: error in passengers on the held-out pairs.
  - `log_mse`, `log_mae`: the same on `log1p` scale.
  - `heldout_pairs`: number of held-out pairs the errors are over.

The baseline is the figure the QSI stage later tries to beat.

## Population input

Origin and destination population are the masses of a third gravity variant, `population`:
`passengers = scale * (pop_a * pop_b) ** alpha * miles ** -decay`.

- **Source:** US Census Bureau Population Estimates Program, CBSA totals 2020-2023 (public, free),
  `POPESTIMATE2023`. The URL, vintage year and SHA-256 are pinned in `data/population_pins.json`.
  `uv run python -m aero_vector.population --pin` records the checksum once and `--fetch` verifies
  it; the raw file lands in `data/raw/population/`, which is git-ignored.
- **Delineation:** the estimates must be on the CBSA delineation recorded for the geography files
  (OMB Bulletin 23-01). A mismatch stops the run with an error.
- **Run:** `uv run python -m aero_vector.gravity_population --year 2023 --seed 0` rewrites
  `results/gravity_baseline_<year>.json` (same `schema_version`, new fields below) and writes
  `results/population_exclusions_<year>.json`.
- **Exclusions:** a CBSA with no usable population row is listed in the exclusion report with the
  count and the reason. Pairs touching it are not scored by the population variant; the
  distance-only baseline is scored on the same pairs when the gain is measured.

New fields in the results file:

- `variants.population`: `parameters` (`scale`, `alpha`, `decay`, and the training-pair counts),
  `mse`, `mae`, `log_mse`, `log_mae` on the held-out pairs that have population at both ends,
  `heldout_pairs`, `heldout_pairs_without_population`, `distance_only_same_pairs` (the baseline's
  four metrics on those same pairs), `gain_over_distance_only` (baseline minus variant for each
  metric; positive means the population variant has lower error) and `beats_distance_only`
  (per metric, true when the variant's error is lower).
- `holdout_cbsas`: the same variants scored on a split that holds out whole CBSAs
  (`holdout_fraction`, `train_pairs`, `heldout_pairs`, and `variants`, each with the metrics above).
- `population_input`: source, URL, `vintage_year`, `column`, `sha256`, `delineation`, the CBSA counts
  and `pairs_without_population`.

## Income input

Median household income is the mass of two more gravity variants, `income_metro` and
`income_wider_area`: `passengers = scale * (inc_a * inc_b) ** alpha * miles ** -decay`, fitted by the
same code as `population`. They are compared with the distance-only baseline and with population alone.

- **Source:** US Census Bureau American Community Survey (ACS) 5-year estimates, table **B19013**
  (median household income in the past 12 months, variable `B19013_001E`), vintage **2023**
  (2019-2023), from the open Census data API (public, no key or login). The URLs, vintage year and
  SHA-256 of both downloads are pinned in `data/income_pins.json`.
  `uv run python -m aero_vector.income --pin` records the checksums once and `--fetch` verifies them;
  the raw files land in `data/raw/income/`, which is git-ignored.
- **Delineation:** the estimates must be on the CBSA delineation recorded for the geography files
  (OMB Bulletin 23-01), checked the same way as population. The CBSA code is the same key population
  uses (the five-digit CBSA code as a string).
- **Two values per CBSA:** `metro` is the CBSA's own median household income. `wider` is the median
  household income of the **combined statistical area (CSA)** the CBSA belongs to, taken from the ACS
  CSA table; CBSA to CSA membership comes from the Census delineation file `geography` already pins
  (`CSA Code` column). A CBSA that is in no CSA is its own wider area, so its `wider` equals its
  `metro`.
- **Run:** `uv run python -m aero_vector.gravity_income --year 2023 --seed 0` (after
  `population --fetch`, `income --fetch` and `geography --fetch`) rewrites
  `results/gravity_baseline_<year>.json` and writes `results/population_exclusions_<year>.json` and
  `results/income_exclusions_<year>.json`. The same inputs and seed give the same file.
- **Exclusions:** a CBSA with no usable metro income, or whose CSA has none, is listed in the income
  exclusion report with the count and the reason. Nothing is filled with zero. Pairs touching it are
  not scored by the income variants; the baseline and population are scored on the same pairs.

New fields in the results file (same `schema_version`):

- `variants.income_metro`, `variants.income_wider_area`: `parameters` (`scale`, `alpha`, `decay`,
  training-pair counts), `mse`, `mae`, `log_mse`, `log_mae` on the held-out pairs that have
  population and income at both ends, `heldout_pairs`, `heldout_pairs_without_income`,
  `distance_only_same_pairs` and `population_same_pairs` (those models' four metrics on the same
  pairs), `gain_over_distance_only` and `gain_over_population` (per metric, `absolute` is the other
  model's error minus the income variant's and `percent` is that as a percent of the other model's
  error, `null` if that error is zero; positive means income has lower error), and
  `beats_distance_only` / `beats_population` (per metric, true when the income variant's error is
  lower). A null or negative gain over population is recorded as a result.
- `holdout_cbsas.variants` carries the same two blocks for the split that holds out whole CBSAs.
- `income_input`: source, table, variable, `vintage_year`, URLs, `sha256` per file, `delineation`,
  the CBSA counts and `pairs_without_income`.

## Next

- Setup, run and test commands: [README](../README.md)
- Contributor and agent guidance: [CLAUDE.md](../CLAUDE.md)
