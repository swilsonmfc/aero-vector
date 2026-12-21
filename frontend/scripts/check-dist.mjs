// Verifies the production bundle: dist/index.html exists, carries the placeholder
// text, and is served with HTTP 200 at / by `vite preview`.
import { readFileSync } from "node:fs";
import { preview } from "vite";

const html = readFileSync(new URL("../dist/index.html", import.meta.url), "utf8");
if (!html.includes("Placeholder page")) {
  throw new Error("dist/index.html is missing the placeholder text");
}

const server = await preview({
  preview: { host: "127.0.0.1", port: 4399, strictPort: true },
});
try {
  const res = await fetch(server.resolvedUrls.local[0]);
  const body = await res.text();
  if (res.status !== 200 || !body.includes("Placeholder page")) {
    throw new Error(`preview / returned ${res.status} without placeholder text`);
  }
} finally {
  await server.close();
}
console.log("dist check ok");
