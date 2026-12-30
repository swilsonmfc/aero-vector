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

## Next

- Setup, run and test commands: [README](../README.md)
- Contributor and agent guidance: [CLAUDE.md](../CLAUDE.md)
