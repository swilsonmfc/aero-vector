# AV-7 — Geography reference: spec

## Approach

One module, `src/aero_vector/geography.py`, builds two files from three pinned public inputs
(the same pin-and-checksum pattern as `src/aero_vector/fetch_db1b.py`, whose `download()` it
reuses):

- FAA NASR `APT_BASE.csv`: public-use airports with county and state.
- Census CBSA delineation file (`list1`, xlsx): county to CBSA, with the delineation date.
- Census Gazetteer CBSA file: internal point (lat/lon) and land area per CBSA.

Outputs go to `data/geography/`: `airport_cbsa.csv`, `cbsa_distance.csv`, `provenance.json`.
The generator reads only `data/raw/geography/` (git-ignored); the network is used only by
`--fetch` / `--pin`, never by `--build`. Rules and why are in `docs/geography.md`.

Dependency added: `openpyxl` (reads the Census xlsx), re-locked with
`prod-code-test --lock`.

## Files

- `src/aero_vector/geography.py`: parse, crosswalk, distance, write, CLI.
- `data/geography_pins.json`: URLs, SHA-256 (null until `--pin`), delineation vintage.
- `docs/geography.md`: the recorded rules; `docs/index.md` links to it.
- `tests/test_geography.py`: fixtures-based tests of the rules and invariants, plus the same
  invariants over the committed files when present.

## Acceptance to test

1. Crosswalk one row per airport: `test_crosswalk_one_row_per_airport`.
2. Distance file one row per pair: `test_distance_rows_are_unique_sorted_pairs`.
3. Vintage and byte-identical regeneration: `test_provenance_records_vintage`,
   `test_regeneration_is_byte_identical`.
4. Rural rule: `test_rural_airport_kept_with_marker`.
5. Territory rule: `test_territory_airports_marked`, `test_rules_doc_states_treatments`.
6. Same-CBSA rule: `test_same_cbsa_pair_uses_internal_distance`.
7. Whole-file invariants: `test_distances_finite_non_negative`.
8. Spot checks of 3+ pairs against published city-pair distances, 2% tolerance:
   `test_reference_pairs`.
9. Dependency and lock: `prod-code-test --lock`; full suite and ruff.
10. Written rules: judgment, no test (dec-069).

## Non-Goals / Non-Functional

No fetch of DB1C, no consumers of the files, one vintage only. Rows are sorted and miles are
formatted `%.3f`, so regeneration produces no diff. The build step needs no network.

## Known limit of this build

The build environment had no network, so the pins carry no checksums and the output files are
not committed. A person with network runs `--pin` and then `--build` once and commits the
result (see `docs/geography.md`). Tests exercise the whole pipeline on fixtures.
