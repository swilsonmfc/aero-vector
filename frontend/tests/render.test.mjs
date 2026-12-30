// Renders the page from the checked-in sample results file (public/results.json).
// Runs against the compiled output of src/results.ts (see the "test" script).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import {
  gain,
  largestResiduals,
  parseResults,
  renderError,
  renderPage,
} from "../.test-build/results.js";

const raw = JSON.parse(readFileSync(new URL("../public/results.json", import.meta.url), "utf8"));
const results = parseResults(raw);
const html = renderPage(results);
const count = (re) => (html.match(re) ?? []).length;

test("variants table has one row per variant, baseline shows no gain", () => {
  assert.equal(count(/<tr class="variant">/g), 3);
  const base = html.match(/<tr class="variant"><th scope="row">distance_only<\/th>.*?<\/tr>/)[0];
  assert.match(base, /baseline/);
  assert.doesNotMatch(base, /%/);
});

test("gain is the relative error reduction; negative gain is shown, not hidden", () => {
  assert.equal(gain(1000, 700), 0.3);
  assert.equal(gain(1000, 1500), -0.5);
  assert.equal(gain(0, 5), null);
  assert.match(html, /\+30\.0%/);
  assert.match(html, /-50\.0%/);
});

test("scatter has log-log axes, a y = x line and one point per pair", () => {
  assert.equal(count(/<circle class="pt"/g), 12);
  assert.equal(count(/<line class="ref"/g), 1);
  assert.match(html, /Actual passengers \(log scale\)/);
  assert.match(html, /Predicted passengers \(log scale\)/);
});

test("size band chart has one labelled bar per band", () => {
  assert.equal(count(/<rect class="bar"/g), 3);
  for (const band of ["small", "medium", "large"]) {
    assert.match(html, new RegExp(`class="bar-label"[^>]*>${band}<`));
  }
});

test("residuals table lists the top 10 sorted descending", () => {
  assert.equal(count(/<tr class="residual">/g), 10);
  const top = largestResiduals(results);
  assert.equal(top.length, 10);
  assert.deepEqual(
    top.map((p) => Math.abs(p.residual)),
    top.map((p) => Math.abs(p.residual)).sort((a, b) => b - a),
  );
  const first = html.match(/<tr class="residual">.*?<\/tr>/)[0];
  assert.match(first, /31080-35620/);
  assert.match(first, /-5000/);
});

test("a malformed file gives a readable error", () => {
  assert.throws(() => parseResults({}), /Results file is not usable/);
  assert.throws(() => parseResults(null), /Results file is not usable/);
  assert.match(renderError("bad <file>"), /role="alert"/);
  assert.match(renderError("bad <file>"), /&lt;file&gt;/);
});

test("extra fields from later tickets are ignored", () => {
  const extra = { ...raw, future: { a: 1 }, variants: { ...raw.variants } };
  extra.variants.population = { ...raw.variants.population, new_metric: 9 };
  assert.equal(renderPage(parseResults(extra)), html);
});
