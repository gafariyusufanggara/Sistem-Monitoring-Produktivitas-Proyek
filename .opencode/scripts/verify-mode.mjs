import { readFileSync } from "node:fs";
import { join } from "node:path";

export const DEFAULT_VERIFY_MODE = "fast";

export function readVerifyMode(root) {
  try {
    const mode = readFileSync(join(root, ".opencode", "verify-mode"), "utf8").trim().toLowerCase();
    if (["fast", "auto", "ask", "off"].includes(mode)) return mode;
  } catch (error) {
    if (error.code !== "ENOENT") throw error;
  }
  return DEFAULT_VERIFY_MODE;
}
