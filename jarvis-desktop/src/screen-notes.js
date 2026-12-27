/**
 * Pointing and notes on screen (backend jarvis_show_where.point;
 * src-tauri/src/show_where.rs). Rust sets `window.__ATLAS_NOTES__` before this
 * runs: `{marks: [{n, x, y, w, h, shape, note}]}` with x and y already measured
 * from this window's own top left, in screen pixels. Nothing is asked of Rust
 * from here, so this window needs no permission at all.
 *
 * @module screen-notes
 */

/** Where the note and arrow go: under the mark, or over it near the bottom. */
export function layout(mark, scale, pageHeight) {
  const box = {
    left: mark.x / scale,
    top: mark.y / scale,
    width: mark.w / scale,
    height: mark.h / scale,
  };
  const below = box.top + box.height + 40 < pageHeight;
  const arrow = mark.shape === "arrow";
  const gap = arrow ? 34 : 6;
  return {
    box,
    // Over the mark, the note hangs upward from `top`, however many lines it has.
    note: { left: box.left, top: below ? box.top + box.height + gap : box.top - gap, above: !below },
    arrow: arrow ? { left: box.left, top: below ? box.top + box.height : box.top - 32, up: below } : null,
  };
}

function place(el, at) {
  el.style.left = `${at.left}px`;
  el.style.top = `${at.top}px`;
}

export function draw(doc, data, scale, pageHeight) {
  const marks = Array.isArray(data?.marks) ? data.marks : [];
  for (const m of marks) {
    const at = layout(m, scale, pageHeight);
    const box = doc.createElement("div");
    box.className = "mark";
    box.dataset.shape = m.shape;
    place(box, at.box);
    box.style.width = `${at.box.width}px`;
    box.style.height = `${at.box.height}px`;
    doc.body.append(box);
    if (at.arrow) {
      const arrow = doc.createElement("div");
      arrow.className = "arrow";
      arrow.textContent = at.arrow.up ? "\u2191" : "\u2193";
      place(arrow, at.arrow);
      doc.body.append(arrow);
    }
    const note = doc.createElement("div");
    note.className = "note";
    const n = doc.createElement("b");
    n.textContent = String(m.n);
    note.append(n, doc.createTextNode(String(m.note || "")));
    place(note, at.note);
    if (at.note.above) note.style.transform = "translateY(-100%)";
    doc.body.append(note);
  }
}

if (typeof document !== "undefined" && globalThis.__ATLAS_NOTES__) {
  // Drawn again when the window gets its size or moves to a screen with
  // another scale, which can happen after this script first runs.
  const paint = () => {
    document.body.replaceChildren();
    draw(document, globalThis.__ATLAS_NOTES__, globalThis.devicePixelRatio || 1, globalThis.innerHeight);
  };
  paint();
  globalThis.addEventListener("resize", paint);
}
