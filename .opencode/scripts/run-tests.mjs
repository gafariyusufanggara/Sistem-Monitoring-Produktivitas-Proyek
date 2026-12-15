import { spawnSync } from "node:child_process";
import { readdirSync } from "node:fs";
import { fileURLToPath } from "node:url";

// Expand explicitly so test discovery is the same on Windows and Node 20 CI.
const names = readdirSync(new URL(".", import.meta.url)).filter((name) => name.endsWith(".test.mjs")).sort();
if (!names.length) {
  console.error("No SOP tooling tests found");
  process.exit(1);
}
const files = names.map((name) => fileURLToPath(new URL(name, import.meta.url)));
const result = spawnSync(process.execPath, ["--test", ...files], { stdio: "inherit" });
if (result.error) console.error(result.error.message);
process.exitCode = result.status ?? 1;
