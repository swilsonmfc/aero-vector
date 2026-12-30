# AV-12 — ICA (pulled 2026-12-30T18:30:40Z)

## Intent

Static page in frontend/ (Vite, vanilla TypeScript, plain SVG) reading the results file: variants table with gain over baseline, predicted vs actual log-log, error by size band, largest residuals; frontend test renders a small checked-in sample file.

## Context

Part of the epic **Demand model inputs** (`demand-model-inputs`), stage 3, Inputs and results view, item 3.3.

Stage goal: Each input has a measured effect on error, and the results are readable as a table and graphs. Population and income change the same model code, so they are sequenced rather than run in parallel; the results view touches only the frontend.

The stage is done when population and income each beat the distance-only baseline on held-out pairs (a null gain of income over population is reported, not failed), and the results page renders the table and graphs from a results file.

Repo: aero-vector

## Non-Goals

- No computing of results: the page only reads and displays the results file; metrics, regressions and the file's writer belong to the baseline ticket (AV-9) and the input tickets.
- No charting library, UI framework or runtime dependency; plain SVG and vanilla TypeScript only.
- No server, upload or file picker beyond loading the one results file; no editing, filtering or live updates.

## Non-Functional

- Static output: `vite build` yields files servable by any static host, with no backend.
- Charts have text labels and axis titles, and do not rely on color alone to tell series apart.
- Only the frontend changes; the Python package and its tests are untouched.
- The page reads only the documented fields of the results file, so extra fields written by later tickets do not break it.
