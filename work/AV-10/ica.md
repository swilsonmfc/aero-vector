# AV-10 — ICA (pulled 2026-12-30T18:30:44Z)

## Intent

Public CBSA-level population loaded and joined; error re-measured against the distance-only baseline.

## Context

Part of the epic **Demand model inputs** (`demand-model-inputs`), stage 3, Inputs and results view, item 3.1.

Stage goal: Each input has a measured effect on error, and the results are readable as a table and graphs. Population and income change the same model code, so they are sequenced rather than run in parallel; the results view touches only the frontend.

The stage is done when population and income each beat the distance-only baseline on held-out pairs (a null gain of income over population is reported, not failed), and the results page renders the table and graphs from a results file.

Repo: aero-vector

## Non-Goals

- No income input; that is AV-11, which comes after this ticket.
- No results page or graphs; that is AV-12 and touches only `frontend/`.
- No change to the market-size target, the pair universe, the splits or the error metrics (AV-8), and no change to the distance-only baseline fit (AV-9) beyond adding population as a variant.
- No QSI, calibration or schedule-search work.
- No non-US places and no licensed population source.

## Non-Functional

- Public data only and US domestic only (repo `CLAUDE.md`): the population source must be freely obtainable so anyone can reproduce the numbers.
- The CBSA delineation vintage used for population matches the one recorded by AV-7; a mismatch is reported, not patched over.
- The population loader must not require network access in tests; tests use a checked-in fixture or a stubbed response.
