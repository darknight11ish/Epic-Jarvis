/**
 * The words beside the moving dots: every tool has some, and the phone says
 * the same ones.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { HEADLINES, headline } from "../src/step-words.js";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const read = (p) => readFileSync(join(ROOT, p), "utf8").replace(/\r\n/g, "\n");

const agent = read("backend/jarvis_agent.py");
const table = agent.slice(agent.indexOf("\nTOOLS"));
const tools = [...table.slice(0, table.indexOf("\n}\n")).matchAll(/^ {4}"([a-z_]+)": /gm)].map((m) => m[1]);
assert.ok(tools.length > 50, `only ${tools.length} tools were read`);
assert.deepEqual(tools.filter((t) => !HEADLINES[t]), [], "a tool has no words for the status line");

const phone = read("jarvis-client/app/src/main/java/com/jarvis/client/net/Steps.kt");
const block = phone.slice(phone.indexOf("val HEADLINES"), phone.indexOf("const val HEADLINE_THINKING"));
const theirs = Object.fromEntries([...block.matchAll(/"([a-z_]+)" to "([^"]*)",/g)].map((m) => [m[1], m[2]]));
assert.deepEqual(theirs, { ...HEADLINES }, "the phone and the PC say different words");

assert.equal(headline({ phase: "tool_started", tool: "web_search" }), "Searching the web");
assert.equal(headline({ phase: "tool_started", tool: "mcp_files__read" }), "Using a tool");
assert.equal(headline({ phase: "tool_started", tool: "constructor" }), "Using a tool");
assert.equal(headline({ phase: "tool_finished", tool: "web_search" }), "Thinking");
assert.equal(headline({ phase: "answer" }), "Writing the answer");
console.log("ok   headline-words");
