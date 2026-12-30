# AV-6 — ICA (pulled 2026-12-30T12:10:26Z)

## Intent

Scripted one-year BTS DB1B/DB1C fetch: pinned URLs and checksums, chunked reads, raw data dir git-ignored, HTTP client added and re-locked, year and vintage recorded, tests against a stubbed response; first records what DB1C is (tables, fields, sampling).

## Context

Part of the epic **Demand model inputs** (`demand-model-inputs`), stage 1, Docs, data and geography, item 1.2.

Stage goal: The standing docs agree with the plan, DB1C is pulled reproducibly and its layout is recorded, and the airport-to-CBSA map and CBSA distances exist. Each merges on its own and nothing later can start without them.

The stage is done when CLAUDE.md and docs/index.md allow non-US place ids in the schema; a scripted, checksummed one-year DB1C fetch runs with raw files git-ignored and a recorded description of what DB1C is; the crosswalk and distance files are generated with one recorded CBSA delineation.

Repo: aero-vector

## Non-Goals

- No modelling, calibration or QSI use of the data; this ticket only fetches it and records what it is.
- No multi-year or incremental fetch: one year, one vintage.
- No airport-to-CBSA crosswalk or distance files (separate stage 1 items).
- No committing raw data or checksummed payloads to git.

## Non-Functional

- Public data only: URLs point to freely downloadable BTS/DOT sources, no credentials or licensed mirrors.
- Reproducible: the same pinned URLs and checksums give the same raw files on any machine.
- CI and tests never touch the network.
