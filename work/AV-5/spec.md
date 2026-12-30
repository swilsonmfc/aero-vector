# AV-5 — spec

Docs-only. Two Constraints lists get one added bullet each, with the same wording; the
existing US-domestic bullet is left as written.

## Changes

- `CLAUDE.md` Constraints: keep "US domestic markets only. International markets are out of
  scope." Add a bullet: the schema allows non-US place ids; they are empty (no data, nothing
  scored) in the shipped target.
- `docs/index.md` Constraints: keep "US domestic only." Add the same bullet, same wording.

DB1C is not mentioned (Non-Goal).

## Verification per acceptance item

1. CLAUDE.md US-domestic bullet unchanged: read the diff (no test).
2. CLAUDE.md new bullet: read the diff (no test).
3. docs/index.md new bullet: read the diff (no test).
4. judgment, no test (dec-069)
5. judgment, no test (dec-069)
6. `git diff --stat` shows two files; `uv run ruff check .` and `uv run pytest` pass.

No Non-Functional constraints.
