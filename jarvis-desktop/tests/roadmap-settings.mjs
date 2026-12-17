// Settings -> Roadmap: the grouping, the link filter and the picture filter.
import assert from "node:assert/strict";
import { groups, pictureSrc, webLink } from "../src/roadmap-settings.js";

const view = {
  statuses: [{ id: "in-progress", label: "In progress" }, { id: "idea", label: "Ideas" }],
  ideas: [{ slug: "a", status: "idea" }, { slug: "b", status: "in-progress" }],
};
assert.deepEqual(groups(view).map((g) => [g.label, g.ideas.map((i) => i.slug)]),
  [["In progress", ["b"]], ["Ideas", ["a"]]]);
assert.deepEqual(groups({}), []);
assert.equal(webLink("https://example.com/x"), "https://example.com/x");
assert.equal(webLink("javascript:alert(1)"), "");
assert.equal(webLink("file:///c:/x"), "");
assert.equal(pictureSrc({ mime: "image/png", data: "aGk=" }), "data:image/png;base64,aGk=");
assert.equal(pictureSrc({ mime: "image/svg+xml", data: "aGk=" }), "");
assert.equal(pictureSrc({ mime: "image/png", data: '"><script>' }), "");
console.log("roadmap-settings: ok");
