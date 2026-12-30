# AV-7 — ICA (pulled 2026-12-30T13:26:41Z)

## Intent

Airport-to-CBSA crosswalk and CBSA-to-CBSA distance, with the rules for rural airports, territories, same-CBSA pairs and one delineation vintage (A9 to A11). Sequenced after the data pull because both change pyproject.toml and uv.lock.

## Context

Part of the epic **Demand model inputs** (`demand-model-inputs`), stage 1, Docs, data and geography, item 1.3.

Stage goal: The standing docs agree with the plan, DB1C is pulled reproducibly and its layout is recorded, and the airport-to-CBSA map and CBSA distances exist. Each merges on its own and nothing later can start without them.

The stage is done when CLAUDE.md and docs/index.md allow non-US place ids in the schema; a scripted, checksummed one-year DB1C fetch runs with raw files git-ignored and a recorded description of what DB1C is; the crosswalk and distance files are generated with one recorded CBSA delineation.

Comes after: 1.2 (AV-6)

Repo: aero-vector

## Non-Goals

- No DB1C fetch or description (AV-6) and no docs or schema changes for non-US place ids.
- No gravity model, QSI or calibration code that consumes the crosswalk or distances.
- No second delineation vintage and no mapping of vintages onto each other.

## Non-Functional

- Public data only and reproducible: the generator needs no licensed source and no network after the inputs are fetched, per the repo's constraints.
- Deterministic output: sorted rows and fixed numeric formatting, so regeneration produces no diff.
- Rebasing on AV-6 is expected to conflict in `pyproject.toml` and `uv.lock`; re-lock rather than merge by hand.
