// Verifies the production bundle: dist/index.html exists, carries the results page
// shell, ships the sample results.json, and is served with HTTP 200 at / by `vite preview`.
import { existsSync, readFileSync } from "node:fs";
import { preview } from "vite";

const MARKER = "aero-vector results";

const html = readFileSync(new URL("../dist/index.html", import.meta.url), "utf8");
if (!html.includes(MARKER) || !html.includes('id="results"')) {
  throw new Error("dist/index.html is missing the results page shell");
}
if (!existsSync(new URL("../dist/results.json", import.meta.url))) {
  throw new Error("dist/results.json is missing");
}

const server = await preview({
  preview: { host: "127.0.0.1", port: 4399, strictPort: true },
});
try {
  const base = server.resolvedUrls.local[0];
  const res = await fetch(base);
  const body = await res.text();
  if (res.status !== 200 || !body.includes(MARKER)) {
    throw new Error(`preview / returned ${res.status} without the results page shell`);
  }
  const data = await fetch(new URL("results.json", base));
  if (data.status !== 200) {
    throw new Error(`preview results.json returned ${data.status}`);
  }
} finally {
  await server.close();
}
console.log("dist check ok");
