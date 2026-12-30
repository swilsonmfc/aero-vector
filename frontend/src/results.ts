// The results file the page reads, and the pure functions that turn it into markup.
// The page reads only the fields documented here; any other field is ignored.
//
//   {
//     "variants": { "<name>": { "mse": n, "mae": n, "log_mse"?: n, "log_mae"?: n, "heldout_pairs"?: n } },
//     "baseline"?: "<variant name>",          // default: "distance_only", else the first variant
//     "pairs"?: [ { "pair": "<id>", "actual": n, "predicted": n } ],
//     "size_bands"?: [ { "band": "<label>", "mae": n } ]
//   }

export interface Variant {
  mse: number;
  mae: number;
  log_mse?: number;
  log_mae?: number;
  heldout_pairs?: number;
}

export interface PairResult {
  pair: string;
  actual: number;
  predicted: number;
}

export interface SizeBand {
  band: string;
  mae: number;
}

export interface Results {
  variants: Record<string, Variant>;
  baseline?: string;
  pairs: PairResult[];
  size_bands: SizeBand[];
}

export const TOP_RESIDUALS = 10;

const isObject = (v: unknown): v is Record<string, unknown> =>
  typeof v === "object" && v !== null && !Array.isArray(v);

const isNum = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);

function fail(message: string): never {
  throw new Error(`Results file is not usable: ${message}`);
}

/** Check the parsed file and keep only the documented fields. Throws a readable Error. */
export function parseResults(raw: unknown): Results {
  if (!isObject(raw)) fail("expected a JSON object at the top level.");
  if (!isObject(raw.variants) || Object.keys(raw.variants).length === 0) {
    fail('"variants" must be an object with at least one variant.');
  }
  const variants: Record<string, Variant> = {};
  for (const [name, v] of Object.entries(raw.variants)) {
    if (!isObject(v) || !isNum(v.mse) || !isNum(v.mae)) {
      fail(`variant "${name}" needs numeric "mse" and "mae".`);
    }
    variants[name] = {
      mse: v.mse,
      mae: v.mae,
      log_mse: isNum(v.log_mse) ? v.log_mse : undefined,
      log_mae: isNum(v.log_mae) ? v.log_mae : undefined,
      heldout_pairs: isNum(v.heldout_pairs) ? v.heldout_pairs : undefined,
    };
  }
  const baseline = typeof raw.baseline === "string" ? raw.baseline : undefined;
  if (baseline !== undefined && !(baseline in variants)) {
    fail(`"baseline" names "${baseline}", which is not in "variants".`);
  }

  const pairs: PairResult[] = [];
  if (raw.pairs !== undefined) {
    if (!Array.isArray(raw.pairs)) fail('"pairs" must be a list.');
    raw.pairs.forEach((p: unknown, i: number) => {
      if (!isObject(p) || typeof p.pair !== "string" || !isNum(p.actual) || !isNum(p.predicted)) {
        fail(`pairs[${i}] needs a string "pair" and numeric "actual" and "predicted".`);
      }
      pairs.push({ pair: p.pair, actual: p.actual, predicted: p.predicted });
    });
  }
  const size_bands: SizeBand[] = [];
  if (raw.size_bands !== undefined) {
    if (!Array.isArray(raw.size_bands)) fail('"size_bands" must be a list.');
    raw.size_bands.forEach((b: unknown, i: number) => {
      if (!isObject(b) || typeof b.band !== "string" || !isNum(b.mae)) {
        fail(`size_bands[${i}] needs a string "band" and numeric "mae".`);
      }
      size_bands.push({ band: b.band, mae: b.mae });
    });
  }
  return { variants, baseline, pairs, size_bands };
}

export function escapeHtml(s: string): string {
  return s
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

export function baselineName(r: Results): string {
  if (r.baseline !== undefined) return r.baseline;
  if ("distance_only" in r.variants) return "distance_only";
  return Object.keys(r.variants)[0];
}

/** Relative reduction in error against the baseline: (base - v) / base. Null when undefined. */
export function gain(base: number, value: number): number | null {
  if (!(base > 0)) return null;
  return (base - value) / base;
}

function fmt(n: number | undefined): string {
  if (n === undefined) return "n/a";
  return Math.abs(n) >= 1e6 || (n !== 0 && Math.abs(n) < 1e-3) ? n.toExponential(3) : n.toFixed(3);
}

function fmtGain(g: number | null): string {
  if (g === null) return "n/a";
  const pct = (g * 100).toFixed(1);
  return g > 0 ? `+${pct}%` : `${pct}%`;
}

export function renderVariantsTable(r: Results): string {
  const base = baselineName(r);
  const baseMae = r.variants[base].mae;
  const baseMse = r.variants[base].mse;
  const rows = Object.entries(r.variants).map(([name, v]) => {
    const isBase = name === base;
    const maeGain = isBase ? "baseline" : fmtGain(gain(baseMae, v.mae));
    const mseGain = isBase ? "baseline" : fmtGain(gain(baseMse, v.mse));
    return (
      `<tr class="variant"><th scope="row">${escapeHtml(name)}</th>` +
      `<td>${fmt(v.mae)}</td><td>${fmt(v.mse)}</td><td>${fmt(v.log_mae)}</td>` +
      `<td>${v.heldout_pairs ?? "n/a"}</td>` +
      `<td class="gain">${maeGain}</td><td class="gain">${mseGain}</td></tr>`
    );
  });
  return (
    `<table id="variants"><caption>Variants on held-out pairs (baseline: ${escapeHtml(base)})</caption>` +
    `<thead><tr><th>Variant</th><th>MAE</th><th>MSE</th><th>Log MAE</th><th>Held-out pairs</th>` +
    `<th>MAE gain vs baseline</th><th>MSE gain vs baseline</th></tr></thead>` +
    `<tbody>${rows.join("")}</tbody></table>`
  );
}

const W = 520;
const H = 400;
const M = { l: 70, r: 20, t: 30, b: 55 };

function titleSvg(id: string, label: string): string {
  return `<svg id="${id}" role="img" aria-label="${escapeHtml(label)}" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}">`;
}

export function renderScatter(r: Results): string {
  const usable = r.pairs.filter((p) => p.actual > 0 && p.predicted > 0);
  if (usable.length === 0) return `<p id="scatter-empty">No pairs with positive values to plot.</p>`;
  const vals = usable.flatMap((p) => [Math.log10(p.actual), Math.log10(p.predicted)]);
  const lo = Math.floor(Math.min(...vals));
  const hi = Math.max(Math.ceil(Math.max(...vals)), lo + 1);
  const x = (v: number) => M.l + ((Math.log10(v) - lo) / (hi - lo)) * (W - M.l - M.r);
  const y = (v: number) => H - M.b - ((Math.log10(v) - lo) / (hi - lo)) * (H - M.t - M.b);
  const parts = [titleSvg("scatter", "Predicted versus actual passengers, log-log")];
  for (let d = lo; d <= hi; d++) {
    const v = 10 ** d;
    parts.push(
      `<line class="grid" x1="${x(v)}" y1="${M.t}" x2="${x(v)}" y2="${H - M.b}" stroke="#ddd"/>` +
        `<line class="grid" x1="${M.l}" y1="${y(v)}" x2="${W - M.r}" y2="${y(v)}" stroke="#ddd"/>` +
        `<text x="${x(v)}" y="${H - M.b + 16}" text-anchor="middle" font-size="11">10^${d}</text>` +
        `<text x="${M.l - 8}" y="${y(v) + 4}" text-anchor="end" font-size="11">10^${d}</text>`,
    );
  }
  parts.push(
    `<line class="ref" x1="${x(10 ** lo)}" y1="${y(10 ** lo)}" x2="${x(10 ** hi)}" y2="${y(10 ** hi)}" ` +
      `stroke="#000" stroke-dasharray="6 4"/>` +
      `<text x="${W - M.r - 4}" y="${M.t + 12}" text-anchor="end" font-size="11">- - y = x</text>`,
  );
  for (const p of usable) {
    parts.push(
      `<circle class="pt" cx="${x(p.actual).toFixed(1)}" cy="${y(p.predicted).toFixed(1)}" r="4" ` +
        `fill="none" stroke="#1f4e9c" stroke-width="2"><title>${escapeHtml(p.pair)}: actual ${p.actual}, predicted ${p.predicted}</title></circle>`,
    );
  }
  parts.push(
    `<text x="${(M.l + W - M.r) / 2}" y="${H - 12}" text-anchor="middle" font-size="12">Actual passengers (log scale)</text>` +
      `<text transform="translate(16 ${(M.t + H - M.b) / 2}) rotate(-90)" text-anchor="middle" font-size="12">Predicted passengers (log scale)</text>` +
      `</svg>`,
  );
  const skipped = r.pairs.length - usable.length;
  const note = skipped > 0 ? `<p>${skipped} pair(s) with a zero or negative value are not shown on the log axes.</p>` : "";
  return parts.join("") + note;
}

export function renderBands(r: Results): string {
  if (r.size_bands.length === 0) return `<p id="bands-empty">No size bands in the results file.</p>`;
  const max = Math.max(...r.size_bands.map((b) => b.mae), Number.MIN_VALUE);
  const slot = (W - M.l - M.r) / r.size_bands.length;
  const ph = H - M.t - M.b;
  const parts = [titleSvg("bands", "Mean absolute error by market size band")];
  parts.push(
    `<line x1="${M.l}" y1="${H - M.b}" x2="${W - M.r}" y2="${H - M.b}" stroke="#000"/>` +
      `<line x1="${M.l}" y1="${M.t}" x2="${M.l}" y2="${H - M.b}" stroke="#000"/>` +
      `<text x="${M.l - 8}" y="${H - M.b + 4}" text-anchor="end" font-size="11">0</text>` +
      `<text x="${M.l - 8}" y="${M.t + 4}" text-anchor="end" font-size="11">${fmt(max)}</text>`,
  );
  r.size_bands.forEach((b, i) => {
    const h = Math.max(0, (b.mae / max) * ph);
    const bx = M.l + i * slot + slot * 0.15;
    parts.push(
      `<rect class="bar" x="${bx.toFixed(1)}" y="${(H - M.b - h).toFixed(1)}" width="${(slot * 0.7).toFixed(1)}" ` +
        `height="${h.toFixed(1)}" fill="#1f4e9c"><title>${escapeHtml(b.band)}: MAE ${b.mae}</title></rect>` +
        `<text class="bar-label" x="${(bx + slot * 0.35).toFixed(1)}" y="${H - M.b + 16}" text-anchor="middle" font-size="11">${escapeHtml(b.band)}</text>` +
        `<text x="${(bx + slot * 0.35).toFixed(1)}" y="${(H - M.b - h - 4).toFixed(1)}" text-anchor="middle" font-size="11">${fmt(b.mae)}</text>`,
    );
  });
  parts.push(
    `<text x="${(M.l + W - M.r) / 2}" y="${H - 12}" text-anchor="middle" font-size="12">Market size band</text>` +
      `<text transform="translate(16 ${(M.t + H - M.b) / 2}) rotate(-90)" text-anchor="middle" font-size="12">Mean absolute error (passengers)</text>` +
      `</svg>`,
  );
  return parts.join("");
}

export function largestResiduals(r: Results, n: number = TOP_RESIDUALS): (PairResult & { residual: number })[] {
  return r.pairs
    .map((p) => ({ ...p, residual: p.predicted - p.actual }))
    .sort((a, b) => Math.abs(b.residual) - Math.abs(a.residual))
    .slice(0, n);
}

export function renderResiduals(r: Results): string {
  const rows = largestResiduals(r).map(
    (p) =>
      `<tr class="residual"><th scope="row">${escapeHtml(p.pair)}</th><td>${p.actual}</td><td>${p.predicted}</td>` +
      `<td>${p.residual > 0 ? "+" : ""}${p.residual}</td></tr>`,
  );
  return (
    `<table id="residuals"><caption>Largest residuals (top ${TOP_RESIDUALS} by absolute value)</caption>` +
    `<thead><tr><th>Pair</th><th>Actual</th><th>Predicted</th><th>Residual (predicted - actual)</th></tr></thead>` +
    `<tbody>${rows.join("")}</tbody></table>`
  );
}

export function renderPage(r: Results): string {
  return (
    `<h2>Variants</h2>${renderVariantsTable(r)}` +
    `<h2>Predicted vs actual</h2>${renderScatter(r)}` +
    `<h2>Error by size band</h2>${renderBands(r)}` +
    `<h2>Largest residuals</h2>${renderResiduals(r)}`
  );
}

export function renderError(message: string): string {
  return `<p id="error" role="alert">${escapeHtml(message)}</p>`;
}
