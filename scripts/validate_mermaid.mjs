// Syntax validation only; no rendered/visual review or application behavior.
// Argument: external node_modules containing mermaid@11 and jsdom@26.
import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

if (!process.argv[2]) {
  throw new Error("Usage: node scripts/validate_mermaid.mjs <external-node_modules>");
}
const modules = path.resolve(process.argv[2]);
const { JSDOM } = await import(pathToFileURL(path.join(modules, "jsdom/lib/api.js")));
const dom = new JSDOM("<!doctype html><html><body></body></html>");
globalThis.window = dom.window;
globalThis.document = dom.window.document;
const { default: mermaid } = await import(
  pathToFileURL(path.join(modules, "mermaid/dist/mermaid.esm.mjs"))
);
mermaid.initialize({ startOnLoad: false });
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const directory = path.join(root, "docs/architecture/diagrams");
for (const name of (await fs.readdir(directory)).filter((item) => item.endsWith(".mmd"))) {
  await mermaid.parse(await fs.readFile(path.join(directory, name), "utf8"));
  console.log(`PASS ${name}`);
}
const manifest = JSON.parse(await fs.readFile(path.join(modules, "mermaid/package.json"), "utf8"));
console.log(`Mermaid ${manifest.version}: syntax checks passed; diagrams not rendered`);
