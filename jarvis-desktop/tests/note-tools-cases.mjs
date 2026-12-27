/**
 * The phone's note buttons and templates are checked against this file's
 * answers, made from src/notes.js. Change notes.js and the cases must be made
 * again: node tools/gen_note_tools_cases.mjs
 */
import { execFileSync } from "node:child_process";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
execFileSync(process.execPath, [join(root, "tools", "gen_note_tools_cases.mjs"), "--check"],
  { stdio: "inherit" });
