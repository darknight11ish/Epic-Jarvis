/**
 * stories-people.js - the people rail, first run, and each person's Profile, Board and Finish.
 * Shell and helpers: stories.js (window.Stories). Words from the PC are shown as they are.
 * Jumping to a moment in a recording: state.jump = {rec, at}, emit "jump", then the Listen tab.
 * Opening a page: state.pageWanted = id, the Write tab, emit "openpage".
 */
const S = window.Stories;
const { el, state } = S;
const $ = (id) => document.getElementById(id);

/** What is typed but not saved yet, so a re-draw never wipes it. */
const drafts = new Map();
const opened = new Set();
const picked = new Set();                    // board cards chosen for "Think with me"
let boardNote = null;                        // the last "Think with me" answer
let checked = null;                          // the last final check

const desk = () => state.desk || {};
const person = () => state.person;
const me = () => state.personId;
const who = () => (person() && (person().profile.called || person().name)) || "them";
const first = (name) => (String(name || "?").trim()[0] || "?").toUpperCase();
const named = (list, id) => (list || []).find((x) => x.id === id);
const when = (on) => {
  const d = new Date(`${on}T12:00:00`);
  if (Number.isNaN(d.getTime())) return on;
  return d.toLocaleDateString(undefined, { day: "numeric", month: "long", year: "numeric" });
};
const clock = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

async function act(body, after) {
  const res = await S.do({ person: me(), ...body });
  S.say(res);
  if (res.ok) {
    if (after) after(res);
    await S.refresh();
  }
  return res;
}

/* ---- drawing that keeps your place ------------------------------------ */

/** While someone is talking into a box, that part of the screen is not drawn again. */
let talkingInto = null;
window.addEventListener("stories:dictation", (e) => {
  const done = e.detail.state === "off";
  talkingInto = done ? null : e.detail.input;
  if (done) setTimeout(drawAll, 0);
});

function redraw(box, ...nodes) {
  if (talkingInto && box.contains(talkingInto)) return;
  const at = document.activeElement;
  const key = at && box.contains(at) ? at.dataset.k : "";
  const sel = key && typeof at.selectionStart === "number" ? [at.selectionStart, at.selectionEnd] : null;
  const top = box.scrollTop;
  box.replaceChildren(...nodes.flat().filter(Boolean));
  box.scrollTop = top;
  if (!key) return;
  const next = box.querySelector(`[data-k="${CSS.escape(key)}"]`);
  if (!next) return;
  next.focus({ preventScroll: true });
  if (sel) {
    try {
      next.setSelectionRange(sel[0], sel[1]);
    } catch { /* not a text box */ }
  }
}

/** A text box, area or list whose unsaved value survives a re-draw. */
function input(key, value, attrs = {}, options) {
  const { tag = options ? "select" : "input", ...rest } = attrs;
  const node = el(tag, { ...rest, "data-k": key, id: `st-k-${key}` });
  const option = (o) => el("option", { value: o.id }, o.name);
  if (options) node.append(...options.map((o) => (o.group ? el("optgroup", { label: o.group }, o.list.map(option)) : option(o))));
  node.value = drafts.has(key) ? drafts.get(key) : value || "";
  const note = () => drafts.set(key, node.value);
  node.addEventListener("input", note);
  node.addEventListener("change", note);
  return node;
}
const area = (key, value, rows, max) => input(key, value, { tag: "textarea", rows, maxlength: max });
const line = (key, value, max, extra) => input(key, value, { type: "text", maxlength: max, ...extra });

function check(key, label, on, onchange) {
  const box = el("input", { type: "checkbox", checked: on, "data-k": key, id: `st-k-${key}`,
    onchange: (e) => onchange(e.target.checked) });
  return el("label", { class: "st-check" }, box, el("span", {}, label));
}

function details(key, summary, ...body) {
  const node = el("details", { class: "st-more", open: opened.has(key) },
    el("summary", { "data-k": key, onclick: () => (node.open ? opened.delete(key) : opened.add(key)) },
      summary), ...body);
  // "toggle" arrives a moment late: a redraw in between would lose the click
  // (so the click above records it at once), and a replaced node must not undo it.
  node.addEventListener("toggle", () => {
    if (node.isConnected) node.open ? opened.add(key) : opened.delete(key);
  });
  return node;
}

const card = (title, cls, ...body) => el("section", { class: `st-card ${cls || ""}` },
  title ? el("h3", {}, title) : null, ...body);
const btn = (label, onclick, cls, attrs) => el("button", { type: "button", class: cls || "st-btn", onclick,
  "data-k": `b-${label}`, ...attrs }, label);
const quiet = (text) => el("p", { class: "st-quiet-text" }, text);
const spacer = () => el("span", { class: "st-spacer" });

/* ---- photos ------------------------------------------------------------ */

function face(name, photo, personId, cls) {
  const box = el("span", { class: `st-face ${cls || ""}`, "aria-hidden": "true" }, first(name));
  if (photo) {
    S.picture(photo, personId).then((url) => {
      if (url) box.replaceChildren(el("img", { src: url, alt: "" }));
    });
  }
  return box;
}

/* ---- the story tree and check-ins -------------------------------------- */

const trees = new Map();
/** The drawing from story-tree.js, kept so a re-draw does not grow it again. Null without that file. */
function treeFor(key, tree, small) {
  if (!window.StoryTree || !tree) return null;
  const mark = JSON.stringify(tree);
  const had = trees.get(key);
  if (had && had.mark === mark) return had.node;
  const node = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  node.setAttribute("class", small ? "st-tree small" : "st-tree");
  node.setAttribute("role", "img");
  node.setAttribute("aria-label", `Story tree: ${tree.name}`);
  try {
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    window.StoryTree.draw(node, tree, { animate: !still, small });
  } catch (e) {
    console.error(e);
    return null;
  }
  trees.set(key, { mark, node });
  return node;
}

/** Where the story is, one question, one small step. The answer is saved as an ordinary note. */
async function checkIn(personId) {
  const res = await S.do({ do: "checkin", person: personId });
  if (!res.ok) return S.say(res);
  const answer = el("textarea", { rows: 4, maxlength: 4000, id: "st-checkin-answer" });
  const often = el("select", { id: "st-checkin-every" },
    (desk().every || []).map((e) => el("option", { value: e.id }, e.name)));
  often.value = res.checkin.every;
  often.addEventListener("change", async () => {
    S.say(await S.do({ do: "checkin", person: personId, every: often.value }));
    await S.refresh();
  });
  const finish = async (words) => {
    if (words) {
      const note = await S.do({ do: "note", person: personId, words, mine: true });
      if (!note.ok) return S.say(note);
    }
    const done = await S.do({ do: "checkin", person: personId, done: true });
    S.say(done.ok ? { ok: true, said: words ? "Saved as a note just for you." : "Noted." } : done);
    if (done.ok) S.closeDrawer();
    await S.refresh();
  };
  const tree = treeFor(`check-${personId}`, res.tree, false);
  const box = S.drawer("Check in", ...[tree, el("p", { class: "st-lead" }, res.said),
    el("h3", {}, res.question), S.box("Your answer, if you want to keep it", answer),
    el("div", { class: "st-row" },
      btn("Save as a note", () => (answer.value.trim() ? finish(answer.value)
        : S.toast("Type or say something first."))),
      btn("We talked about it", () => finish(""))),
    el("p", { class: "st-tip" }, el("strong", {}, "One small step: "), res.step),
    S.box("How often may Atlas ask?", often)].filter(Boolean));
  box.classList.add("checkin");
}

function garden(people) {
  return el("ul", { class: "st-garden" }, people.map((p) => {
    const tree = treeFor(`garden-${p.id}`, p.tree, true);
    return el("li", {}, el("button", { type: "button", class: "st-plot", "data-k": `g-${p.id}`,
      onclick: () => S.openPerson(p.id) }, tree || face(p.name, p.photo, p.id, "small"),
    el("strong", {}, p.name), p.tree ? el("span", { class: "st-stage" }, p.tree.name) : null,
    p.next ? el("span", { class: "st-quiet-text" }, p.next) : null,
    p.checkin && p.checkin.due ? el("span", { class: "st-due" }, "Ready for a check-in when you are.") : null));
  }));
}

/* ---- the rail and first run ------------------------------------------- */

/** The story tree choices, grouped. Empty for an older PC, and then nothing is asked. */
function treeChoices(d) {
  if (!d.tree_kinds || !d.fruit_trees || !d.leafy_trees) return [];
  return [...d.tree_kinds.filter((k) => k.id === "atlas"),
    { group: "Fruit tree", list: d.fruit_trees }, { group: "Leafy tree", list: d.leafy_trees }];
}

function addPersonForm(key) {
  const name = line(`${key}-name`, "", 60, { autocomplete: "off" });
  const kinds = treeChoices(desk());
  const tree = kinds.length ? input(`${key}-tree`, "atlas", {}, kinds) : null;
  const save_ = async () => {
    const res = await S.do({ do: "person_add", name: name.value, ...(tree ? { tree_kind: tree.value } : {}) });
    S.say(res);
    if (res.ok) {
      drafts.delete(`${key}-name`);
      drafts.delete(`${key}-tree`);
      opened.delete("add");
      await S.refresh();
      await S.openPerson(res.person);
    }
  };
  name.addEventListener("keydown", (e) => e.key === "Enter" && save_());
  return el("div", { class: "st-stack" }, S.box("Their name", name),
    tree ? S.box("Their story tree", tree) : null,
    btn("Add this person", save_, "st-btn st-primary"));
}

function drawRail() {
  const rail = $("st-people");
  const d = desk();
  if (d.state !== "ready") return redraw(rail);
  const people = state.family ? d.people.filter((p) => p.id === me()) : d.people;
  const list = el("ul", { class: "st-list" }, people.map((p) => {
    const sub = [p.called, p.relation].filter(Boolean).join(", ");
    return el("li", {}, el("button", { type: "button", class: "st-person-btn", "data-k": `p-${p.id}`,
      "aria-current": p.id === me() ? "true" : null, onclick: () => S.openPerson(p.id) },
    face(p.name, p.photo, p.id, "small"),
    el("span", { class: "st-person-words" }, el("strong", {}, p.name), sub ? el("span", {}, sub) : null,
      p.broken ? el("span", { class: "st-next" }, "Their notes file could not be read.") : null)));
  }));
  const add = state.family ? null : details("add", "Add a person", addPersonForm("rail"));
  const start = state.family ? null : details("start", "Start from recordings", startForm("rail"));
  redraw(rail, list, add, start, state.family || !d.folder ? null : el("p", { class: "st-folder" }, `Kept in: ${d.folder}`));
}

function drawSetup() {
  const box = $("st-setup");
  const d = desk();
  if (!state.desk) return;
  if (d.state === "ready" && me()) return redraw(box);
  if (d.state === "ready" && d.people.length) {
    return redraw(box, el("div", { class: "st-gardenwrap" }, el("h2", {}, "Your family's story garden"),
      quiet("One tree for each person. It grows as their story does. Pick one to work on it."),
      garden(d.people)));
  }
  const intro = [el("h2", {}, "Record and write family stories"),
    el("p", { class: "st-lead" }, d.intro)];
  if (d.state === "no_folder") {
    return redraw(box, card("", "st-welcome", ...intro, el("p", {}, d.said),
      btn("I've added a folder, look again", () => S.refresh(), "st-btn st-primary")));
  }
  if (d.state === "choose") {
    const pick = input("folder", "0", {}, d.choices.map((c, i) => ({ id: String(i), name: c })));
    return redraw(box, card("", "st-welcome", ...intro,
      S.box(`${d.said} Atlas makes a folder called "Family stories" inside it.`, pick),
      btn("Use this folder", async () => {
        const res = await S.do({ do: "setup", folder: Number(pick.value) });
        S.say(res);
        if (res.ok) await S.refresh();
      }, "st-btn st-primary")));
  }
  return redraw(box, card("", "st-welcome", ...intro, addPersonForm("first"),
    details("start", "Or start from recordings", startForm("first"))));
}

/* ---- starting from recordings ----------------------------------------- */

/** Name, consent and the sound files. Atlas makes the page, saves the recordings and asks to
 *  type them up (one card). What it cannot know it asks afterwards, under "Atlas needs to know". */
/** Kept between re-draws, or the chosen files would be lost. One per place on screen. */
const startForms = new Map();
function startForm(where) {
  if (!startForms.has(where)) startForms.set(where, buildStartForm(where));
  return startForms.get(where);
}

function buildStartForm(where) {
  const name = line(`${where}-start-name`, "", 60, { autocomplete: "off" });
  const consent = input(`${where}-start-consent`, "unasked", {}, [{ id: "unasked", name: "Not asked yet" },
    { id: "yes", name: "Yes, they are happy to be recorded" }, { id: "no", name: "No" }]);
  const files = el("input", { type: "file", multiple: true, accept: "audio/*,video/*",
    "data-k": `${where}-start-files`, id: `st-k-${where}-start-files` });
  const note = el("p", { class: "st-quiet-text", role: "status" });
  const go = btn("Start from these", async () => {
    const chosen = [...files.files];
    if (!chosen.length) return S.toast("Choose at least one recording.");
    go.disabled = true;
    note.textContent = "Starting. This can take half a minute…";
    const res = await S.do({ do: "person_add", name: name.value, consent: consent.value });
    if (!res.ok) {
      go.disabled = false;
      return S.say(res);
    }
    let failed = null;
    for (const [n, file] of chosen.entries()) {
      note.textContent = `Saving recording ${n + 1} of ${chosen.length}…`;
      const got = await S.upload(file, { person: res.person });
      if (!got.ok) failed = got;
    }
    note.textContent = "Asking to type it up…";
    S.say(failed || (await S.do({ do: "make", person: res.person, what: "transcribe" })));
    drafts.delete(`${where}-start-name`);
    opened.delete("start");
    startForms.delete(where);
    await S.refresh();
    await S.openPerson(res.person);
  }, "st-btn st-primary");
  return el("div", { class: "st-stack" }, S.box("Whose story is it?", name),
    S.box("Are they happy to be recorded?", consent), S.box("Their recordings", files), go, note);
}

/** What Atlas asks instead of guessing. Each answer goes through the ordinary verb. */
function unsureCard(p) {
  const asks = (p.unsure || []).slice(0, 4);
  if (state.family || !asks.length) return null;
  const skip = (q) => btn("Not sure", () => act({ do: "skip_question", id: q.id }), "st-btn",
    { "data-k": `skip-${q.id}` });
  const typed = (q, max, save_) => {
    const box = line(`ask-${q.id}`, "", max, { autocomplete: "off" });
    const send_ = () => box.value.trim() && save_(box.value.trim());
    box.addEventListener("keydown", (e) => e.key === "Enter" && send_());
    return el("div", { class: "st-row" }, box, btn("Save", send_, "st-btn", { "data-k": `save-${q.id}` }), skip(q));
  };
  const answer = (q) => {
    const pick = (label, body) => btn(label, () => act(body), "st-btn", { "data-k": `pick-${q.id}-${label}` });
    if (q.kind === "consent") {
      return el("div", { class: "st-row" }, pick("Yes", { do: "person_set", consent: "yes" }),
        pick("No", { do: "person_set", consent: "no" }), skip(q));
    }
    if (q.kind === "transcribe") {
      return el("div", { class: "st-row" }, pick("Type them up", { do: "make", what: "transcribe" }), skip(q));
    }
    if (q.kind === "goal") {
      return el("div", { class: "st-row" }, (desk().goals || []).filter((g) => g.id !== "unsure")
        .map((g) => pick(g.name, { do: "profile", goal: g.id })), skip(q));
    }
    if (q.kind === "speaker") {
      const name_ = (words) => act({ do: "make", what: "names", rec: q.rec, words: `${q.speaker} = ${words}` },
        () => drafts.delete(`ask-${q.id}`));
      return el("div", { class: "st-stack" },
        q.sample ? el("p", { class: "st-quiet-text" }, `At ${clock(q.at)} they said: “${q.sample}”`) : null,
        el("div", { class: "st-row" }, (q.choices || []).map((c) => pick(`It's ${c}`,
          { do: "make", what: "names", rec: q.rec, words: `${q.speaker} = ${c}` }))),
        typed(q, 60, name_));
    }
    const key = q.kind === "born" ? "born" : "relation";
    return typed(q, key === "born" ? 40 : 60, (words) => act({ do: "profile", [key]: words },
      () => drafts.delete(`ask-${q.id}`)));
  };
  return card("Atlas needs to know", "",
    quiet("Atlas asks instead of guessing. Answer what you can."),
    asks.map((q) => el("div", { class: "st-stack" }, el("p", {}, el("strong", {}, q.question)), answer(q))));
}

/* ---- Profile ----------------------------------------------------------- */

const save = (body, keys) => act(body, () => keys.forEach((k) => drafts.delete(k)));

function header(p) {
  const pr = p.profile;
  const facts = [pr.called && pr.called !== p.name ? `Called ${pr.called}` : "", pr.relation,
    pr.born ? `Born ${pr.born}` : "", pr.place].filter(Boolean).join(" · ");
  const about = pr.about || (state.family ? "" : "Add a few lines about who they are, under \"Change these details\".");
  return el("div", { class: "st-hero" },
    face(p.name, pr.photo, p.id, "big"),
    el("div", { class: "st-hero-words" }, el("h2", {}, p.name),
      facts ? el("p", { class: "st-hero-line" }, facts) : null,
      about ? el("p", { class: "st-hero-about" }, about) : null,
      state.family ? null : el("div", { class: "st-row" },
        btn("Check in", () => checkIn(p.id), "st-btn", { "data-k": "checkin" }),
        p.checkin && p.checkin.due ? el("span", { class: "st-due" }, "It has been a while. A check-in is ready.")
          : null)),
    p.tree ? el("figure", { class: "st-grow" }, treeFor(`hero-${p.id}`, p.tree, false),
      el("figcaption", {}, el("strong", {}, p.tree.name), el("span", {}, p.tree.say),
        p.tree.next ? el("span", { class: "st-quiet-text" }, `The tree grows when: ${p.tree.next}`) : null)) : null);
}

function editForm(p) {
  const pr = p.profile;
  const field = (k, label, max) => S.box(label, line(`about-${k}`, pr[k], max));
  const photo = input("about-photo", pr.photo, {}, [{ id: "", name: "No photo" },
    ...p.files.filter((f) => f.picture).map((f) => ({ id: f.id, name: f.name }))]);
  const keys = ["called", "relation", "born", "place", "about", "photo"];
  const newName = line("rename", p.name, 60);
  const rename = btn("Change their name", async () => {
    if (!(await S.settled())) return;                 // unsaved writing goes to the old folder first
    const res = await S.do({ do: "person_rename", person: p.id, name: newName.value });
    S.say(res);
    if (!res.ok) return;
    drafts.delete("rename");
    await S.refresh();
    if (res.person) await S.openPerson(res.person, "profile");
  });
  return details("edit", "Change these details",
    el("div", { class: "st-form" }, field("called", "What you call them", 60),
      field("relation", "Who they are to you", 60),
      field("born", "Born (year or date)", 40), field("place", "Where they are from", 120),
      S.box("About them, in your words", area("about-about", pr.about, 4, 1500)),
      S.box("Photo at the top (add photos under Files)", photo),
      btn("Save details", () => {
        const body = { do: "profile" };
        for (const k of keys) body[k] = $(`st-k-about-${k}`).value;
        save(body, keys.map((k) => `about-${k}`));
      }, "st-btn st-primary"),
      S.box("Their name (also the name of their folder)", newName), rename));
}

function goalCard(p) {
  return card("What they want at the end", "", el("div", { class: "st-choices", role: "radiogroup",
    "aria-label": "What they want at the end" }, (desk().goals || []).map((g) =>
    el("label", { class: "st-choice" }, el("input", { type: "radio", name: "st-goal", value: g.id,
      checked: p.goal === g.id, "data-k": `goal-${g.id}`, onchange: () => act({ do: "profile", goal: g.id }) }),
    el("span", {}, el("strong", {}, g.name), el("span", {}, g.about))))));
}

function settingsCard(p) {
  const d = desk();
  const pick = (key, label, list, value) => {
    drafts.delete(`set-${key}`);
    const node = input(`set-${key}`, value, {}, list);
    node.addEventListener("change", () => {
      drafts.delete(`set-${key}`);
      act({ do: "person_set", [key]: node.value });
    });
    return S.box(label, node);
  };
  const tip = (named(d.forms, p.form) || {}).tip;
  return card("Before you record", "",
    pick("consent", "Being recorded", d.consents, p.consent),
    p.consent_on && p.consent !== "unasked" ? quiet(`Set on ${when(p.consent_on)}.`) : null,
    pick("share", "Who may see the stories", d.shares, p.share),
    pick("form", "What shape the story takes", d.forms, p.form),
    treeChoices(d).length ? pick("tree_kind", "Story tree", treeChoices(d), (p.tree && p.tree.picked) || "atlas") : null,
    tip ? el("p", { class: "st-tip" }, tip) : null);
}

function progressCard(p) {
  const g = p.progress;
  const n = (num, label) => el("div", { class: "st-count" }, el("strong", {}, String(num)),
    el("span", {}, num === 1 ? label.replace(/^(minute|recording|transcript|page|word|sitting)s/, "$1") : label));
  return card("What is here so far", "",
    el("div", { class: "st-counts" }, n(g.recorded_minutes, "minutes recorded"), n(g.recordings, "recordings"),
      n(g.transcripts, "transcripts"), n(g.pages, "pages"), n(g.words, "words"), n(g.agreed, "pages agreed"),
      state.family ? null : n(g.sittings, "sittings")),
    quiet("Cards on the board: " + (desk().columns || [])
      .map((c) => `${g.board[c.id] || 0} ${c.name.toLowerCase()}`).join(", ") + "."));
}

function jump(rec, at) {
  state.jump = { rec, at };
  S.showTab("listen");
  S.emit("jump", state.jump);
}

function noticedCard(p) {
  const d = desk();
  const rows = p.noticed.filter((r) => !state.family || !r.wait);
  const groups = (d.noticed_kinds || []).map((k) => [k, rows.filter((r) => r.kind === k.id)])
    .filter((g) => g[1].length);
  const quote = (r) => el("li", { class: `st-quote${r.wait ? " waiting" : ""}` },
    el("blockquote", {}, `“${r.quote}”`),
    el("div", { class: "st-row" },
      btn(`Hear it at ${clock(r.at)}`, () => jump(r.rec, r.at), "st-btn st-link",
        { "aria-label": `Hear "${r.quote}" at ${clock(r.at)} in the recording` }),
      r.who ? el("span", { class: "st-quiet-text" }, r.who) : null,
      spacer(),
      r.wait ? el("span", { class: "st-badge" }, "Waiting for your yes") : null,
      r.wait ? btn("Keep", () => act({ do: "notice", keep: r.id })) : null,
      S.confirmButton("Remove", "Remove for good?", () => act({ do: "notice", remove: r.id }))));
  return card("Picked up along the way", "wide",
    quiet("Pieces of what they said, in their own words. Atlas does not guess about them."),
    state.family ? null : check("notice-on", `Keep picking things up from ${who()}'s recordings`, p.notice,
      (on) => act({ do: "profile", notice: on })),
    groups.length ? el("div", { class: "st-groups" }, groups.map(([k, list]) =>
      el("div", { class: "st-group" }, el("h4", {}, k.name), el("ul", {}, list.map(quote)))))
      : quiet("Nothing yet. It fills as recordings get transcripts and this profile is open."));
}

function careCard(p) {
  const d = desk();
  const kind = input("care-kind", "avoid", {}, d.care_kinds);
  const words = line("care-words", "", 300, { placeholder: "For example: the divorce" });
  const about = el("p", { class: "st-quiet-text" }, (named(d.care_kinds, kind.value) || {}).about || "");
  kind.addEventListener("change", () => (about.textContent = (named(d.care_kinds, kind.value) || {}).about || ""));
  return card("Go gently", "st-care", quiet(d.care_said),
    el("ul", { class: "st-lines" }, p.care.map((c) => el("li", {},
      el("div", { class: "st-row" },
        el("span", {}, el("strong", {}, (named(d.care_kinds, c.kind) || {}).name || c.kind), ": ", c.words),
        spacer(), S.confirmButton("Remove", "Remove it?", () => act({ do: "care", remove: c.id })))))),
    S.box("Kind of note", kind), about, S.box("A few words", words),
    btn("Add this note", () => save({ do: "care", kind: kind.value, words: words.value }, ["care-words"])));
}

function notesCard(p) {
  const rows = p.notes.filter((n) => !state.family || !n.mine);
  const words = area("note-new", "", 3, 4000);
  const mine = el("input", { type: "checkbox", id: "st-k-note-mine", "data-k": "note-mine",
    checked: drafts.get("note-mine") === true, onchange: (e) => drafts.set("note-mine", e.target.checked) });
  return card("Notes", "", S.box("A new note", words),
    state.family ? null : el("label", { class: "st-check" }, mine,
      el("span", {}, "Just for me (hidden while family is here)")),
    btn("Save note", () => save({ do: "note", words: words.value, mine: !state.family && mine.checked },
      ["note-new", "note-mine"])),
    el("ul", { class: "st-lines" }, rows.map((n) => el("li", { class: "st-note" },
      el("p", {}, n.words),
      el("div", { class: "st-row" }, el("span", { class: "st-quiet-text" }, when(n.on)),
        n.mine ? el("span", { class: "st-badge" }, "Just for me") : null, spacer(),
        S.confirmButton("Remove", "Remove this note?", () => act({ do: "note", remove: n.id })))))));
}

async function addFiles(list) {
  const id = me();
  for (const file of list) {
    S.toast(`Saving ${file.name}…`);
    S.say(await S.upload(file, { into: "files", person: id }));
  }
  await S.refresh();
}

/* ---- typing out a handwritten page ------------------------------------ */

/** The photo, and under it the words the PC read from it, for correcting. The PC does the
 *  reading in the background, so this asks again every few seconds until it is done. */
function typedPanel(f) {
  const id = me();
  const photo = el("div", { class: "st-typed-photo" }, "Fetching the picture…");
  const status = el("p", { class: "st-quiet-text", role: "status" });
  const rest = el("div", { class: "st-stack" });
  const panel = el("div", { class: "st-typed" }, photo, status, rest);
  S.drawer("Type out this page", quiet(f.name), panel);
  S.picture(f.id, id).then((url) => url && photo.replaceChildren(el("img", { src: url, alt: f.about || f.name })));
  let waited = false;

  const start = async () => {
    const res = await S.do({ do: "type_start", person: id, file: f.id });
    status.textContent = res.said;
    if (res.ok) look();
  };

  async function look() {
    if (!panel.isConnected) return;
    const got = await S.get({ what: "typed", person: id, file: f.id });
    if (!panel.isConnected) return;
    status.textContent = got.said || "";
    if (!got.ok) return;
    if (got.state === "reading") {
      waited = true;
      rest.replaceChildren();
      setTimeout(look, 3000);
      return;
    }
    if (waited) {
      waited = false;
      S.refresh();
    }
    if (got.state !== "done" && !got.text) {
      rest.replaceChildren(btn("Type it out", start));
      return;
    }
    let was = got.sha;
    const words = el("textarea", { rows: 16, maxlength: 400000, "aria-label": "The typed words",
      id: "st-typed-words" });
    words.value = got.text;
    const left = el("p", { class: "st-quiet-text" });
    const count = (n) => (left.textContent = n ? `${n} place${n === 1 ? "" : "s"} marked to check.`
      : "No marks left.");
    count(Number(got.marks) || 0);
    const keep = async () => {
      const res = await S.do({ do: "typed_save", person: id, file: f.id, text: words.value, was });
      S.say(res);
      if (res.ok) {
        was = res.sha;
        count(Number(res.marks) || 0);
      }
    };
    rest.replaceChildren(left, words, el("div", { class: "st-row" }, btn("Save corrections", keep),
      S.confirmButton("Read it again", "Make a new copy?", start)),
    quiet("Reading it again makes a new text file. The one you corrected is kept."));
  }

  status.textContent = "";
  look();
}

function fileTile(f) {
  const frame = el("div", { class: "st-thumb" }, f.picture ? "Photo" : f.name.split(".").pop().toUpperCase());
  if (f.picture) {
    S.picture(f.id).then((url) => url && frame.replaceChildren(el("img", { src: url, alt: f.about || f.name })));
  }
  const about = line(`file-${f.id}`, f.about, 500, { "aria-label": `About ${f.name}`, placeholder: "What is it?" });
  return el("li", { class: "st-file" }, frame, el("strong", {}, f.name),
    el("div", { class: "st-field-row" }, about, S.talkButton(about)),
    f.picture ? btn(f.typed ? "Typed words" : "Type out this page", () => typedPanel(f), "st-btn",
      { "data-k": `typed-${f.id}`, "aria-label": `${f.typed ? "Typed words from" : "Type out"} ${f.name}` })
      : null,
    el("div", { class: "st-row" },
      btn("Save words", () => save({ do: "file_set", file: f.id, about: about.value }, [`file-${f.id}`]), "st-btn",
        { "aria-label": `Save the words for ${f.name}` }),
      S.confirmButton("Put aside", "Move it aside?", () => act({ do: "file_set", file: f.id, aside: true }))));
}

function filesCard(p) {
  const pickFile = el("input", { type: "file", multiple: true, id: "st-file-pick", class: "st-file-pick",
    "data-k": "file-pick", accept: ".jpg,.jpeg,.png,.webp,.gif,.heic,.pdf,.docx,.txt,.md,.rtf,.odt",
    onchange: (e) => addFiles([...e.target.files]) });
  const drop = el("div", { class: "st-drop" }, el("span", {}, "Drop photos or papers here, or"), pickFile,
    el("label", { for: "st-file-pick", class: "st-btn" }, "Choose files"));
  drop.addEventListener("dragover", (e) => {
    e.preventDefault();
    drop.classList.add("over");
  });
  drop.addEventListener("dragleave", () => drop.classList.remove("over"));
  drop.addEventListener("drop", (e) => {
    e.preventDefault();
    drop.classList.remove("over");
    addFiles([...e.dataTransfer.files]);
  });
  return card("Files and photos", "wide", drop, el("ul", { class: "st-grid" }, p.files.map(fileTile)));
}

function yearsCard(p) {
  const years = (p.years && p.years.years) || [];
  const gaps = (p.years && p.years.gaps) || [];
  if (!years.length) return card("Years they talk about", "", quiet("No years found in the transcripts yet."));
  const items = [...years.map((y) => ({ from: y, node: el("li", {}, el("strong", {}, String(y)),
    el("span", {}, "talked about")) })),
  ...gaps.map(([a, b]) => ({ from: a + 0.5, node: el("li", { class: "gap" },
    el("strong", {}, `${a} to ${b}`), el("span", {}, "Nothing said yet. You could ask about it.")) }))];
  items.sort((x, y) => x.from - y.from);
  return card("Years they talk about", "", el("ol", { class: "st-years" }, items.map((i) => i.node)));
}

function sittingCard(p) {
  const d = desk();
  const words = area("sit-words", "", 2, 1000);
  return card("How did the sitting go?", "", S.box("A few words, if you like", words),
    el("div", { class: "st-row" }, d.went.map((w) => btn(w.name,
      () => save({ do: "sitting", went: w.id, words: words.value }, ["sit-words"])))),
    el("ul", { class: "st-lines" }, p.sittings.slice(0, 5).map((s) => el("li", {},
      el("strong", {}, when(s.on)), ` · ${(named(d.went, s.went) || {}).name || s.went}. ${s.words}`))));
}

function drawProfile() {
  const p = person();
  const box = $("st-profile");
  if (!p) return redraw(box, me() ? quiet("Opening…") : null);
  redraw(box, header(p),
    !state.family && p.next ? el("p", { class: "st-nextstep" }, el("strong", {}, "Next: "), p.next) : null,
    unsureCard(p),
    el("div", { class: "st-cols" },
      noticedCard(p),
      // Three stacks, so a short card is not stretched to the height of a tall neighbour.
      el("div", { class: "st-stack-col" }, goalCard(p),
        card("About them", "", state.family ? quiet("Details can be changed when family has gone.") : editForm(p)),
        settingsCard(p)),
      el("div", { class: "st-stack-col" }, progressCard(p), state.family ? null : careCard(p),
        state.family ? null : sittingCard(p)),
      el("div", { class: "st-stack-col" }, notesCard(p), yearsCard(p)),
      filesCard(p)));
}

/* ---- Board ------------------------------------------------------------- */

const boardText = (c) => c.text || "(photo card)";
const move = (c, col, before) => act({ do: "card", id: c.id, col, ...(before ? { before } : {}) });

function arrow(key, label, text, go, disabled) {
  return el("button", { type: "button", class: "st-arrow", "aria-label": label, title: label, disabled,
    "data-k": `${label}-${key}`, onclick: go }, text);
}

function boardCard(c, cards) {
  const d = desk();
  const p = person();
  const columns = d.columns;
  const at = columns.findIndex((x) => x.id === c.col);
  const same = cards.filter((x) => x.col === c.col);
  const pos = same.findIndex((x) => x.id === c.id);
  const file = c.file && named(p.files, c.file);
  const image = file && file.picture ? el("div", { class: "st-thumb" }, "Photo") : null;
  if (image) S.picture(c.file).then((url) => url && image.replaceChildren(el("img", { src: url, alt: file.name })));
  const select = el("input", { type: "checkbox", checked: picked.has(c.id), "data-k": `pick-${c.id}`,
    onchange: (e) => {
      if (e.target.checked) picked.add(c.id);
      else picked.delete(c.id);
      drawBoard();
    } });
  const li = el("li", { class: `st-board-card${picked.has(c.id) ? " picked" : ""}`,
    draggable: "true", "data-id": c.id },
    image,
    el("p", { class: "st-card-text" }, boardText(c)),
    el("p", { class: "st-card-meta" },
      el("span", { class: `st-by ${c.by}` }, c.by === "them" ? "Their idea" : c.by === "atlas" ? "Atlas's question" : "My idea"),
      el("span", { class: "st-tag" }, (named(d.tags, c.tag) || {}).name)),
    el("div", { class: "st-row st-card-tools" }, el("label", { class: "st-check" }, select, el("span", {}, "Choose")),
      spacer(),
      el("span", { class: "st-arrows" }, arrow(c.id, "Move left", "←", () => move(c, columns[at - 1].id), at <= 0),
      arrow(c.id, "Move right", "→", () => move(c, columns[at + 1].id), at >= columns.length - 1),
      arrow(c.id, "Move up", "↑", () => move(c, c.col, same[pos - 1].id), pos <= 0),
      arrow(c.id, "Move down", "↓", () => move(c, c.col, same[pos + 2] && same[pos + 2].id), pos >= same.length - 1))),
    details(`card-${c.id}`, "Change", cardEditor(c)));
  li.addEventListener("dragstart", (e) => {
    e.dataTransfer.setData("text/st-card", c.id);
    e.dataTransfer.effectAllowed = "move";
  });
  li.addEventListener("dragover", (e) => e.preventDefault());
  li.addEventListener("drop", (e) => {
    const id = e.dataTransfer.getData("text/st-card");
    if (!id) return;
    e.preventDefault();
    e.stopPropagation();
    if (id !== c.id) move({ id }, c.col, c.id);
  });
  return li;
}

const BY = [{ id: "them", name: "Their idea" }, { id: "me", name: "My idea" },
  { id: "atlas", name: "Atlas's question" }];

function cardEditor(c) {
  const d = desk();
  const text = area(`ct-${c.id}`, c.text, 3, 600);
  const col = input(`cc-${c.id}`, c.col, {}, d.columns);
  const tag = input(`cg-${c.id}`, c.tag, {}, d.tags);
  const by = input(`cb-${c.id}`, c.by, {}, BY);
  return el("div", { class: "st-stack" }, S.box("Words", text), S.box("Column", col), S.box("About", tag),
    S.box("Whose idea", by),
    el("div", { class: "st-row" },
      btn("Save", () => save({ do: "card", id: c.id, text: text.value, col: col.value, tag: tag.value, by: by.value },
        [`ct-${c.id}`, `cc-${c.id}`, `cg-${c.id}`, `cb-${c.id}`]), "st-btn st-primary"),
      S.confirmButton("Remove", "Remove this card?", () => act({ do: "card", remove: c.id }))));
}

function addCardForm() {
  const text = line("new-card", "", 600);
  const tag = input("new-tag", "moment", {}, desk().tags);
  const by = input("new-by", "them", {}, BY);
  const photos = person().files.filter((f) => f.picture);
  const file = photos.length ? input("new-file", "", {}, [{ id: "", name: "No photo" },
    ...photos.map((f) => ({ id: f.id, name: f.name }))]) : null;
  const add = () => save({ do: "card", text: text.value, tag: tag.value, by: by.value, col: "idea",
    ...(file && file.value ? { file: file.value } : {}) }, ["new-card", "new-file"]);
  text.addEventListener("keydown", (e) => e.key === "Enter" && add());
  return el("div", { class: "st-addcard" }, S.box("A new idea, a few words", text), S.box("About", tag),
    S.box("Whose idea", by), file ? S.box("Photo", file) : null, btn("Add card", add, "st-btn st-primary"));
}

async function think() {
  const id = me();
  S.toast("Thinking about the cards…");
  const res = await S.do({ do: "spark", person: id, cards: [...picked] });
  if (id !== me()) return;
  if (!res.ok) return S.say(res);
  boardNote = res;
  drawBoard();
  S.toast("Here is what to think about.");
}

function thinkPanel(cards) {
  const r = boardNote;
  if (!r) return null;
  const short = (id) => (named(cards, id) ? boardText(named(cards, id)) : "a card");
  return el("section", { class: "st-card st-think", "aria-label": "Think with me" },
    el("div", { class: "st-row" }, el("h3", {}, "Think with me"), spacer(),
      btn("Close", () => {
        boardNote = null;
        drawBoard();
      }, "st-btn st-quiet")),
    r.help ? el("p", { class: "st-help" }, r.help) : null,
    r.said ? quiet(r.said) : null,
    r.questions.length ? el("ul", { class: "st-qs" }, r.questions.map((q) => el("li", {},
      btn(q, () => act({ do: "card", text: q, col: "ask", tag: "question", by: "atlas" }), "st-btn st-q",
        { "aria-label": `Add under To ask: ${q}` })))) : null,
    r.together.length ? el("div", {}, el("h4", {}, "May belong in one story"),
      el("ul", { class: "st-lines" }, r.together.map((t) => el("li", {},
        t.cards.map(short).join(" + "), t.why ? `: ${t.why}` : "")))) : null,
    r.angle ? el("p", { class: "st-tip" }, el("strong", {}, `One shape to try: ${r.angle.name}. `), r.angle.about,
      r.angle.why ? ` ${r.angle.why}` : "") : null);
}

function guide() {
  S.drawer("How to talk about it", ...desk().guide.map((g) => el("section", {}, el("h3", {}, g.title),
    el("ul", {}, g.lines.map((l) => el("li", {}, l))))));
}

async function planSitting() {
  const id = me();
  const out = el("div", { class: "st-plan" });
  const run = async (minutes) => {
    const res = await S.do({ do: "plan", person: id, minutes });
    if (!res.ok) return S.say(res);
    out.replaceChildren(el("p", { class: "st-lead" }, res.said), ...res.steps.map((s) => el("section", {},
      el("h3", {}, s.title), el("ul", {}, s.lines.map((l) => el("li", {}, l))))));
  };
  const large = btn("Large print", () => {
    large.setAttribute("aria-pressed", String(out.classList.toggle("large")));
  }, "st-btn", { "aria-pressed": "false" });
  S.drawer("Plan a sitting", el("div", { class: "st-row st-noprint" },
    btn("20 minutes", () => run(20)), btn("45 minutes", () => run(45)), large,
    btn("Print", () => window.print())), out).classList.add("plan");
  await run(20);
}

function askAbout() {
  const id = me();
  const topic = el("textarea", { rows: 2, maxlength: 300, id: "st-topic" });
  const tender = el("input", { type: "checkbox", id: "st-tender" });
  const out = el("div", { class: "st-answer", "aria-live": "polite" });
  const section = (title, lines) => (lines.length ? el("section", {}, el("h3", {}, title),
    el("ul", {}, lines.map((q) => el("li", {}, el("span", {}, q), " ",
      btn("Add to To ask", () => act({ do: "card", text: q, col: "ask", tag: "question", by: "atlas" }),
        "st-btn st-quiet", { "aria-label": `Add to To ask: ${q}` }))))) : null);
  const go = btn("Help me ask", async () => {
    out.replaceChildren(quiet("Thinking of gentle ways in…"));
    const res = await S.do({ do: "prepare", person: id, topic: topic.value, tender: tender.checked });
    if (!res.ok) return out.replaceChildren(el("p", { class: "st-bad" }, res.said));
    if (res.help) return out.replaceChildren(el("p", { class: "st-help", role: "alert" }, res.help));
    out.replaceChildren(...[res.said ? el("p", { class: "st-lead" }, res.said) : null,
      res.first ? el("p", { class: "st-tip" }, el("strong", {}, "Say first: "), res.first) : null,
      section("Easy ways in", res.easy), section("A little deeper", res.deeper),
      res.way_out ? el("p", { class: "st-tip" }, el("strong", {}, "A way out: "), res.way_out) : null].filter(Boolean));
  }, "st-btn st-primary");
  S.drawer("How do I bring this up?", S.box("What would you like to ask about?", topic),
    el("label", { class: "st-check" }, tender, el("span", {}, "This one may be tender")), go, out);
  topic.focus();
}

function drawBoard() {
  const p = person();
  const box = $("st-board");
  if (!p) return redraw(box);
  const d = desk();
  const cards = p.board;
  for (const id of [...picked]) if (!named(cards, id)) picked.delete(id);
  const cols = d.columns.map((c) => {
    const mine = cards.filter((x) => x.col === c.id);
    const list = el("ul", { class: "st-col-list" }, mine.map((x) => boardCard(x, cards)));
    const col = el("section", { class: "st-col", "aria-label": `${c.name}, ${mine.length} cards` },
      el("h3", {}, c.name, el("span", { class: "st-num" }, String(mine.length))), list);
    col.addEventListener("dragover", (e) => {
      e.preventDefault();
      col.classList.add("over");
    });
    col.addEventListener("dragleave", () => col.classList.remove("over"));
    col.addEventListener("drop", (e) => {
      col.classList.remove("over");
      const id = e.dataTransfer.getData("text/st-card");
      if (!id) return;
      e.preventDefault();
      move({ id }, c.id);
    });
    return col;
  });
  redraw(box,
    el("div", { class: "st-toolbar" },
      btn(picked.size ? `Think with me (${picked.size} chosen)` : "Think with me", think, "st-btn st-primary",
        { "data-k": "think" }),
      state.family ? null : btn("Plan a sitting", planSitting),
      state.family ? null : btn("How do I bring this up?", askAbout),
      btn("Guide: talking about it", guide),
      picked.size ? btn("Clear choices", () => {
        picked.clear();
        drawBoard();
      }, "st-btn st-quiet") : null),
    addCardForm(), thinkPanel(cards), el("div", { class: "st-board-cols" }, cols));
}

/* ---- Finish ------------------------------------------------------------ */

async function runCheck() {
  const id = me();
  const res = await S.do({ do: "final_check", person: id });
  if (id !== me()) return;
  if (!res.ok) {
    checked = null;
    S.say(res);
  } else checked = res;
  drawFinish();
}

function openPage(pageId) {
  state.pageWanted = pageId;
  S.showTab("write");
  S.emit("openpage", pageId);
}

async function order(ids) {
  const res = await act({ do: "page_order", pages: ids });
  if (res.ok && !state.family) await runCheck();
}

function pageList(p) {
  const ids = p.pages.map((x) => x.id);
  const shift = (i, by) => {
    const next = ids.slice();
    [next[i], next[i + by]] = [next[i + by], next[i]];
    order(next);
  };
  const states = desk().page_states;
  return el("ol", { class: "st-pages" }, p.pages.map((pg, i) => {
    const li = el("li", { draggable: "true" },
      el("span", { class: "st-page-title" }, el("strong", {}, pg.title),
        el("span", { class: "st-quiet-text" }, `${pg.words} words · ${(named(states, pg.state) || {}).name}`
          + (pg.changed_since ? " (changed since)" : ""))),
      arrow(pg.id, `Move ${pg.title} up`, "↑", () => shift(i, -1), i === 0),
      arrow(pg.id, `Move ${pg.title} down`, "↓", () => shift(i, 1), i === ids.length - 1),
      btn("Open", () => openPage(pg.id), "st-btn", { "aria-label": `Open ${pg.title}`, "data-k": `open-${pg.id}` }));
    li.addEventListener("dragstart", (e) => e.dataTransfer.setData("text/st-page", pg.id));
    li.addEventListener("dragover", (e) => e.preventDefault());
    li.addEventListener("drop", (e) => {
      const from = e.dataTransfer.getData("text/st-page");
      if (!from || from === pg.id) return;
      e.preventDefault();
      const next = ids.filter((x) => x !== from);
      next.splice(ids.indexOf(pg.id), 0, from);
      order(next);
    });
    return li;
  }));
}

function checklist() {
  if (state.family) return quiet("The last check shows your private notes, so it is hidden while family is here.");
  if (!checked) return quiet("Press the button above to run the check.");
  return el("div", {}, el("p", { class: "st-lead" }, checked.said),
    el("ul", { class: "st-checks" }, checked.rows.map((r, i) => el("li",
      { class: r.ok ? "ok" : r.must ? "bad" : "warn" },
      el("span", { class: "st-mark", "aria-hidden": "true" }, r.ok ? "✓" : "!"),
      el("div", {}, el("p", {},
        el("span", { class: "st-sr" }, r.ok ? "Done: " : r.must ? "Needed: " : "Worth a look: "),
        r.say), r.do ? el("p", { class: "st-quiet-text" }, r.do) : null),
      r.page && !r.ok ? btn("Go to the page", () => openPage(r.page), "st-btn",
        { "aria-label": `Go to the page: ${r.say}`, "data-k": `go-${i}` }) : null))));
}

function drawFinish() {
  const p = person();
  const box = $("st-finish");
  if (!p) return redraw(box);
  const goal = named(desk().goals, p.goal) || {};
  const ready = !state.family && !!checked && checked.ready;
  const title = line("finish-title", `${p.name} - stories`, 80);
  redraw(box,
    el("div", { class: "st-cols" },
      el("div", { class: "st-stack-col" },
        card("What they want at the end", "", el("p", { class: "st-lead" }, goal.name || "Not sure yet"),
          quiet(goal.about || ""), btn("Change it on the Profile", () => S.showTab("profile"))),
        card("The pages, in order", "", p.pages.length ? pageList(p)
          : quiet("No pages yet. Write one first, on the Write tab."),
        p.pages.length ? quiet("Drag, or use the arrows. The files keep their names.") : null)),
      el("div", { class: "st-stack-col st-span2" },
        card("The last check", "", btn("Run the last check", runCheck, "st-btn", { disabled: state.family }),
          checklist()),
        card("Make the copy", "", S.box("Title", title),
          el("div", { class: "st-row" },
            btn("See it as a book", () => window.StoriesBook && window.StoriesBook.open(), "st-btn",
              { disabled: !p.pages.length }),
            btn("Draft Word file", () => act({ do: "export", title: title.value }), "st-btn",
              { disabled: !p.pages.length }),
            btn("Finish: make the final copy", () => act({ do: "finish", title: title.value }, () => {
              checked = null;
            }), "st-btn st-primary", { disabled: !ready })),
          quiet(ready ? "The person's own yes is what makes it finished. Atlas only checked."
            : "Finish opens when the check has nothing left that is needed. A draft can be made any time.")))),
    // The two later jobs are folded, so the page is not four jobs long.
    window.StoriesCover ? details("cover", "Then: the book cover", window.StoriesCover.node()) : null,
    window.StoriesPrint ? details("print", "Then: print family copies", window.StoriesPrint.node()) : null);
}

/* ---- picking things up, and waiting on a card ------------------------- */

let noticeRun = 0;
let noticing = "";
async function noticeLoop() {
  const id = me();
  if (!id || noticing === id) return;
  const run = ++noticeRun;
  noticing = id;
  while (run === noticeRun && id === me() && state.tab === "profile") {
    const p = person();
    if (!p || p.notice === false || !p.progress.transcripts || document.hidden) break;
    const res = await S.do({ do: "notice", person: id });
    if (run !== noticeRun) return;
    if (res.ok && res.added) await S.reload();
    if (!res.ok || !res.more) break;
    await new Promise((done) => setTimeout(done, 5000));
  }
  if (run === noticeRun) noticing = "";
}

function stopNoticing() {
  noticeRun++;
  noticing = "";
}

let cardTimer = 0;
function watchCard() {
  clearTimeout(cardTimer);
  const p = person();
  if (p && p.card && p.card.waiting) cardTimer = setTimeout(() => S.reload(), 3000);
}

/* ---- wiring ------------------------------------------------------------- */

function drawAll() {
  drawRail();
  drawSetup();
  drawProfile();
  drawBoard();
  drawFinish();
}

let started = "";
S.on("open", () => {
  drafts.clear();
  opened.clear();
  picked.clear();
  boardNote = null;
  checked = null;
  started = "";
  stopNoticing();
  clearTimeout(cardTimer);
  drawAll();
});
S.on("desk", () => {
  drawRail();
  drawSetup();
});
S.on("draw", () => {
  drawRail();
  drawSetup();
});
S.on("person", () => {
  drawProfile();
  drawBoard();
  drawFinish();
  watchCard();
  if (started !== me() && state.tab === "profile") {
    started = me();
    noticeLoop();
  }
});
S.on("tab", (tab) => {
  if (tab === "profile") noticeLoop();
  else stopNoticing();
  if (tab === "finish" && person() && person().pages.length && !checked && !state.family) runCheck();
});
S.on("family", () => {
  boardNote = null;
  drafts.delete("note-mine");
  drawAll();
});
