# AV-12 — Spec

Draft check against live code: AV-8 and AV-9 are on main. AV-9's `gravity_baseline.py` writes
`variants` (a name-keyed object with `mse`, `mae`, `log_mse`, `log_mae`, `heldout_pairs`) but no
per-pair predictions, no size bands and no baseline marker. The page therefore documents the fields
it reads (header comment of `frontend/src/results.ts`): the AV-9 `variants` object, plus optional
`baseline` (default `distance_only`, else the first variant), `pairs` (`pair`, `actual`, `predicted`)
and `size_bands` (`band`, `mae`). Fields the writer does not yet emit render as empty sections, not
errors; extra fields are ignored. Writing them is the writer's job (Non-Goal).

The frontend is a Vite + vanilla TS placeholder; Node is pinned to 22.12 (no native TS stripping), so
the test compiles `src/results.ts` with `tsc -p tsconfig.test.json` and runs `node --test` on a plain
`.mjs` test. No new dependency.

## Approach (all under `frontend/`)

- `src/results.ts`: types, `parseResults` (validates, keeps documented fields, readable errors), `gain`
  (`(base - v) / base`, null when base is not positive), pure renderers: variants table, log-log SVG
  scatter with y = x line and axis titles, size-band SVG bars, top-10 residuals table.
- `src/main.ts`: fetch `results.json` (from `public/`), mount `renderPage`, or `renderError` on a
  network, HTTP, JSON or shape failure.
- `index.html`: results page shell. `public/results.json`: the checked-in sample.
- `tests/render.test.mjs`, `tsconfig.test.json`, `package.json` `test` script, `scripts/check-dist.mjs`
  checks the new page shell and `dist/results.json`. `.gitignore` gains `.test-build/`.

## Acceptance → verification

1. Table, one row per variant, baseline row no gain: `render.test.mjs` "variants table...".
2. Gain formula, negative shown: "gain is the relative error reduction...".
3. Log-log scatter, one point per pair, y = x: "scatter has log-log axes...".
4. One labelled bar per band: "size band chart...".
5. Top 10 residuals descending: "residuals table...".
6. Sample file + render test with counts and first residual row: `public/results.json`, the same tests.
7. `npm test` exits 0 and includes the render test; `check-dist.mjs` updated: run in the build.
8. `npm run build` exits 0, no runtime dependency added: run in the build.
9. Missing or malformed file shows a readable message: judgment, no test (dec-069). Built as
   `renderError` in `main.ts`; `parseResults` failures are also unit-tested as support.

Non-Goals held: no computing, no charting library or dependency, no upload or filtering.
Non-Functional: static `vite build`; axis titles and text labels, the reference line is dashed, bars
carry value labels (no color-only encoding); Python untouched; unknown fields ignored (tested).
