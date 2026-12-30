/**
 * "What left this PC" (2026-12-21): every outside connection the PC's Atlas made -
 * when, which feature, which service, how big. The PC keeps and reads the list
 * (backend/jarvis_outside_log.py, `GET /api/outside-log`); the list holds no words
 * and no keys, only counts. Under it, in plain words, what it cannot see.
 */
export const OUTSIDE_LOG = {
  title: "What left this PC",
  none: "Nothing has left this PC in this time.",
  poll: 30000,
};

export function bytesWords(n) {
  const v = Number(n) || 0;
  if (v < 1024) return `${v} B`;
  if (v < 1024 * 1024) return `${(v / 1024).toFixed(v < 10240 ? 1 : 0)} KB`;
  if (v < 1024 * 1024 * 1024) return `${(v / 1048576).toFixed(v < 10485760 ? 1 : 0)} MB`;
  return `${(v / 1073741824).toFixed(1)} GB`;
}

export function whenWords(at, now = Date.now()) {
  const d = new Date(Number(at) * 1000);
  if (Number.isNaN(d.getTime())) return "";
  const days = Math.floor((now - d.getTime()) / 86400000);
  const hm = d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  if (days <= 0 && new Date(now).getDate() === d.getDate()) return `Today ${hm}`;
  if (days <= 1) return `Yesterday ${hm}`;
  return `${d.toLocaleDateString([], { month: "short", day: "numeric" })} ${hm}`;
}

/** The rows of one reading, as words. Pure, for tests. */
export function rowsOf(view) {
  const items = view && Array.isArray(view.items) ? view.items : [];
  return items.map((i) => ({
    at: Number(i.at) || 0,
    feature: String(i.feature || "Atlas"),
    service: String(i.service || i.host || ""),
    where: i.where === "home" ? "Home network" : "Internet",
    size: `${bytesWords(i.bytes_out)} out, ${bytesWords(i.bytes_in)} in`,
    connections: Number(i.connections) || 1,
  }));
}

/** The send record's rows, as words (jarvis_send_record.py). Pure, for tests. */
export function sendRowsOf(view) {
  const items = view && view.sends && Array.isArray(view.sends.items) ? view.sends.items : [];
  return items.map((i) => ({
    at: Number(i.at) || 0,
    what: `${String(i.feature || "Atlas")}: ${String(i.kind || "")}`,
    host: String(i.host || ""),
    detail: [String(i.status || ""), Number(i.bytes) ? bytesWords(i.bytes) : "",
             i.allowed ? `Allowed by ${String(i.allowed)}` : ""].filter(Boolean).join(" · "),
  }));
}

function paintSends(host, view, doc, mk, now) {
  const s = view && view.sends;
  if (!s) return;
  host.appendChild(mk("h3", "", String(s.title || "")));
  host.appendChild(mk("p", "note", String(s.note || "")));
  const rows = sendRowsOf(view);
  if (!rows.length) host.appendChild(mk("p", "empty", String(s.none || "")));
  else {
    const list = mk("ul", "outside-log-list");
    for (const r of rows) {
      const li = mk("li", "outside-log-row");
      li.append(mk("span", "outside-when", whenWords(r.at, now)), mk("span", "outside-feature", r.what),
                mk("span", "outside-service", r.host), mk("span", "outside-size", r.detail));
      list.appendChild(li);
    }
    host.appendChild(list);
  }
  host.appendChild(mk("p", "note", String(s.limits || "")));
}

export function paintOutsideLog(host, view, doc = globalThis.document, now = Date.now()) {
  host.replaceChildren();
  const mk = (tag, cls, text) => {
    const e = doc.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  };
  if (view && view.available === false) {
    host.appendChild(mk("p", "empty", String(view.why || "")));
    return 0;
  }
  const rows = rowsOf(view);
  if (view && view.why) host.appendChild(mk("p", "note", String(view.why)));
  if (!rows.length) host.appendChild(mk("p", "empty", OUTSIDE_LOG.none));
  else {
    host.appendChild(mk("p", "note",
      `${rows.length} ${rows.length === 1 ? "entry" : "entries"} in the last ${view.days} days: ` +
      `${bytesWords(view.bytes_out)} out, ${bytesWords(view.bytes_in)} in.`));
    const list = mk("ul", "outside-log-list");
    for (const r of rows) {
      const li = mk("li", "outside-log-row");
      li.append(
        mk("span", "outside-when", whenWords(r.at, now)),
        mk("span", "outside-feature", r.feature),
        mk("span", "outside-service", `${r.service} (${r.where})`),
        mk("span", "outside-size", r.size + (r.connections > 1 ? `, ${r.connections} connections` : "")),
      );
      list.appendChild(li);
    }
    host.appendChild(list);
  }
  paintSends(host, view, doc, mk, now);
  const see = Array.isArray(view && view.cannot_see) ? view.cannot_see : [];
  if (see.length) {
    host.appendChild(mk("h3", "", "What this list cannot see"));
    const ul = mk("ul", "outside-cannot");
    for (const s of see) ul.appendChild(mk("li", "", String(s)));
    host.appendChild(ul);
  }
  return rows.length;
}

/** Mounts the card. `deps`: invoke, showing(). */
export function mountOutsideLog(host, deps) {
  if (!host) return null;
  let busy = false;
  async function refresh() {
    if (busy) return;
    busy = true;
    try {
      const view = await deps.invoke("get_outside_log", { days: 7 });
      if (view) paintOutsideLog(host, view);
    } catch (error) {
      host.replaceChildren();
      const p = document.createElement("p");
      p.className = "empty failed";
      p.textContent = `Could not read the list: ${String((error && error.message) || error)}`;
      host.appendChild(p);
    } finally {
      busy = false;
    }
  }
  refresh();
  setInterval(() => { if (deps.showing()) refresh(); }, OUTSIDE_LOG.poll);
  return { refresh };
}
