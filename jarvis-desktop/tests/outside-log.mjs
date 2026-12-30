/** "What left this PC" (2026-12-21): src/outside-log.js draws the PC's list in words. */
import assert from "node:assert/strict";
import { bytesWords, rowsOf, sendRowsOf, paintOutsideLog, OUTSIDE_LOG } from "../src/outside-log.js";

class El {
  constructor(t) { this.tagName = t.toUpperCase(); this.children = []; this.textContent = ""; this.className = ""; }
  appendChild(c) { this.children.push(c); return c; }
  append(...cs) { cs.forEach((c) => this.appendChild(c)); }
  replaceChildren(...cs) { this.children = []; this.append(...cs); }
  all() { return this.children.flatMap((c) => [c, ...c.all()]); }
}
const doc = { createElement: (t) => new El(t) };
const text = (e) => [e.textContent, ...e.children.map(text)].join(" ");

assert.equal(bytesWords(12), "12 B");
assert.equal(bytesWords(2048), "2.0 KB");
assert.equal(bytesWords(5 * 1048576), "5.0 MB");
assert.deepEqual(rowsOf(null), []);
const view = { days: 7, bytes_out: 150, bytes_in: 1000, items: [
  { at: 1800000000, feature: "News", service: "Open-Meteo", host: "api.open-meteo.com", where: "internet", connections: 2, bytes_out: 150, bytes_in: 1000 },
], cannot_see: ["Other programs open their own connections."] };
assert.equal(rowsOf(view)[0].where, "Internet");
const host = new El("div");
assert.equal(paintOutsideLog(host, view, doc, 1800000000000), 1);
const t = text(host);
assert.match(t, /News/);
assert.match(t, /Open-Meteo \(Internet\)/);
assert.match(t, /2 connections/);
assert.match(t, /What this list cannot see/);
assert.match(t, /Other programs open their own connections/);
const empty = new El("div");
assert.equal(paintOutsideLog(empty, { days: 7, items: [], cannot_see: [] }, doc), 0);
assert.match(text(empty), new RegExp(OUTSIDE_LOG.none));
const old = new El("div");
paintOutsideLog(old, { available: false, why: "Your PC does not keep this list yet." }, doc);
assert.match(text(old), /does not keep this list/);
const withSends = { ...view, sends: { title: "Sent to AI services and web search", note: "n", none: "", limits: "Not checked yet.", items: [
  { at: 1800000000, feature: "Web search", host: "api.tavily.com", kind: "search words", bytes: 40, allowed: "the web search rules", status: "Sent" },
] } };
assert.equal(sendRowsOf(withSends)[0].detail, "Sent · 40 B · Allowed by the web search rules");
const h2 = new El("div");
paintOutsideLog(h2, withSends, doc, 1800000000000);
assert.match(text(h2), /Web search: search words/);
assert.match(text(h2), /api\.tavily\.com/);
assert.match(text(h2), /Not checked yet\./);
assert.deepEqual(sendRowsOf(view), []);
console.log("ok    the list is drawn in words, with what it cannot see");
