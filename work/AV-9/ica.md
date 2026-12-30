# AV-9 — ICA (pulled 2026-12-30T14:22:52Z)

## Intent

Assemble the gravity inputs and computations and regress distance-only and constant-mass variants against the target; first MSE and MAE; writes the versioned results file the results view reads.

## Context

Part of the epic **Demand model inputs** (`demand-model-inputs`), stage 2, Target, metrics and baseline, item 2.2.

Stage goal: The numbers every later story moves: a market-size target from DB1C, MSE and MAE on held-out pairs, and the gravity baseline regressed against it. Cut here because the baseline is useful alone (the figure the QSI stage later tries to beat).

The stage is done when the control market size per CBSA pair and the MSE and MAE report exist, and the distance-only and constant-mass gravity fits have a first reproducible error, written to a versioned results file.

Comes after: 2.1 (AV-8)

Repo: aero-vector

## Non-Goals

- No QSI or itinerary-share modelling; that is the later stage this baseline is the figure to beat.
- No gravity variants beyond distance-only and constant-mass (no fitted per-CBSA masses).
- No building or changing the results view itself; this ticket only writes the file it reads.
- No building the target or the MSE/MAE functions; those come from AV-8.

## Non-Functional

- US domestic markets and public data only (repo constraints); no licensed inputs.
- Deterministic and reproducible from the same inputs.
- Any new dependency (e.g. numpy) is added in `pyproject.toml` and re-locked, never by hand-editing `uv.lock`.
