import { copyFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const here = new URL("./", import.meta.url);
const compiler = new URL("../desktop/node_modules/typescript/bin/tsc", here);
execFileSync(process.execPath, [fileURLToPath(compiler), "-p", fileURLToPath(here)], { stdio: "inherit" });
for (const file of ["manifest.json", "popup.html", "popup.css"]) {
  copyFileSync(new URL(file, here), new URL(`dist/${file}`, here));
}
