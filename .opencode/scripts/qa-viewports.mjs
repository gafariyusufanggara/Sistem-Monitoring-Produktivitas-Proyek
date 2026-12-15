import { readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

export const viewportPolicyPath = "docs/qa-viewports.json";

export function loadViewportPolicy(root) {
  const file = join(root, viewportPolicyPath);
  let raw;
  try {
    raw = readFileSync(file, "utf8");
  } catch (error) {
    if (error.code !== "ENOENT") throw error;
  }

  let config = { mode: "responsive" };
  if (raw !== undefined) {
    try {
      config = JSON.parse(raw.replace(/^\uFEFF/, ""));
    } catch {
      throw new Error(`${viewportPolicyPath}: invalid JSON`);
    }
  }

  const desktopOnly = config?.mode === "desktop-only";
  const keys = desktopOnly ? ["mode", "minWidth"] : ["mode"];
  if (!config || typeof config !== "object" || Array.isArray(config) ||
    !["responsive", "desktop-only"].includes(config.mode) || Object.keys(config).some((key) => !keys.includes(key)) ||
    (desktopOnly && (!Number.isInteger(config.minWidth) || config.minWidth < 1024 || config.minWidth > 1440))) {
    throw new Error(`${viewportPolicyPath}: use {"mode":"responsive"} or {"mode":"desktop-only","minWidth":1024–1440}`);
  }

  const minWidth = desktopOnly ? config.minWidth : 320;
  const fold = { width: Math.max(1280, minWidth), height: 800 };
  const desktopWidths = [...new Set([minWidth, fold.width])];
  const desktopFull = desktopWidths.map((width) => ({ width, height: 800 }));
  desktopFull.push(minWidth === 1440 ? { width: 1920, height: 1080 } : { width: 1440, height: 900 });
  return {
    mode: config.mode,
    source: raw === undefined ? "default" : viewportPolicyPath,
    minWidth,
    fast: [fold],
    full: desktopOnly ? desktopFull : [{ width: 320, height: 800 }, { width: 768, height: 1024 }, fold, { width: 1440, height: 900 }],
  };
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
  try {
    console.log(JSON.stringify(loadViewportPolicy(fileURLToPath(new URL("../../", import.meta.url))), null, 2));
  } catch (error) {
    console.error(`qa-viewports: ${error.message}`);
    process.exitCode = 2;
  }
}
