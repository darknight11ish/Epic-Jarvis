/**
 * The bar's chrome, as it really renders (2026-10-20, re-pinned 2026-10-27).
 *
 *   node tests/bar-redesign.mjs
 *
 * WHY THIS EXISTS. The 2026-10-20 work order said the bar's far-left mark is
 * an "orb canvas" with a solid #000000 background. It is not: the slot is
 * `#reactor` holding the project's own `faces.html?mode=display` frame (the
 * same one the widget, the floating face and the HUD embed), and the dark
 * square the owner saw is that frame's own opaque canvas, clipped square
 * inside the rounded pill. The fix is a circular clip on the container, and
 * this suite pins it so a later "restyle" cannot quietly un-clip it.
 *
 * The owner's decision of 2026-10-27 changed the rest of the second row to
 * match the HUD, so the pins below are the NEW truth: flat 3 px plates, mono
 * uppercase labels, line glyphs at the HUD's rendered weight, the ice/ice
 * pressed state instead of red or a glow, and the utility cluster cut down to
 * the settings gear and the close. What still holds from 2026-10-20:
 *
 *   - the face slot is circular and clips; the frame stays the same square;
 *   - the mini-core's glow is driven by the bar's ONE state source
 *     (html[data-state] / html[data-voice]), not by a second one;
 *   - the five mode controls are labelled with one visible word each, and
 *     their ids/aria meanings are unchanged;
 *   - the preset chip and the lane badge are one compound control made of
 *     BOTH original nodes, joined only while the preset half is really there;
 *   - the window utilities are one group, close last, with Esc still hiding;
 *   - the submit keycap sits on the input row and Enter still submits.
 *
 * NOT here, because it needs a real desktop window: how it looks over the
 * owner's wallpaper, and the real WebView2's painting. The shapes below are
 * measured in the same shipped page and stylesheet the app loads.
 */
import assert from "node:assert/strict";
import * as K from "./uikit.mjs";

const { base, close } = await K.serve();
const browser = await K.launch();

const fails = [];
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

const open = (data = {}, viewport = { width: 750, height: 84 }) =>
  K.open(browser, base, "index.html", data, viewport);

/* ── The slot that actually holds the face ──────────────────────────────── */

await check("the bar's mark is #reactor holding the real face frame, not an orb", async () => {
  const page = await open();
  const got = await page.evaluate(() => ({
    reactor: Boolean(document.querySelector(".reactor#reactor")),
    frame: Boolean(document.querySelector("#reactor .reactor#reactor #reactor-face")) ||
           Boolean(document.querySelector("#reactor-face")),
    frameSrc: document.querySelector("#reactor-face")?.getAttribute("src") || "",
    orbLike: [...document.querySelectorAll("*")].filter((el) =>
      /(^|[\s-])orb([\s-]|$)|avatar|mini-core/i.test(`${el.id} ${el.className}`)).length,
  }));
  await page.close();
  assert.equal(got.reactor, true, "the bar lost #reactor");
  assert.equal(got.frame, true, "the face frame is gone from the slot");
  assert.match(got.frameSrc, /faces\.html\?mode=display/, "the slot no longer embeds the project's face");
  assert.equal(got.orbLike, 0,
    "an orb/avatar element appeared - the real slot is #reactor, and a second drawing would drift from the face every other surface shows");
});

await check("the face slot is clipped to a circle, and the frame is still square", async () => {
  const page = await open();
  const got = await page.evaluate(() => {
    const r = document.querySelector("#reactor");
    const f = document.querySelector("#reactor-face");
    const cs = getComputedStyle(r);
    const b = r.getBoundingClientRect();
    const fb = f.getBoundingClientRect();
    return { radius: cs.borderRadius, overflow: cs.overflow,
             w: Math.round(b.width), h: Math.round(b.height),
             fw: Math.round(fb.width), fh: Math.round(fb.height) };
  });
  await page.close();
  /* The black square was a SQUARE opaque canvas inside a rounded pill: the
     clip is the fix. A later rule that drops overflow or the radius brings
     the hard corners back, and nothing else would notice. */
  assert.equal(got.radius, "50%", `the slot is ${got.radius}, not a circle`);
  assert.equal(got.overflow, "hidden", "the circle no longer clips its frame");
  assert.equal(got.w, 40, `the slot is ${got.w}px wide, not the 40px miniature`);
  assert.equal(got.h, got.w, "the slot is no longer square");
  assert.equal(got.fw, got.w, "the frame no longer fills its slot");
  assert.equal(got.fh, got.fw, "the frame is being squeezed inside the slot");
});

await check("the mini-core glow follows the bar's one state source", async () => {
  const page = await open();
  const core = () => page.evaluate(() => {
    const r = document.querySelector("#reactor");
    const cs = getComputedStyle(r);
    return { glow: cs.getPropertyValue("--core-glow").trim(), shadow: cs.boxShadow };
  });
  const idle = await core();
  await page.evaluate(() => { document.documentElement.dataset.voice = "listening"; });
  await page.waitForTimeout(320);
  const listening = await core();
  await page.evaluate(() => { document.documentElement.dataset.voice = ""; document.documentElement.dataset.state = "approval"; });
  await page.waitForTimeout(320);
  const approval = await core();
  await page.close();
  assert.ok(idle.glow, "the mini-core has no glow colour at rest");
  assert.notEqual(listening.glow, idle.glow,
    "listening did not reach the mini-core - it would keep the idle colour while the microphone is live");
  assert.notEqual(approval.glow, listening.glow,
    "waiting for the owner's decision did not reach the mini-core");
  assert.notEqual(approval.shadow, idle.shadow, "the glow's spread/strength never changes with the state");
});

/* ── The labelled modes ─────────────────────────────────────────────────── */

await check("each primary mode is one icon plus one visible word", async () => {
  const page = await open();
  const rows = await page.evaluate(() => {
    const strip = document.querySelector(".mode-strip");
    if (!strip) return null;
    const px = (v) => Math.round(parseFloat(v) * 100) / 100;
    return [...strip.querySelectorAll(":scope > button")].map((b) => {
      const label = b.querySelector(".chip-label");
      const svg = b.querySelector("svg");
      const ls = label ? getComputedStyle(label) : null;
      const ss = svg ? getComputedStyle(svg) : null;
      const box = b.getBoundingClientRect();
      const glyphBox = svg ? svg.getBoundingClientRect() : null;
      // The rendered line weight: CSS stroke-width x display px / viewBox px.
      const vb = svg ? Number(svg.getAttribute("viewBox").split(" ")[3]) : 0;
      const strokePx = ss && glyphBox ? px(ss.strokeWidth) * (glyphBox.width / vb) : 0;
      return {
        id: b.id,
        word: label ? label.textContent.trim() : "",
        labelledForTheEyeOnly: label ? label.getAttribute("aria-hidden") : null,
        icon: glyphBox ? Math.round(glyphBox.width) : 0,
        aria: b.getAttribute("aria-label") || "",
        labelFont: ls ? ls.fontFamily : "",
        labelSize: ls ? ls.fontSize : "",
        labelCase: ls ? ls.textTransform : "",
        labelTracking: ls ? ls.letterSpacing : "",
        radius: getComputedStyle(b).borderTopLeftRadius,
        fill: ss ? ss.fill : "",
        stroke: ss ? ss.stroke : "",
        strokePx,
        plate: Math.round(box.height),
      };
    });
  });
  await page.close();
  assert.ok(rows, "there is no .mode-strip holding the modes");
  const want = [
    ["mic", "Voice"],
    ["voice-auto", "Hey Atlas"],
    ["jarvis-live-toggle", "Live"],
    ["watch-toggle", "Watch"],
    ["private", "Incognito"],
  ];
  for (const [id, word] of want) {
    const row = rows.find((r) => r.id === id);
    assert.ok(row, `#${id} left the mode row`);
    assert.equal(row.word, word, `#${id}'s visible word is "${row.word}", not "${word}"`);
    assert.equal(row.labelledForTheEyeOnly, "true",
      `#${id}'s new label is not aria-hidden - it would become part of the button's accessible name`);
    assert.ok(row.icon >= 14 && row.icon <= 18, `#${id}'s icon is ${row.icon}px, not a 16px glyph`);
  }
  assert.equal(rows.some((r) => /screen/i.test(r.word)), false,
    "a Screen control appeared in the bar: \"Look at this\" is a KEY on purpose - a button here would cover the screen it is about to look at");
});

/* The owner's decision of 2026-10-27: the row is the HUD's plate family. */
await check("the mode row is flat 3px plates with mono, uppercase, tracked labels", async () => {
  const page = await open();
  const got = await page.evaluate(() => {
    const strip = document.querySelector(".mode-strip");
    const rows = [...strip.querySelectorAll(":scope > button")].map((b) => {
      const label = b.querySelector(".chip-label");
      const ls = getComputedStyle(label);
      const bs = getComputedStyle(b);
      return { id: b.id, radius: bs.borderTopLeftRadius, border: bs.borderTopWidth,
               font: ls.fontFamily, size: ls.fontSize, casing: ls.textTransform,
               tracking: ls.letterSpacing };
    });
    const route = getComputedStyle(document.getElementById("route"));
    const preset = getComputedStyle(document.getElementById("preset-chip"));
    return { rows, routeRadius: route.borderTopLeftRadius, routeFont: route.fontFamily,
             routeSize: route.fontSize, routeCase: route.textTransform,
             presetRadius: preset.borderTopLeftRadius, presetFont: preset.fontFamily,
             presetSize: preset.fontSize };
  });
  await page.close();
  for (const r of got.rows) {
    assert.equal(r.radius, "3px", `#${r.id} is ${r.radius}, not a 3px plate`);
    assert.equal(r.border, "1px", `#${r.id} lost its 1px plate border`);
    assert.match(r.font, /Cascadia|IBM Plex Mono|JetBrains Mono|Consolas|monospace/i,
      `#${r.id}'s label is not mono: ${r.font}`);
    assert.equal(r.size, "12px", `#${r.id}'s label is ${r.size}, not the 12px the owner picked`);
    assert.equal(r.casing, "uppercase", `#${r.id}'s label is ${r.casing}, not uppercase`);
    assert.equal(r.tracking, "0.72px",
      `#${r.id}'s tracking is ${r.tracking}, not the 0.06em that keeps 12px words in the row`);
  }
  assert.equal(got.routeRadius, "3px", `the lane badge is ${got.routeRadius}, not a 3px plate`);
  assert.equal(got.routeFont.includes("mono") || /Cascadia|Consolas/.test(got.routeFont), true,
    `the lane badge's tier is not mono: ${got.routeFont}`);
  assert.equal(got.routeSize, "10px", `the lane badge's tier is ${got.routeSize}, not 10px`);
  assert.equal(got.routeCase, "uppercase", "the lane tier is not uppercase");
  assert.equal(got.presetRadius, "3px", `the preset chip is ${got.presetRadius}, not a 3px plate`);
  assert.match(got.presetFont, /Cascadia|IBM Plex Mono|JetBrains Mono|Consolas|monospace/i,
    `the preset chip's name is not mono: ${got.presetFont}`);
  assert.equal(got.presetSize, "10px", `the preset chip's name is ${got.presetSize}, not 10px`);
});

/* Every chip glyph is a line drawing, never a filled silhouette. */
await check("every chip glyph is a stroke, at the HUD's rendered line weight", async () => {
  const page = await open();
  const got = await page.evaluate(() => {
    const out = [];
    for (const id of ["mic", "voice-auto", "jarvis-live-toggle", "watch-toggle", "private",
                      "open-settings", "hide-bar"]) {
      const svg = document.querySelector(`#${id} svg`);
      if (!svg) { out.push({ id, missing: true }); continue; }
      const cs = getComputedStyle(svg);
      const box = svg.getBoundingClientRect();
      const vb = Number(svg.getAttribute("viewBox").split(" ")[3]);
      out.push({ id, fill: cs.fill, stroke: cs.stroke,
                 strokeWidth: parseFloat(cs.strokeWidth),
                 rendered: Math.round(parseFloat(cs.strokeWidth) * (box.width / vb) * 100) / 100,
                 viewBox: svg.getAttribute("viewBox") });
    }
    return out;
  });
  await page.close();
  for (const g of got) {
    assert.ok(!g.missing, `#${g.id} has no glyph`);
    assert.equal(g.fill, "none", `#${g.id}'s glyph is still filled (${g.fill}), not a line drawing`);
    assert.notEqual(g.stroke, "none", `#${g.id}'s glyph has no stroke at all`);
    // The HUD draws 24-unit at stroke 1.8 and shows it at 14px: 1.05px.
    assert.ok(Math.abs(g.rendered - 1.05) <= 0.02,
      `#${g.id}'s line renders ${g.rendered}px (stroke ${g.strokeWidth} on ${g.viewBox} shown at ` +
      `${g.rendered ? "its own size" : "?"}), not the HUD's 1.05px`);
  }
});

await check("the mode ids and their names are the ones the suites know", async () => {
  const page = await open();
  const got = await page.evaluate(() => ({
    liveAria: document.querySelector("#jarvis-live-toggle").getAttribute("aria-label"),
    watchAria: document.querySelector("#watch-toggle").getAttribute("aria-label"),
    micName: document.querySelector("#mic-label")?.textContent || "",
    incognitoName: document.querySelector("#private .sr-only")?.textContent || "",
    incognitoTitle: document.querySelector("#private").getAttribute("title") || "",
    voiceTitle: document.querySelector("#voice-auto").getAttribute("title") || "",
    voicePressed: document.querySelector("#voice-auto").getAttribute("aria-pressed"),
    // The owner's one-chip decision: the old temporary button is not in the
    // document at all, not hidden.
    temporary: document.querySelector("#temporary"),
    sayable: document.querySelector("#sayable-toggle"),
    pin: document.querySelector("#pin"),
  }));
  await page.close();
  assert.equal(got.liveAria, "Atlas Live");
  assert.equal(got.watchAria, "Watch with me");
  assert.match(got.micName, /Hold to talk to Atlas/);
  assert.equal(got.incognitoName, "Incognito");
  assert.match(got.incognitoTitle, /incognito chat/i,
    "the one chip's tooltip must say what its name says");
  assert.doesNotMatch(got.incognitoTitle, /private/i,
    "the one chip's tooltip still says \"private chat\" beside the word Incognito");
  assert.match(got.voiceTitle, /hey Atlas/i, "the wake-word chip must say what it listens for");
  assert.equal(got.voicePressed, "false");
  assert.equal(got.temporary, null, "the #temporary button is still in the DOM (owner, 2026-10-27)");
  assert.equal(got.sayable, null, "the \"?\" primer door is still in the DOM");
  assert.equal(got.pin, null, "the #pin button is still in the DOM");
});

/* Pressed is the HUD's "on": ice text + ice-edged border, never red or a glow. */
await check("a pressed mode is ice-coloured with an ice border, never red and never a glow", async () => {
  const page = await open();
  // The colour/border transition is 140ms: set the state and let it land, or
  // the read below catches the old colour mid-ease.
  await page.evaluate(() => {
    for (const id of ["jarvis-live-toggle", "watch-toggle", "mic", "private"]) {
      document.getElementById(id).setAttribute("aria-pressed", "true");
    }
  });
  await page.waitForTimeout(300);
  const got = await page.evaluate(() => {
    const probe = document.createElement("span");
    document.body.appendChild(probe);
    probe.style.color = "var(--accent)";
    const accent = getComputedStyle(probe).color;
    probe.style.borderColor = "var(--border-accent)";
    const accentBorder = getComputedStyle(probe).borderTopColor;
    probe.remove();
    const read = (id) => {
      const el = document.getElementById(id);
      const cs = getComputedStyle(el);
      return { color: cs.color, border: cs.borderTopColor, shadow: cs.boxShadow,
               fill: getComputedStyle(el.querySelector("svg")).fill };
    };
    return { accent, accentBorder,
             live: read("jarvis-live-toggle"), watch: read("watch-toggle"),
             mic: read("mic"), incognito: read("private") };
  });
  await page.close();
  for (const [id, pressed] of Object.entries(got)) {
    if (id === "accent" || id === "accentBorder") continue;
    assert.equal(pressed.color, got.accent,
      `#${id} pressed paints ${pressed.color}, not the ice --accent (${got.accent})`);
    assert.equal(pressed.border, got.accentBorder,
      `#${id} pressed paints its border ${pressed.border}, not --border-accent (${got.accentBorder})`);
    assert.equal(pressed.shadow, "none",
      `#${id} pressed still has a glow: ${pressed.shadow}`);
  }
  // Red is the HUD's stop/recording colour: no pressed mode may wear it.
  assert.notEqual(got.live.color, "rgb(255, 0, 0)");
  assert.doesNotMatch(got.live.color, /^rgba?\(2[0-5]\d,\s*\d{1,2},/,
    `Live's pressed colour is red (${got.live.color}) - red is reserved for stop/recording`);
});

/* ── The compound model + lane plate ────────────────────────────────────── */

await check("the compound pill is both original nodes, joined only when a preset exists", async () => {
  const page = await open();
  const joined = () => page.evaluate(() => {
    const pill = document.querySelector(".model-pill");
    const chip = document.querySelector("#preset-chip");
    const route = document.querySelector("#route");
    const sep = document.querySelector(".model-pill-sep");
    const cs = getComputedStyle(chip);
    const rs = getComputedStyle(route);
    return {
      inside: Boolean(pill && chip && route && pill.contains(chip) && pill.contains(route)),
      sepDisplay: sep ? getComputedStyle(sep).display : "MISSING",
      chipHidden: chip.hidden,
      chipInner: [cs.borderTopRightRadius, cs.borderBottomRightRadius],
      chipOuter: [cs.borderTopLeftRadius, cs.borderBottomLeftRadius],
      routeInner: [rs.borderTopLeftRadius, rs.borderBottomLeftRadius],
      routeOuter: [rs.borderTopRightRadius, rs.borderBottomRightRadius],
      oneRow: chip.hidden || !route.offsetParent ? null :
        Math.abs(chip.getBoundingClientRect().y - route.getBoundingClientRect().y) < 2,
    };
  });
  const hidden = await joined();
  /* The PC has not named a preset in this stub: the chip is hidden and the
     pill must be the lane badge alone, exactly as the bar looked before. */
  assert.equal(hidden.inside, true, "the preset chip and lane badge are no longer one compound control");
  assert.equal(hidden.chipHidden, true, "the bar is asserting a preset with no reading");
  assert.equal(hidden.sepDisplay, "none", "the hairline is drawn between one half and nothing");
  assert.deepEqual(hidden.routeInner, ["3px", "3px"],
    "with no preset half, the lane badge is not a whole 3px plate");

  /* The state the PC really sends when it HAS named one: focus-presets-bar.js
     unhides the chip and writes its label. Both halves must then read as one
     joined control - the chip's name and behaviour are still its own. */
  await page.evaluate(() => {
    const chip = document.getElementById("preset-chip");
    chip.hidden = false;
    document.getElementById("preset-chip-label").textContent = "Deep Work";
  });
  await page.waitForTimeout(120);
  const shown = await joined();
  await page.close();
  assert.equal(shown.sepDisplay, "block", "the hairline never appears between the two halves");
  assert.equal(shown.oneRow, true, "the two halves are not on one row");
  assert.deepEqual(shown.chipInner, ["0px", "0px"],
    `the preset half's inner corners are ${shown.chipInner} - not joined`);
  assert.deepEqual(shown.chipOuter, ["3px", "3px"], "the preset half's outer edge is not a 3px plate");
  assert.deepEqual(shown.routeInner, ["0px", "0px"],
    `the lane half's inner corners are ${shown.routeInner} - not joined`);
  assert.deepEqual(shown.routeOuter, ["3px", "3px"], "the lane half's outer edge is not a 3px plate");
});

/* ── The utility cluster ────────────────────────────────────────────────── */

await check("the window utilities are one group, close last, with no badge and Esc still hiding", async () => {
  const page = await open();
  const got = await page.evaluate(() => {
    const group = document.querySelector(".utility-cluster");
    if (!group) return null;
    const ids = [...group.querySelectorAll(":scope > button")].map((b) => b.id);
    const badge = group.querySelector(".key-badge");
    return {
      role: group.getAttribute("role"),
      label: group.getAttribute("aria-label"),
      ids,
      last: ids[ids.length - 1],
      badge: badge ? badge.textContent.trim() : null,
      pin: document.querySelector("#pin"),
      sayable: document.querySelector("#sayable-toggle"),
      pinText: document.body.textContent.includes("Pin window"),
    };
  });
  assert.ok(got, "the bar has no utility cluster");
  assert.equal(got.role, "group");
  assert.ok(got.label, "the cluster has no name for a screen reader");
  // The owner's decision of 2026-10-27: the "?" primer door and the pin left
  // the bar; the gear and the close are what remain.
  assert.deepEqual(got.ids, ["open-settings", "hide-bar"]);
  assert.equal(got.last, "hide-bar", "the close is no longer the last control (it already was at the right end, not mid-bar)");
  assert.equal(got.badge, null, "the Esc key badge is still in the bar");
  assert.equal(got.pin, null, "the #pin button is still in the bar");
  assert.equal(got.sayable, null, "the \"?\" primer door is still in the bar");

  // Esc-to-hide is the bar's own keydown handler, not the removed badge.
  const before = await page.evaluate(() => window.__calls.length);
  await page.keyboard.press("Escape");
  await page.waitForTimeout(250);
  const after = await page.evaluate(() => window.__calls.map((c) => c[0]));
  const hides = after.slice(before).filter((c) => c === "hide_quickbar");
  await page.close();
  assert.equal(hides.length, 1, "Esc no longer hides the bar - the badge was the only thing that named it, not the only thing that did it");
});

/* ── The submit keycap ──────────────────────────────────────────────────── */

await check("the submit keycap sits on the input row and Enter still submits", async () => {
  const page = await open();
  const place = await page.evaluate(() => {
    const k = document.querySelector("#submit-hint");
    const field = document.querySelector("#prompt-field");
    return {
      parent: k ? k.parentElement.id : "MISSING",
      sameRow: k && field
        ? Math.abs(k.getBoundingClientRect().y - field.getBoundingClientRect().y) < 12
        : false,
      title: k ? k.getAttribute("title") : "",
      border: k ? getComputedStyle(k).borderTopColor : "",
      tag: k ? k.tagName.toLowerCase() : "",
    };
  });
  assert.equal(place.parent, "bar", "the keycap is not on the input row");
  assert.equal(place.sameRow, true, "the keycap is not level with the input");
  assert.equal(place.tag, "kbd");
  assert.match(place.title, /Enter/, "the keycap does not say which key it is");
  assert.notEqual(place.border, "rgba(0, 0, 0, 0)",
    "the keycap lost its accent edge and no longer reads as the primary action");

  await page.locator("#prompt").fill("what is 2 + 2");
  await page.locator("#prompt").press("Enter");
  await page.waitForTimeout(300);
  const after = await page.locator("#prompt").inputValue();
  await page.close();
  assert.equal(after, "", "Enter no longer submits - moving the keycap changed the one submit path");
});

/* ── The shell/stack guardrail, and all three themes ────────────────────── */

await check("the bar is still 80px tall with its two rows, under the 720px shell clamp", async () => {
  const page = await open();
  const got = await page.evaluate(() => {
    const bar = document.getElementById("bar").getBoundingClientRect();
    const shell = getComputedStyle(document.getElementById("shell"));
    return { barH: Math.round(bar.height), maxH: shell.maxHeight,
             stack: Boolean(document.getElementById("stack")),
             zones: [...document.querySelector(".bar-meta").children]
               .map((el) => el.className.split(" ")[0]),
             attachHidden: document.getElementById("attach-chip").hidden,
             modeHidden: document.getElementById("mode-chip").offsetWidth === 0 };
  });
  await page.close();
  assert.equal(got.barH, 80, `the bar is ${got.barH}px tall - the window's 80px row moved`);
  assert.equal(got.maxH, "720px", "the shell clamp the Rust side enforces moved");
  assert.equal(got.stack, true, "#stack is gone - answer cards would have nowhere to go");
  // The three zones the redesign is, plus the one file chip the owner's
  // decision of 2026-11-09 added (JARVIS-API.md section 163.6). The chip is
  // empty and hidden until a file is dropped, so the 80px row is unchanged.
  // The project list (chat-project.js, 2026-12-11) is hidden until the Project
  // chip is pressed, so it adds no height either.
  // The mode label (mode-chip.js, 2026-12-27) is hidden until a mode is on.
  assert.equal(got.modeHidden, true, "the mode label takes space with no mode on");
  assert.deepEqual(got.zones,
    ["preset-chip", "model-pill", "mode-strip", "project-menu", "attach-chip", "utility-cluster"],
    "the bar's second row is not the zones the redesign is, plus the project list and the file chip");
  assert.equal(got.attachHidden, true, "the file chip takes space with no file attached");
});

for (const theme of ["deep-space", "paper", "high-contrast"]) {
  await check(`the redesign survives the ${theme} theme`, async () => {
    const page = await open({ theme });
    const got = await page.evaluate(() => {
      const r = getComputedStyle(document.querySelector("#reactor"));
      const shell = getComputedStyle(document.getElementById("shell"));
      return { radius: r.borderRadius, overflow: r.overflow,
               shellBg: shell.backgroundColor, barH: Math.round(document.getElementById("bar").getBoundingClientRect().height) };
    });
    await page.close();
    assert.equal(got.radius, "50%");
    assert.equal(got.overflow, "hidden");
    assert.notEqual(got.shellBg, "rgba(0, 0, 0, 0)", `${theme}: the shell has no surface at all`);
    assert.equal(got.barH, 80, `${theme}: the bar changed height`);
  });
}

await browser.close();
close();
console.log(fails.length ? `\n${fails.length} failed: ${fails.join(", ")}`
  : "\nthe bar's redesign holds: circular core, one state colour, labelled modes, compound pill, utility cluster");
process.exit(fails.length ? 1 : 0);
