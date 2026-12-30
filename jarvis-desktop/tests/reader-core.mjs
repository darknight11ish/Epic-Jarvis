// The Reader's plain logic (src/reader-core.js). Node only, no browser.
import assert from "node:assert/strict";
import {
  PLACES_KEPT, TEXT_MAX, noteText, passageAround, placeFor, placeKey, rememberPlace,
  sentences, tooLong,
} from "../src/reader-core.js";

const said = (t) => sentences(t).map((p) => p.text);
for (const one of [
  "It cost 3.50 dollars.", "We moved to the U.S. in June.", "She paid $1.25 at 6 a.m. on Mondays.",
  "Capt. Lee and Prof. Ito met Mt. Fuji.", "Bring one, e.g. the red one.",
]) assert.deepEqual(said(one), [one]);
assert.deepEqual(said("I left. She stayed! Did he?"), ["I left.", "She stayed!", "Did he?"]);
assert.deepEqual(said("one\n\n  two  \n---\n"), ["one", "two"]);

const text = "First. Second one.\nThird. " + "word ".repeat(200);
const pieces = sentences(text);
for (const p of pieces) {
  assert.equal(text.slice(p.from, p.to), p.text);
  assert.ok(p.text.length <= 280);
}
assert.equal(pieces.map((p) => p.text).join("").replace(/\s/g, ""), text.replace(/\s/g, ""));

assert.equal(tooLong("a".repeat(TEXT_MAX)), "");
assert.match(tooLong("a".repeat(TEXT_MAX + 1)), /nothing was loaded/);

assert.notEqual(placeKey("abc"), placeKey("abd"));
let places = [];
for (let i = 0; i < 30; i += 1) places = rememberPlace(places, "k" + i, i + 1);
assert.equal(places.length, PLACES_KEPT);
assert.equal(placeFor(places, "k29", 100), 30);
assert.equal(placeFor(places, "k29", 10), 0, "a place past the end starts over");
assert.equal(placeFor(places, "k0", 100), 0, "old places fall off");
assert.equal(rememberPlace(places, "k29", 0).length, PLACES_KEPT - 1, "the start is not kept");

const five = sentences("A. B. C. D. E.".replaceAll(".", "x. ").trim());
assert.match(passageAround(five, 2, 1), /^Bx\.\n>> Cx\. <<\nDx\.$/);
assert.equal(noteText("Hi.", "  "), "“Hi.”");
assert.equal(noteText("Hi.", "mine"), "“Hi.”\n\nmine");
console.log("ok: reader-core");
