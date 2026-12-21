# AV-3 — ICA (pulled 2026-12-21T23:36:53Z)

## Intent

frontend/ with Vite and vanilla TypeScript, npm and a committed package-lock.json; npm run build succeeds and serves a placeholder page.

## Context

Part of the epic **Setup Repo** (`setup-repo`), its build list, item 3.

Repo: aero-vector

## Non-Goals

- No application features, charts or API calls: the page is a placeholder only.
- No CI wiring, deployment or hosting config.
- No UI framework (React, Vue, etc.); vanilla TypeScript only.

## Non-Functional

- Package manager is npm only; no yarn or pnpm lockfiles.
- Dependencies are limited to Vite and TypeScript (dev dependencies) so the scaffold stays minimal.
