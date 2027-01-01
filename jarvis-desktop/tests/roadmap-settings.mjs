// Settings -> Roadmap: the grouping, the link filter and the picture filter.
import assert from "node:assert/strict";
import { groups, pictureSrc, topicChoices, webLink } from "../src/roadmap-settings.js";

const view = {
  statuses: [{ id: "in-progress", label: "In progress" }, { id: "idea", label: "Ideas" }],
  ideas: [{ slug: "a", status: "idea" }, { slug: "b", status: "in-progress" }],
};
assert.deepEqual(groups(view).map((g) => [g.label, g.ideas.map((i) => i.slug)]),
  [["In progress", ["b"]], ["Ideas", ["a"]]]);
assert.deepEqual(groups({}), []);
const topics = { ...view, topics: [{ id: "chat", label: "Chat and voice" }],
  ideas: [{ slug: "a", status: "idea", topic: "chat" }, { slug: "b", status: "idea", topic: "phone" }] };
assert.deepEqual(groups(topics, "chat").map((g) => g.ideas.map((i) => i.slug)), [["a"]]);
assert.deepEqual(topicChoices(topics).map((c) => c.label), ["All (2)", "Chat and voice (1)"]);
assert.deepEqual(topicChoices(view), []);
assert.equal(webLink("https://example.com/x"), "https://example.com/x");
assert.equal(webLink("javascript:alert(1)"), "");
assert.equal(webLink("file:///c:/x"), "");
assert.equal(pictureSrc({ mime: "image/png", data: "aGk=" }), "data:image/png;base64,aGk=");
assert.equal(pictureSrc({ mime: "image/svg+xml", data: "aGk=" }), "");
assert.equal(pictureSrc({ mime: "image/png", data: '"><script>' }), "");
console.log("roadmap-settings: ok");

import { dayWords, deviceMark, liveMark, shows, summaryWords } from "../src/roadmap-settings.js";

const row = { title: "Web search", group: "Notes and files", surface: "both", live: "same",
  pc: { result: "failed", date: "2026-11-14" }, phone: null };
assert.equal(dayWords("2026-12-21"), "21 Dec 2026");
assert.deepEqual(deviceMark(row, "pc"), { text: "PC: failed 14 Nov 2026", tone: "bad" });
assert.deepEqual(deviceMark(row, "phone"), { text: "Phone: not tried", tone: "" });
assert.equal(deviceMark({ surface: "desktop" }, "phone"), null);
assert.equal(deviceMark({ surface: "phone" }, "pc"), null);
assert.equal(liveMark({ live: "???" }).text, "Live: not checked");
assert.equal(shows(row, "trouble", ""), true);
assert.equal(shows(row, "untested", ""), false);
assert.equal(shows(row, "live", ""), false);
assert.equal(shows(row, "all", "web"), true);
assert.equal(shows(row, "all", "calendar"), false);
assert.match(summaryWords({ ok: true, checked: "2026-12-30",
  totals: { tried: 1, all: 2, passed: 0, trouble: 1 } }), /^1 of 2 /);
assert.equal(summaryWords({ ok: false, error: "no" }), "no");
console.log("testing status: ok");
