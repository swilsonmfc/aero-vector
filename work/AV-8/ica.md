# AV-8 — ICA (pulled 2026-12-30T13:37:45Z)

## Intent

Control market size per CBSA pair from DB1C (scaled up if a sample), the pair universe and zero rule, the year, and MSE and MAE in passengers and on log scale over repeated splits plus a split holding out whole CBSAs.

## Context

Part of the epic **Demand model inputs** (`demand-model-inputs`), stage 2, Target, metrics and baseline, item 2.1.

Stage goal: The numbers every later story moves: a market-size target from DB1C, MSE and MAE on held-out pairs, and the gravity baseline regressed against it. Cut here because the baseline is useful alone (the figure the QSI stage later tries to beat).

The stage is done when the control market size per CBSA pair and the MSE and MAE report exist, and the distance-only and constant-mass gravity fits have a first reproducible error, written to a versioned results file.

Repo: aero-vector

## Non-Goals

- No gravity fit or baseline regression (a later story in the same stage).
- No QSI or itinerary-share work, and no fares or revenue.
- No international markets and no non-public data.

## Non-Functional

- Public data only (DOT DB1B); the target must be reproducible from freely obtainable files.
- Deterministic given a seed.
