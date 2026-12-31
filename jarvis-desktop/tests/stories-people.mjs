/**
 * The Story desk window: the shell, the family garden, Profile, Board, Finish, check-ins
 * and the book cover helper.
 *
 *     node tests/stories-people.mjs
 *
 * The Tauri bridge is a stand-in; what it answers comes from the REAL backend modules
 * (jarvis_story_desk and friends) run over a made-up family in a temporary folder, with a
 * stand-in model. With no Python here the browser checks are SKIPPED, never passed.
 */
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import readline from "node:readline";
import { fileURLToPath } from "node:url";
import { findPython } from "./lib/python.mjs";
import * as K from "./uikit.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const SRC = join(HERE, "..", "src");
const BACKEND = resolve(HERE, "..", "..", "backend");
const read = (name) => readFileSync(join(SRC, name), "utf8");

const fails = [];
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

await check("the page has no inline script or style, and its stylesheet writes no colour of its own", () => {
  const html = read("stories.html");
  assert.ok(!/<script(?![^>]*\bsrc=)[^>]*>/.test(html), "an inline script");
  assert.ok(!/<style|\sstyle=/.test(html), "an inline style");
  const css = read("stories.css").replace(/\/\*[\s\S]*?\*\//g, "");
  assert.deepEqual(css.match(/#[0-9a-fA-F]{3,8}\b|\brgba?\(\s*\d/g) || [], []);
});

await check("nothing on these screens builds markup from data", () => {
  for (const f of ["stories.js", "stories-people.js", "stories-cover.js", "stories-print.js", "stories-book.js"]) {
    const code = read(f).replace(/\/\*[\s\S]*?\*\//g, "");
    assert.ok(!/innerHTML|insertAdjacentHTML|outerHTML/.test(code), `${f} builds markup from text`);
  }
});

/* ---- the real backend behind a stand-in bridge ------------------------------ */

const PROGRAM = String.raw`
import base64, io, json, math, os, struct, sys, tempfile, wave, zlib
from pathlib import Path
HERE = Path(os.environ["STORY_BACKEND"])
sys.path.insert(0, str(HERE))
TMP = Path(tempfile.mkdtemp(prefix="story-ui-"))
os.environ["JARVIS_CONFIG_DIR"] = os.environ["OPENJARVIS_CONFIG_DIR"] = str(TMP / "config")
from _where import BACKEND
sys.path.insert(0, str(BACKEND))
import jarvis_story_desk as D
import jarvis_transcripts as T
BOX = TMP / "Documents"; BOX.mkdir()

def model(system, user, schema, tokens):
    p = schema.get("properties", {})
    if "found" in p:
        import re
        out = []
        for kind, q in (("place", "the bakery wall"), ("love", "The blue bicycle"),
                        ("person", "My father cried that night"), ("saying", "bread as if nothing had happened")):
            for ln in user.split("\n"):
                m = re.match(r"\D*?(\d+)", ln)
                if q in ln and m:
                    out.append({"line": int(m.group(1)), "kind": kind, "quote": q})
        return {"found": out}
    if "together" in p:
        return {"questions": ["What did the bakery smell like early in the morning?",
                              "Who else rode the blue bicycle?"],
                "together": [{"cards": [1, 2], "why": "bakery bicycle"}], "angle": "object", "angle_why": "bicycle"}
    if "easy" in p:
        return {"easy": ["What do you remember about the bakery?", "Who came in first in the morning?"],
                "deeper": ["What happened on the mornings after?"]}
    if "scenes" in p:
        return {"scenes": [{"name": "Bicycle by the wall", "scene": "A blue bicycle leaning on a bakery wall in "
                            "early light.", "why": "Matches the one thing to remember."}]}
    return {}

def in_box(path):
    real = os.path.realpath(path)
    return (real, str(BOX)) if real.startswith(str(BOX)) else None

D.configure(ask=model, allowed=in_box, folders=lambda: [str(BOX)], snapshot=lambda p, w: {"ok": True},
            tier=lambda a: "ask", spawn=lambda fn: fn(), gate=lambda a, d, p: None)

def do(verb, **body):
    code, out = D.handle_post({"do": verb, **body})
    if code != 200: print("SEED", verb, code, out, file=sys.stderr)
    return out

def png(w, h, a, b):
    rows = b"".join(b"\x00" + b"".join(bytes(a if (x + y) < (w + h) // 2 else b) for x in range(w)) for y in range(h))
    def chunk(k, d): return struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))

if os.environ.get("SEED", "1") == "1":
    do("setup", folder=0)
    P = do("person_add", name="Rosa Alvarez")["person"]
    do("person_add", name="Sam")
    ROOT = BOX / "Family stories" / "Rosa Alvarez"
    (ROOT / "files").mkdir(exist_ok=True)
    (ROOT / "files" / "Wedding day.png").write_bytes(png(300, 300, (196, 138, 44), (15, 94, 102)))
    (ROOT / "files" / "Old kitchen.png").write_bytes(png(300, 200, (111, 122, 52), (166, 75, 53)))
    (ROOT / "files" / "Letter from 1961.pdf").write_bytes(b"%PDF-1.4")
    me = D.view({"what": "person", "person": P})[1]
    photo = [f for f in me["files"] if f["name"].startswith("Wedding")][0]["id"]
    do("profile", person=P, called="Nana", relation="Grandmother", born="1941", place="Puebla, Mexico",
       about="Loves the radio, strong coffee and arguing about how to make bread. Came north in 1964 with one suitcase.",
       photo=photo, goal="booklet")
    do("person_set", person=P, consent="yes", share="family", form="long")
    do("card", person=P, text="The bakery on Mill Street", tag="place", by="them")
    do("card", person=P, text="How she met Grandpa", col="ask", tag="moment", by="me")
    do("card", person=P, text="The blue bicycle", tag="thing", by="them")
    do("card", person=P, text="The night the river rose", col="write", tag="moment", by="them")
    do("card", person=P, text="Her mother's recipe tin", col="told", tag="thing", by="them")
    do("card", person=P, text="What the radio was playing", col="ask", tag="question", by="me")
    do("care", person=P, kind="gently", words="Her brother Tomas")
    do("care", person=P, kind="helps", words="Tea first, mornings only")
    do("care", person=P, kind="avoid", words="The divorce")
    do("note", person=P, words="Bring the blue photo album next time.")
    do("note", person=P, words="She gets tired after about half an hour.", mine=True)
    do("sitting", person=P, went="well", words="Laughed about the bread.")
    (ROOT / "recordings").mkdir(exist_ok=True)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(b"\x00\x00" * 16000 * 40)
    (ROOT / "recordings" / "Talk.wav").write_bytes(buf.getvalue())
    (ROOT / "recordings" / "Talk - transcript.md").write_text(T.render(
        recording="Talk.wav", seconds=40, speakers=["Rosa"], gaps=[], lines=[
            {"start": 1, "speaker": "Rosa", "text": "The blue bicycle leaned on the bakery wall all summer long, in 1952."},
            {"start": 9, "speaker": "Rosa", "text": "My father cried that night and never spoke of it again."},
            {"start": 20, "speaker": "Rosa", "text": "In the morning there was bread as if nothing had happened. That was 1958."}]),
        encoding="utf-8")
    do("notice", person=P)
    do("page_new", person=P, title="The blue bicycle")
    do("page_new", person=P, title="The bakery mornings")
    me = D.view({"what": "person", "person": P})[1]
    g = me["pages"][0]["id"]
    page = D.view({"what": "page", "person": P, "page": g})[1]
    do("page_save", person=P, page=g, was=page["sha"], text="# The blue bicycle\n\nThe bicycle stood by the bakery "
       "wall every morning. The recipe tin sat by the window with the recipe tin.\n")
    do("page_state", person=P, page=g, state="agreed")

for line in sys.stdin:
    cmd = json.loads(line)
    if cmd["command"] == "stories_get":
        code, out = D.view(cmd["args"]["query"])
    elif cmd["command"] == "stories_do":
        code, out = D.handle_post(cmd["args"]["body"])
    elif cmd["command"] == "stories_family":
        code, out = 200, {}
    else:
        code, out = 404, {"said": "no such command"}
    print(json.dumps({"status": code, "body": out}), flush=True)
`;

const python = findPython();
if (!python) {
  console.log("SKIPPED the browser checks - no Python here to answer for the PC");
  process.exit(fails.length ? 1 : 0);
}

function pc(seed) {
  const env = { ...process.env, STORY_BACKEND: BACKEND, SEED: seed ? "1" : "0", PYTHONUTF8: "1" };
  delete env.JARVIS_BACKEND;
  const child = spawn(python, ["-B", "-c", PROGRAM], { env, stdio: ["pipe", "pipe", "inherit"] });
  const waiting = [];
  readline.createInterface({ input: child.stdout }).on("line", (line) => {
    // Stopping the stand-in can cut a large reply in half; that half is not a reply.
    if (child.killed) return;
    if (line.startsWith("{") && waiting.length) waiting.shift()(JSON.parse(line));
  });
  child.on("exit", () => { for (const w of waiting.splice(0)) w({ status: 0, body: { said: "gone" } }); });
  const log = [];
  return {
    log,
    ask: (command, args) => new Promise((done) => {
      log.push({ command, args });
      waiting.push(done);
      child.stdin.write(`${JSON.stringify({ command, args })}\n`);
    }),
    stop: () => child.kill(),
  };
}

const { base, close } = await K.serve();
const browser = await K.launch();

async function opened(seed = true, width = 1440) {
  const back = pc(seed);
  const page = await browser.newPage({ viewport: { width, height: 900 } });
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  await page.exposeFunction("__pc", back.ask);
  await page.addInitScript(() => {
    window.__TAURI__ = { core: { invoke: (command, args) => window.__pc(command, args || {}) } };
  });
  await page.goto(`${base}/stories.html`);
  const done = async () => {
    await page.close();
    back.stop();
    assert.deepEqual(errors, [], "the page threw");
  };
  return { page, back, done };
}

const verbs = (back) => back.log.filter((c) => c.command === "stories_do").map((c) => c.args.body);
const text = (page, sel) => page.$eval(sel, (e) => e.innerText);

async function rosa(width) {
  const w = await opened(true, width);
  await w.page.click(".st-person-btn:has-text('Rosa')", { timeout: 15000 });
  await w.page.waitForSelector(".st-quote", { timeout: 15000 });
  return w;
}

await check("first run: pick a folder, then add the first person", async () => {
  const { page, back, done } = await opened(false);
  await page.click("text=Use this folder");
  await page.fill("#st-k-first-name", "Ana");
  await page.click("#st-setup >> text=Add this person");
  await page.waitForSelector(".st-hero h2:has-text('Ana')");
  assert.deepEqual(verbs(back).slice(0, 2).map((v) => v.do), ["setup", "person_add"]);
  await done();
});

await check("with no one open the desk is a garden, one plot per person", async () => {
  const { page, done } = await opened();
  await page.waitForSelector(".st-plot");
  assert.equal(await page.locator(".st-plot").count(), 2);
  const all = await text(page, "#st-setup");
  assert.ok(all.includes("Rosa Alvarez") && all.includes("Sam"));
  await page.click(".st-plot:has-text('Sam')");
  await page.waitForSelector(".st-hero h2:has-text('Sam')");
  await done();
});

await check("coming back to the window lists a person added elsewhere", async () => {
  const { page, done } = await opened();
  await page.waitForSelector(".st-plot");
  // Added "from chat": behind the page's back, then the window gets focus.
  await page.evaluate(() => window.Stories.do({ do: "person_add", name: "Ana" }));
  assert.equal(await page.locator(".st-plot").count(), 2);
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await page.waitForSelector(".st-plot:has-text('Ana')");
  await done();
});

await check("the profile shows who they are, their own words, and a jump to the recording", async () => {
  const { page, done } = await rosa();
  const all = await text(page, "#st-profile");
  for (const words of ["Called Nana", "Loves the radio", "My father cried that night", "Go gently", "1952",
    "Just for me", "Letter from 1961.pdf"]) assert.ok(all.includes(words), `missing: ${words}`);
  assert.ok(!/undefined|\[object|\bnull\b|%/.test(all), "a broken value or a percent on screen");
  // the Listen half takes state.jump as soon as it is told, so catch the message itself
  await page.evaluate(() => window.Stories.on("jump", (to) => { window.__jumped = { ...to }; }));
  await page.click(".st-quote .st-link >> nth=0");
  const jump = await page.evaluate(() => ({ jump: window.__jumped, tab: window.Stories.state.tab }));
  assert.equal(jump.tab, "listen");
  assert.ok(jump.jump.rec && jump.jump.at >= 0);
  await done();
});

await check("a check-in asks one question, keeps the answer as a private note, and sets how often", async () => {
  const { page, back, done } = await rosa();
  await page.click("#st-profile >> text=Check in");
  await page.waitForSelector("#st-checkin-answer");
  await page.selectOption("#st-checkin-every", "week");
  await page.fill("#st-checkin-answer", "The bread argument.");
  await page.click("#st-drawer >> text=Save as a note");
  await page.waitForSelector("#st-drawer", { state: "hidden" });
  assert.ok(verbs(back).some((v) => v.do === "checkin" && v.every === "week"));
  assert.ok(verbs(back).some((v) => v.do === "note" && v.mine === true && v.words === "The bread argument."));
  assert.ok(verbs(back).some((v) => v.do === "checkin" && v.done === true));
  await done();
});

await check("Family is here hides private things and other people, and tells the PC", async () => {
  const { page, back, done } = await rosa();
  await page.click("#st-family");
  const all = `${await text(page, "#st-profile")}\n${await text(page, "#st-people")}`;
  for (const words of ["Her brother Tomas", "The divorce", "She gets tired", "Laughed about the bread", "Sam",
    "Go gently", "Check in"]) assert.ok(!all.includes(words), `still shown: ${words}`);
  assert.ok(all.includes("Bring the blue photo album"), "an ordinary note went too");
  await page.click("#st-tab-board");
  const board = await text(page, "#st-board");
  assert.ok(!board.includes("Plan a sitting") && !board.includes("How do I bring this up?"));
  await page.click("#st-tab-finish");
  assert.ok((await text(page, "#st-finish")).includes("hidden while family is here"));
  assert.deepEqual(back.log.filter((c) => c.command === "stories_family").map((c) => c.args.on), [true]);
  await done();
});

await check("the board moves cards by button, and a suggested question goes under To ask", async () => {
  const { page, back, done } = await rosa();
  await page.click("#st-tab-board");
  const col = (name) => `#st-board .st-col:has(h3:has-text('${name}'))`;
  await page.click(`${col("Ideas")} .st-board-card:has-text('The blue bicycle') [aria-label='Move right']`);
  await page.waitForSelector(`${col("To ask")} .st-board-card:has-text('The blue bicycle')`);
  await page.click("text=Think with me");
  await page.click("button.st-q >> nth=0");
  await page.waitForSelector(`${col("To ask")} .st-board-card:has-text('bakery smell')`);
  assert.ok(verbs(back).some((v) => v.do === "card" && v.col === "ask" && v.by === "atlas"));
  await done();
});

await check("the drawer closes on Escape, and the sitting plan is in it", async () => {
  const { page, done } = await rosa();
  await page.click("#st-tab-board");
  await page.click("text=Plan a sitting");
  await page.waitForSelector("#st-drawer .st-plan h3:has-text('End well')");
  await page.keyboard.press("Escape");
  assert.equal(await page.isHidden("#st-drawer"), true);
  await done();
});

await check("Finish stays shut until the last check is clear, and offers the page", async () => {
  const { page, done } = await rosa();
  await page.click("#st-tab-finish");
  await page.waitForSelector(".st-checks li.bad");
  assert.equal(await page.isDisabled("text=Finish: make the final copy"), true);
  assert.equal(await page.isDisabled("text=Draft Word file"), false);
  await page.click(".st-checks li.bad button >> nth=0");
  assert.equal(await page.evaluate(() => window.Stories.state.tab), "write");
  await done();
});

await check("the book cover: answers become a request to copy, and nothing is sent elsewhere", async () => {
  const { page, back, done } = await rosa();
  await page.click("#st-tab-finish");
  await page.click("[data-k=cover]");
  await page.click("[data-k=cv-step-1]");
  await page.fill("#st-cv-picture", "a blue bicycle by a bakery wall");
  await page.press("#st-cv-picture", "Tab");
  await page.waitForSelector(".st-prompt");
  await page.click("[data-k=cv-step-6]");
  await page.click("[data-k=cv-colours-faded]");
  await page.waitForFunction(() => document.querySelector(".st-prompt").value.includes("parchment"));
  const out = await text(page, ".st-cover");
  assert.ok(out.includes("Before you copy") && out.includes("Atlas does not send this anywhere"));
  assert.ok(!/\bnull\b|undefined/.test(out));
  assert.equal(await page.locator("[data-k=cv-colours-faded] svg rect").count(), 4);
  assert.deepEqual([...new Set(back.log.map((c) => c.command))].sort(), ["stories_do", "stories_get"]);
  await done();
});

await check("the book cover: ideas asked straight after typing use what was just typed", async () => {
  const { page, done } = await rosa();
  await page.click("#st-tab-finish");
  await page.click("[data-k=cover]");
  await page.click("[data-k=cv-step-1]");
  await page.fill("#st-cv-picture", "a blue bicycle by a bakery wall");
  await page.click("[data-k=cv-ideas]");     // no Tab first: the click is what saves it
  await page.waitForFunction(() => document.querySelector(".st-ideas").innerText.includes("Bicycle by the wall"));
  await done();
});

await check("the book cover: one click works straight after typing an answer", async () => {
  const { page, done } = await rosa();
  await page.click("#st-tab-finish");
  await page.click("[data-k=cover]");
  await page.click("[data-k=cv-step-1]");
  await page.click("#st-cv-picture");
  await page.keyboard.type("a red gate");      // no change yet: that comes with the next press
  await page.locator("[data-k=cv-next]").scrollIntoViewIfNeeded();   // a mouse cannot press below the window
  const next = await page.locator("[data-k=cv-next]").boundingBox();
  await page.mouse.move(next.x + next.width / 2, next.y + next.height / 2);
  await page.mouse.down();               // held, as a person's finger is, while the save lands
  await page.waitForTimeout(700);
  await page.mouse.up();
  await page.waitForFunction(() => document.querySelector(".st-cover-q").innerText.includes("Question 3 of"),
    null, { timeout: 5000 });
  await done();
});

await check("the book cover: the private gentle note is hidden while family is here", async () => {
  const { page, done } = await rosa();
  await page.click("#st-tab-finish");
  await page.click("[data-k=cover]");
  await page.click("[data-k=cv-step-1]");
  await page.fill("#st-cv-picture", "her brother Tomas at the gate");
  await page.press("#st-cv-picture", "Tab");
  await page.waitForFunction(() => document.querySelector(".st-cover-out").innerText.includes("gently"));
  await page.click("#st-family");
  await page.waitForTimeout(400);
  assert.ok(!(await text(page, ".st-cover-out")).includes("go gently"));
  await done();
});

await check("a person can be renamed, and keeps their things", async () => {
  const { page, done } = await rosa();
  await page.click("text=Change these details");
  await page.fill("#st-k-rename", "Rosa Alvarez Diaz");
  await page.click("text=Change their name");
  await page.waitForSelector(".st-hero h2:has-text('Rosa Alvarez Diaz')");
  await done();
});

await check("family copies: what to sort out, a printer message to copy, and ticks that are saved", async () => {
  const { page, back, done } = await rosa();
  await page.click("#st-tab-finish");
  await page.click("[data-k=print]");
  await page.waitForSelector("#st-pr-size");
  await page.selectOption("#st-pr-binding", "staple");
  await page.waitForFunction(() => document.querySelector(".st-print .st-tip").innerText.includes("stapled"));
  const out = await text(page, ".st-print");
  assert.ok(out.includes("Atlas orders nothing") && !/\bnull\b|undefined/.test(out));
  assert.ok(verbs(back).some((v) => v.do === "publish_set" && v.binding === "staple"));
  await done();
});

await check("see it as a book: pages turn, saving asks the PC once, Escape closes", async () => {
  const { page, back, done } = await rosa();
  await page.click("#st-tab-finish");
  await page.click("text=See it as a book");
  await page.waitForSelector(".st-book .st-page text", { timeout: 15000 });
  assert.equal(await text(page, ".st-book-where"), "Cover");
  await page.click("[data-k=book-next]");
  assert.match(await text(page, ".st-book-where"), /^Page 1 of \d+$/);
  await page.click("[data-k=book-save]");
  await page.waitForSelector("#st-toast:has-text('Saved')");
  assert.equal(verbs(back).filter((v) => v.do === "book_pdf").length, 1);
  await page.keyboard.press("Escape");
  assert.equal((await page.$(".st-book")) === null, true, "Escape did not close the book");
  await done();
});

await check("it fits from 900 to 2560 wide without scrolling sideways", async () => {
  for (const width of [900, 2560]) {
    const { page, done } = await rosa(width);
    for (const tab of ["profile", "board", "finish"]) {
      await page.click(`#st-tab-${tab}`);
      await page.waitForTimeout(150);
      const over = await page.$eval(`#st-${tab}`, (e) => e.scrollWidth - e.clientWidth);
      assert.ok(over <= 1, `${tab} at ${width} is ${over}px too wide`);
    }
    await done();
  }
});

await browser.close();
close();
if (fails.length) {
  console.log(`\n${fails.length} failed`);
  process.exit(1);
}
console.log("\nall passed");
