# AV-3 — spec

Draft checked against live code: the repo holds only the Python package, so `frontend/` is new.
No drift. `node` was missing from `mise.toml`, so it is added (22.12.0, satisfies Vite 7).

## Changes

- `frontend/package.json`: private, ESM, devDependencies only `vite` and `typescript`; scripts
  `build` (`tsc && vite build`), `preview`, `dev`, `test`.
- `frontend/package-lock.json`: generated with `prod-code-test --lock` (npm only).
- `frontend/tsconfig.json`: strict, `noEmit`, includes `src`.
- `frontend/index.html`, `frontend/src/main.ts`: placeholder page with visible text.
- `frontend/scripts/check-dist.mjs`: asserts `dist/index.html` and a 200 from `vite preview`.
- `mise.toml`: adds node. `.gitignore`: adds `node_modules/`. `CLAUDE.md`: layout and commands.

## Acceptance → verification

1. Vite + vanilla TS, no framework: `package.json` deps are vite and typescript only (reading).
2. Lockfile committed, `npm ci` exits 0: `prod-code-test` runs `npm ci` before `npm test`.
3. Build writes `dist/index.html`: `npm test` builds, `check-dist.mjs` reads it.
4. Preview returns 200 with placeholder text: `check-dist.mjs` starts `vite preview` and fetches `/`.
5. `tsc` passes in the build: `build` script runs `tsc` first; a failure fails `npm test`.

## Non-Goals / Non-Functional

No features, CI or UI framework. npm only (one `package-lock.json`); only two dev dependencies.
