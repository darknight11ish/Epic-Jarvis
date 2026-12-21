/**
 * "Read aloud" on the owner's own messages (src/read-mine.js): the words are
 * masked by the PC before they are cut up, and a second press stops.
 */
import assert from "node:assert/strict";
import { createMineReader, minePieces, READ_MINE, STOP_MINE } from "../src/read-mine.js";

const button = () => ({ textContent: READ_MINE, setAttribute() {} });

// Long messages are cut at sentence ends and nothing is lost.
const long = "One sentence here. ".repeat(60).trim();
const pieces = minePieces(long);
assert.ok(pieces.length > 1 && pieces.every((p) => p.length <= 500));
assert.equal(pieces.join(" "), long);

// The first ask is the mask; only the PC's masked words are ever spoken.
{
  const asked = [];
  const reader = createMineReader({
    invoke: async (cmd, args) => {
      asked.push([cmd, args.mine, args.text]);
      return args.mine === "words" ? "my password is [hidden]" : "data:audio/wav;base64,x";
    },
    play: () => ({ done: Promise.resolve(), stop() {} }),
  });
  const b = button();
  await reader.press("my password is hunter2", b);
  assert.deepEqual(asked.map((a) => a[1]), ["words", "say"]);
  assert.equal(asked[1][2], "my password is [hidden]");
  assert.equal(b.textContent, READ_MINE);
}

// A second press stops, and nothing more is asked for.
{
  let stopped = 0;
  let calls = 0;
  const reader = createMineReader({
    invoke: async (cmd, args) => { calls += 1; return args.mine === "words" ? args.text : "uri"; },
    play: () => {
      let end;
      const done = new Promise((r) => { end = r; });
      return { done, stop() { stopped += 1; end(); } };
    },
  });
  const b = button();
  const first = reader.press("hello", b);
  await new Promise((r) => setTimeout(r, 5));
  assert.equal(b.textContent, STOP_MINE);
  await reader.press("hello", b);
  await first;
  assert.equal(stopped, 1);
  assert.equal(calls, 2);
  assert.equal(b.textContent, READ_MINE);
}

// A voice that fails says so on the button.
{
  const reader = createMineReader({ invoke: async () => { throw new Error("no"); } });
  const b = button();
  await reader.press("hello", b);
  assert.match(b.textContent, /could not/);
}

console.log("ok: read-mine - masked first, second press stops, failure said");
