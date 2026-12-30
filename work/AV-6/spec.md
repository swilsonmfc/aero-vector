# AV-6 — spec

## Approach

Live code is a bare package (`src/aero_vector/__init__.py`), one smoke test, `dependencies = []`,
and a `.gitignore` with no data dir. The draft matches; two refinements:

- Pins live in `data/db1b_pins.json` (committed), raw files in `data/raw/` (git-ignored).
- BTS publishes DB1B as three tables x four quarters (`PREZIP/Origin_and_Destination_Survey_DB1B{Coupon,Market,Ticket}_<year>_<q>.zip`),
  so "one year" is 12 pinned files. The coupon table is what the ticket calls DB1C.
- I cannot reach the network from the build, so the SHA-256 values and the vintage are not
  invented: the pins file ships with `sha256: null` and `vintage: null`, and the fetch refuses
  to run on unpinned entries. `python -m aero_vector.fetch_db1b --pin` downloads the files once
  and writes the checksums and vintage; a person runs it and commits the result.

## Changes

- `docs/db1c.md` (new) + link from `docs/index.md`: tables, fields, sampling, BTS source.
- `pyproject.toml`: add `httpx` dependency; `uv.lock` re-locked via `prod-code-test --lock`.
- `.gitignore`: `data/raw/`.
- `data/db1b_pins.json` (new): year, vintage, per-file name/url/sha256.
- `src/aero_vector/fetch_db1b.py` (new): `download` (chunked stream to `.part`, hashed on the fly, length and SHA-256 checked, renamed only when valid), `fetch`, `pin`, `main` (non-zero exit on `FetchError`).
- `tests/test_fetch_db1b.py` (new): stubbed `httpx.MockTransport`, no network.

## Acceptance -> verification

1. DB1C description: judgment, no test (dec-069).
2. One configured year, pinned URLs, SHA-256 mismatch -> non-zero exit: `test_checksum_mismatch_fails`, `test_main_exit_code_nonzero`, `test_fetch_downloads_all_pinned_files`.
3. Chunked: `test_download_reassembles_response_larger_than_chunk` (chunk size 1 KiB, payload > chunk).
4. `.gitignore`: `test_raw_dir_is_git_ignored` runs `git check-ignore`.
5. Dependency + lock: `uv sync` / `uv run pytest` in the suite run; lock via `--lock`.
6. Year/vintage recorded; mismatch refused: `test_year_disagreement_refused`.
7. Stubbed good / mismatch / truncated: `test_good_payload_passes`, `test_checksum_mismatch_fails`, `test_truncated_response_fails`.
8. Ruff: lint run.

## Non-Goals / Non-Functional

No modelling, no multi-year, no crosswalk, no raw data in git. Public BTS URLs only; tests use a mock transport.
