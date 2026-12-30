# AV-5 — ICA (pulled 2026-12-30T12:10:26Z)

## Intent

Amend the repo's CLAUDE.md and docs/index.md so scoring and the shipped target stay US domestic and the schema allows non-US place ids (empty); the 'International markets' non-goal stays. Note DB1C once the data story confirms what it is. (alignment.md is in the control plane and is changed separately.)

## Context

Part of the epic **Demand model inputs** (`demand-model-inputs`), stage 1, Docs, data and geography, item 1.1.

Stage goal: The standing docs agree with the plan, DB1C is pulled reproducibly and its layout is recorded, and the airport-to-CBSA map and CBSA distances exist. Each merges on its own and nothing later can start without them.

The stage is done when CLAUDE.md and docs/index.md allow non-US place ids in the schema; a scripted, checksummed one-year DB1C fetch runs with raw files git-ignored and a recorded description of what DB1C is; the crosswalk and distance files are generated with one recorded CBSA delineation.

Repo: aero-vector

## Non-Goals

- No change to `knowledge/repos/aero-vector/alignment.md` (control plane, changed separately).
- No removal or rewording of the "International markets" non-goal.
- No code or data-schema implementation: this ticket only states in the docs that the schema allows non-US place ids.
- No DB1C description yet; that is noted once the data story confirms what DB1C is.

## Non-Functional

None.
