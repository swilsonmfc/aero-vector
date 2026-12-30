# AV-11 — ICA (pulled 2026-12-30T18:55:59Z)

## Intent

Public CBSA median household income loaded and joined, with a metro and a wider-area value; error compared with the baseline and with population alone.

## Context

Part of the epic **Demand model inputs** (`demand-model-inputs`), stage 3, Inputs and results view, item 3.2.

Stage goal: Each input has a measured effect on error, and the results are readable as a table and graphs. Population and income change the same model code, so they are sequenced rather than run in parallel; the results view touches only the frontend.

The stage is done when population and income each beat the distance-only baseline on held-out pairs (a null gain of income over population is reported, not failed), and the results page renders the table and graphs from a results file.

Comes after: 3.1 (AV-10)

Repo: aero-vector

## Non-Goals

- No population input or distance-only baseline work: both come from AV-10; this ticket reuses them.
- No results page, table or graphs: those are the stage's frontend items.
- No licensed income sources, and no income below CBSA level (no tract or county series).
- No inputs other than median household income.

## Non-Functional

- Public data only and US domestic markets only (repo `CLAUDE.md`): the income source must be freely downloadable by anyone reproducing the model.
- Do not hand-edit `uv.lock`; any new dependency goes in `pyproject.toml` and is re-locked.
- The income download is cached or vendored as a small file so tests run offline.
