import { parseResults, renderError, renderPage } from "./results.ts";

const app = document.querySelector<HTMLDivElement>("#app");
const mount = document.querySelector<HTMLElement>("#results");

async function load(): Promise<string> {
  let res: Response;
  try {
    res = await fetch(`${import.meta.env.BASE_URL}results.json`);
  } catch {
    return renderError("Could not load results.json: the request failed.");
  }
  if (!res.ok) {
    return renderError(`Could not load results.json: the server answered ${res.status}.`);
  }
  let raw: unknown;
  try {
    raw = await res.json();
  } catch {
    return renderError("results.json is not valid JSON.");
  }
  try {
    return renderPage(parseResults(raw));
  } catch (e) {
    return renderError(e instanceof Error ? e.message : String(e));
  }
}

if (app && mount) {
  void load().then((html) => {
    mount.innerHTML = html;
    app.dataset.ready = "true";
  });
}
