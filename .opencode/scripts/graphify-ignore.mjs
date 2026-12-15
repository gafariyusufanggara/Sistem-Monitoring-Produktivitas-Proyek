import { readFileSync, statSync } from "node:fs";
import { join } from "node:path";

export function graphifyIgnoreIssue(root) {
  const file = join(root, ".graphifyignore");
  let contents;
  try {
    if (!statSync(file).isFile()) return ".graphifyignore is not a file";
    const bytes = readFileSync(file);
    const utf16Bom = (bytes[0] === 0xff && bytes[1] === 0xfe) || (bytes[0] === 0xfe && bytes[1] === 0xff);
    if (utf16Bom || bytes.includes(0)) return ".graphifyignore must be saved as UTF-8";
    contents = bytes.toString("utf8");
  } catch (error) {
    return error.code === "ENOENT" ? ".graphifyignore is missing" : ".graphifyignore is unreadable";
  }

  const lines = contents.split(/\r?\n/).map((line) => line.trim());
  if (lines.some((line) => /^#.*\bTEMPLATE STARTER\b/i.test(line))) {
    return ".graphifyignore still contains the TEMPLATE STARTER marker";
  }
  if (!lines.some((line) => line && !/^[#!]/.test(line))) {
    return ".graphifyignore has no exclusion patterns";
  }
  return null;
}
