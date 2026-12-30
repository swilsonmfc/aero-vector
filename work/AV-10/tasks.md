# AV-10 — tasks

- [x] 1. `data/population_pins.json`, `src/aero_vector/population.py` (pins, fetch, parse, delineation check, join, exclusion report)
- [x] 2. `tests/test_population.py` + `tests/fixtures/cbsa_population_fixture.csv`
- [x] 3. `src/aero_vector/gravity_population.py` (population variant, CBSA holdout, gains, results file)
- [x] 4. `tests/test_gravity_population.py`
- [x] 5. `docs/index.md` (population input, source, new fields)
- [x] 6. lint, full suite, commit, publish

Note: the pins file's `sha256` is `null` until a person runs `population --pin` with network access
(the build host has none); the run records the actual checksum in the results file either way, and
`--fetch` refuses an unpinned file.
