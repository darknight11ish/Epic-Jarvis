/* hud-history.js - the History sidebar in the HUD's left column.
 *
 * THE OWNER'S ASK (2026-10-27, with a screenshot of the DeepSeek Harness
 * sidebar): "Id like a history tab with a column icon that opens up a menu
 * that looks like all the coversations in the deepseek harness on desktop
 * for the jarvis HUD, like the screenshot. ... both should have pinnable
 * chats, project organization by chat, and more".
 *
 * So this is ONE column icon in the HUD's own left rail (`#rail-toolbar`,
 * beside Presets and Live) that opens a panel shaped like that screenshot:
 *
 *   History                                  [sort] [+]
 *   [ Search chats                                    ]
 *   [ Your chats ] [ Archived ]
 *   v  Pinned                              3
 *        ~ What is the capital of France?       7d
 *        ~ Fix the patio light wiring          11d
 *   v  [briefcase] Work                    12
 *        # Standup notes                        25min
 *        ...
 *        Show 7 more sessions
 *   v  [folder] Projects                    4
 *   v  Untagged                             9
 *
 * Pinned chats sit at the top, then ONE section per tag (the owner's own
 * "project organisation": docs/CHAT-TAGS-DESIGN.md, JARVIS-API section 99),
 * then the chats with no tag. Each section collapses and says how many
 * chats it holds; a long one shows its first five and a "Show N more
 * sessions" row. A click on a row opens that chat in this window's chat
 * view; a right-click (or the row's "...") offers Open, Pin/Unpin, Move to
 * project, Export as Markdown, Copy transcript, Archive and Delete chat.
 * Export writes that ONE chat's transcript into the owner's Downloads folder
 * and Copy puts its plain text on the clipboard (2026-11-15, the owner: "i
 * also want an export and copy button on the sub menu of each individual
 * chat"); the archived list's menu offers both too, because reading a chat
 * out changes nothing. The current chat is marked.
 *
 * ONE CLICK FROM THE MAIN STRIP (the owner, 2026-10-29: "i want the chat
 * history accesible directly from the jarvis hud on desktop"). The rail icon
 * above lives in the LEFT RAIL, and three of the HUD's six layout shells
 * (Ambient, Quiet, Bento) slide that rail off-canvas behind [Controls] - so
 * in them the panel was two clicks deep and nothing on screen said History.
 * The page's main strip (`jarvis_hud.html`'s `.history-bar`, between the log
 * and the composer) is drawn in every shell, so it carries ONE always-visible
 * [History] button. It calls the SAME `setOpen(true)` this file's rail icon
 * calls - there is no second panel, no second routine and no second list.
 *
 * ARCHIVING (2026-10-29): "make sure i can archive and delete chats (with a
 * confirm step)". A row's menu offers Archive (no question - it is
 * reversible) and, from the "Archived" filter, Unarchive. The archived list
 * is the SAME read with `archived=1` (JARVIS-API section 18). An archived
 * chat is never opened or carried on by accident: a click on one says
 * `ARCHIVED_NOT_CONTINUED`, and archiving the chat this window is in starts
 * a fresh conversation rather than keep writing into a chat the live list no
 * longer shows. Deleting keeps its confirm, word for word.
 *
 * WHAT IT MAY DO, AND WHAT IT MAY NOT
 * The page holds NO pairing token (apps security audit M2), so in the
 * desktop shell every read goes through `hud_proxy.rs::hud_get` (three
 * History reads on its fixed list) and the changes go through ONE Rust
 * command, `hud_history_act` (brain/history.rs): pin, file under a tag,
 * archive/unarchive, or delete ONE chat. Export and Copy add no read of
 * their own - both use the SAME `/api/history/conversation?id=` read Open
 * uses - and Export's one file write goes through a second, narrower Rust
 * command, `hud_history_export`, which writes ONE Markdown file inside the
 * owner's Downloads folder and nothing else. In a plain browser the page
 * talks to the backend directly, exactly as the rest of this page already
 * does; a browser has no file writer, so Export says it needs the desktop
 * app while Copy still works. Nothing here approves anything, raises a
 * card, deletes in bulk, or sends a chat's words anywhere: the search box
 * filters the list this window already loaded, and its text is never sent
 * to the PC.
 *
 * HIDDEN LISTS (audit finding H-3, 2026-12-31): while "Windows Hello for
 * memory lists and chat history" is on, the desktop's own redaction answers
 * `/api/history`, `/api/conversations` and `/api/conversations/deleted` with
 * `hidden: true`, a count and no rows. Both the regular list and Recently
 * deleted draw the same hidden sentence and keep no title in memory; the
 * panel also forgets its rows and re-reads when `private-hidden` or
 * `security-changed` fires.
 *
 * PINNING is the PC's own record: a `pinned` column in the same encrypted
 * history file, set by `POST /api/history/pin` (JARVIS-API section 18.3), so
 * a pin made here survives a restart and the phone reads the same flag. This
 * window keeps no list of its own.
 *
 * The pure half (ages, grouping, search, sort, the "show more" count and the
 * write bodies) is exported on `window.hudHistory` so
 * tests/hud-history.mjs can hold it without a browser; the DOM half is
 * `mount(host)`, where `host` is the page's own three functions:
 *
 *   host.current()      -> the conversation id this window is in
 *   host.open(conv)     -> draw one kept chat in this window's chat view
 *   host.newChat()      -> start a fresh chat here
 *
 * The page supplies them (`window.hudHistoryHost`, at the end of its own
 * script). With no host the panel still lists, searches, sorts, pins, files
 * and deletes; only Open and New chat do nothing, and they say so.
 *
 * AN ES MODULE, so it can read `history-actions.js` - the row-action table and
 * the words both windows use (Gemini ruling, 2026-10-27: share them with
 * brain.js like the Reminders `hud-actions.js`, so pin/file/archive/delete
 * cannot drift). It is loaded with `<script type="module">`: still ONE
 * external file, so the page's inline-script count and every CSP hash are
 * untouched - which is also why the [History] button's click is wired HERE,
 * from this module, and never from a page script.
 */
import {
  ACTION_LABELS,
  ARCHIVED,
  ARCHIVED_NOT_CONTINUED,
  ARCHIVE_CURRENT_DONE,
  ARCHIVE_DONE,
  DELETE_KEEPS_FACTS,
  DELETE_QUESTION,
  DELETE_REMOVES,
  RENAME_BAD,
  RENAME_LABEL,
  ROW_ACTIONS,
  TITLE_MAX,
  UNARCHIVE_DONE,
  actArgs,
  actBody,
  cleanTitle,
  labelFor,
  renameDone,
  canMerge,
  mergeQuestion,
  mergeDone,
  UNMERGE_DONE,
  MERGE_PICK,
  MERGE_NONE,
  MERGE_CHOICES,
  RECENTLY_DELETED,
  deleteRemoves,
  deletedEmpty,
  restoreDone,
  timeLeft,
  undoMinutes,
} from "./history-actions.js";

(function (root) {
  "use strict";

  /** Rows shown in a section before its "Show N more sessions" row. */
  var CAP = 5;
  /** The most one History read may ask for (the PC's own LIST_MAX). */
  var MAX_ROWS = 100;
  /** Where the owner's collapsed sections and sort order are remembered. */
  var LS_COLLAPSED = "jarvis.history.collapsed";
  var LS_SORT = "jarvis.history.sort";
  /** The word for the section that holds chats with no tag. The same word
   *  both apps already use (docs/CHAT-TAGS-DESIGN.md: "Untagged"). */
  var UNTAGGED = "Untagged";
  var PINNED = "Pinned";
  /** The sentence both History views say while the private lists are hidden
   *  (the Brain's History tab's own words). */
  var HISTORY_HIDDEN = "Your chat history is hidden. Press Show on the Brain's History tab and confirm it is you with Windows Hello first.";

  /* ------------------------------------------------------------------ *
   * Small helpers
   * ------------------------------------------------------------------ */

  function text(v) {
    return typeof v === "string" ? v : v === null || v === undefined ? "" : String(v);
  }

  function num(v, fallback) {
    var n = typeof v === "number" ? v : Number(v);
    return isFinite(n) ? n : fallback === undefined ? 0 : fallback;
  }

  function norm(v) {
    return text(v).trim().toLowerCase();
  }

  function lsGet(key) {
    try {
      return root.localStorage ? root.localStorage.getItem(key) : null;
    } catch (e) {
      return null;
    }
  }

  function lsSet(key, value) {
    try {
      if (root.localStorage) root.localStorage.setItem(key, value);
    } catch (e) {
      /* private mode, or full: remembering is a convenience, never required */
    }
  }

  function lsJson(key) {
    try {
      var raw = lsGet(key);
      var parsed = raw ? JSON.parse(raw) : null;
      return parsed && typeof parsed === "object" ? parsed : {};
    } catch (e) {
      return {};
    }
  }

  /* ------------------------------------------------------------------ *
   * Ages - "7d", "11d", "25min", as the screenshot has them
   * ------------------------------------------------------------------ */

  /** One chat's age, short: "now", "25min", "3h", "7d", "2mo", "1y".
   *  `now` and `updated` are unix SECONDS (the History list's own unit). */
  function ageWords(updated, now) {
    var u = num(updated, 0);
    var at = num(now, Math.floor(Date.now() / 1000));
    if (u <= 0) return "";
    var s = Math.floor(at - u);
    if (!isFinite(s)) return "";
    if (s < 0) s = 0;
    if (s < 45) return "now";
    if (s < 3600) return Math.max(1, Math.floor(s / 60)) + "min";
    if (s < 86400) return Math.floor(s / 3600) + "h";
    var days = Math.floor(s / 86400);
    if (days < 30) return days + "d";
    if (days < 365) return Math.floor(days / 30) + "mo";
    return Math.floor(days / 365) + "y";
  }

  /** The same age in words, for the row's accessible name: "just now",
   *  "25 minutes ago", "7 days ago". */
  function ageTitle(updated, now) {
    var u = num(updated, 0);
    var at = num(now, Math.floor(Date.now() / 1000));
    if (u <= 0) return "";
    var s = Math.max(0, Math.floor(at - u));
    var one = function (n, word) {
      return n + " " + word + (n === 1 ? "" : "s") + " ago";
    };
    if (s < 45) return "just now";
    if (s < 3600) return one(Math.max(1, Math.floor(s / 60)), "minute");
    if (s < 86400) return one(Math.floor(s / 3600), "hour");
    var days = Math.floor(s / 86400);
    if (days < 30) return one(days, "day");
    if (days < 365) return one(Math.floor(days / 30), "month");
    return one(Math.floor(days / 365), "year");
  }

  /* ------------------------------------------------------------------ *
   * The list, as sections
   * ------------------------------------------------------------------ */

  /** One History row, with what this panel draws added. */
  function rowOf(conv, now, current) {
    var c = conv && typeof conv === "object" ? conv : {};
    var id = text(c.id);
    var kind = text(c.kind);
    return {
      id: id,
      title: text(c.title) || "(no title)",
      updated: num(c.updated, 0),
      kind: ICON_KINDS.indexOf(kind) >= 0 ? kind : "chat",
      tag_id: num(c.tag_id, 0) > 0 ? num(c.tag_id) : null,
      pinned: c.pinned === true,
      // Put away from the live list (the owner's ask of 2026-10-29). Only the
      // PC's own `true` says so; an older PC sends nothing and its chats are
      // all live.
      archived: c.archived === true,
      // Made by a merge (2026-12-12): its menu offers Undo merge. Only the
      // PC's own `true` says so. `mergeable` is read from the PC's own kind,
      // before an unknown kind is drawn as a chat.
      merged: c.merged === true,
      mergeable: canMerge(kind, text(c.title)),
      // WHEN it was pinned (unix seconds, the PC's own record). The Pinned
      // group is ordered by this and not by the chat's time, or a chat
      // pinned last week would jump above one pinned this morning as soon as
      // a message arrived in it (the Gemini ruling's `pinned_at DESC,
      // updated_at DESC`).
      pinned_at: num(c.pinned_at, 0),
      turns: num(c.turns, 0),
      voice: c.has_voice === true,
      tainted: c.tainted === true,
      age: ageWords(c.updated, now),
      ageLong: ageTitle(c.updated, now),
      current: !!id && id === text(current),
    };
  }

  /** Does this History row survive a search for `query`? The owner's own
   *  words in the title, nothing else - the PC is never asked, so what was
   *  SAID in a chat is not searched from this window (the Brain's History
   *  tab does that, section 71). */
  function matches(row, query) {
    var q = norm(query);
    if (!q) return true;
    return norm(row && row.title).indexOf(q) >= 0;
  }

  /** Newest first (the PC's own order), A to Z when the owner sorts, or the
   *  Pinned group's own order: `pinned_at DESC, updated DESC` (the newest pin
   *  first; two pins in the same second newest-chat first). The Pinned group
   *  keeps that order whatever the sort button says - it is what a pin MEANS
   *  - and every other group follows the button. */
  function sortRows(rows, mode) {
    var copy = rows.slice();
    if (mode === "pinned") {
      copy.sort(function (a, b) {
        return (
          num(b.pinned_at, 0) - num(a.pinned_at, 0) ||
          b.updated - a.updated ||
          a.title.localeCompare(b.title)
        );
      });
      return copy;
    }
    if (mode === "name") {
      copy.sort(function (a, b) {
        return (
          a.title.localeCompare(b.title, undefined, { sensitivity: "base" }) ||
          b.updated - a.updated
        );
      });
    } else {
      copy.sort(function (a, b) {
        return b.updated - a.updated || a.title.localeCompare(b.title);
      });
    }
    return copy;
  }

  /**
   * The panel's whole list, from the PC's two answers.
   *
   * `list` is GET /api/history's `conversations`; `tags` is GET
   * /api/history/tags's `tags`. `opts`:
   *
   *   now       unix seconds (tests pass a fixed clock)
   *   current   the conversation this window is in, marked
   *   query     the search box's text
   *   sort      "recent" (default) or "name"
   *   expanded  {sectionKey: true} for a section the owner opened again
   *   cap       rows per section before "Show N more sessions"
   *   archived  true while the owner is looking at the Archived list: then
   *             every chat is shown in ONE section, whatever its pin or tag -
   *             the archived list is a place, not a filing system, and a
   *             pinned chat there must not read as a live pinned chat.
   *
   * Sections, in order: Pinned, one per tag (the tag registry's own order),
   * then Untagged. A section with no chats is left out; while searching,
   * every section is open and uncapped and the empty ones go too.
   */
  function buildSections(list, tags, opts) {
    opts = opts || {};
    var now = num(opts.now, Math.floor(Date.now() / 1000));
    var cap = num(opts.cap, CAP) > 0 ? num(opts.cap, CAP) : CAP;
    var sort = opts.sort === "name" ? "name" : "recent";
    var query = norm(opts.query);
    var expanded = opts.expanded && typeof opts.expanded === "object" ? opts.expanded : {};
    var current = text(opts.current);
    var onlyArchived = opts.archived === true;

    var rows = [];
    (Array.isArray(list) ? list : []).forEach(function (c) {
      if (!c || typeof c !== "object" || !text(c.id)) return;
      var row = rowOf(c, now, current);
      if (!matches(row, query)) return;
      rows.push(row);
    });

    if (onlyArchived) {
      // ONE section: the archived list is a place chats are put, and it does
      // not repeat the live list's pin/tag grouping (an archived chat is not
      // "pinned" anywhere the owner can see it from the live list). The PC's
      // `archived=1` already lists only archived chats; the flag is checked
      // again so a stale or mixed answer cannot show a live chat here.
      rows = rows.filter(function (row) {
        return row.archived === true;
      });
      if (!rows.length) return [];
      var sortedArchived = sortRows(rows, sort);
      var openArchived = query ? true : expanded.archived !== false;
      var uncappedArchived = query || expanded["!archived"] === true;
      var shownArchived = openArchived
        ? (uncappedArchived ? sortedArchived : sortedArchived.slice(0, cap))
        : [];
      return [
        {
          key: "archived",
          title: ARCHIVED,
          icon: "archive",
          kind: "archived",
          colour: 0,
          tag_id: null,
          count: rows.length,
          open: openArchived,
          rows: shownArchived,
          more: openArchived && !uncappedArchived
            ? Math.max(0, sortedArchived.length - shownArchived.length)
            : 0,
        },
      ];
    }

    var registry = [];
    var known = {};
    (Array.isArray(tags) ? tags : []).forEach(function (t) {
      if (!t || typeof t !== "object") return;
      var id = num(t.id, 0);
      if (id <= 0 || known[id]) return;
      known[id] = true;
      registry.push({
        id: id,
        name: text(t.name) || "Tag " + id,
        colour: num(t.colour, 0),
        icon: text(t.icon) || "folder",
        order: num(t.order, id),
      });
    });
    registry.sort(function (a, b) {
      return a.order - b.order || a.id - b.id;
    });
    var byId = {};
    registry.forEach(function (t) {
      byId[t.id] = t;
    });

    var pinned = [];
    var byTag = {};
    var loose = [];
    rows.forEach(function (row) {
      if (row.pinned) {
        pinned.push(row);
      } else if (row.tag_id && byId[row.tag_id]) {
        (byTag[row.tag_id] = byTag[row.tag_id] || []).push(row);
      } else {
        // A chat whose tag is gone from the registry (a tag deleted on the
        // phone mid-read) is shown unfiled rather than lost.
        loose.push(row);
      }
    });

    var sections = [];
    function add(key, title, icon, kind, colour, group, tagId) {
      if (!group.length) return;
      // The Pinned group is ordered by the pin itself, never by the button.
      var sorted = sortRows(group, key === "pinned" ? "pinned" : sort);
      var open = query ? true : expanded[key] !== false;
      // "Show N more sessions" is a one-off expansion (the `!` key), so a
      // section the owner opened once does not quietly stay unbounded.
      var uncapped = query || expanded["!" + key] === true;
      var shown = open ? (uncapped ? sorted : sorted.slice(0, cap)) : [];
      sections.push({
        key: key,
        title: title,
        icon: icon,
        kind: kind,
        colour: colour,
        tag_id: tagId === undefined ? null : tagId,
        count: group.length,
        open: open,
        rows: shown,
        more: open && !uncapped ? Math.max(0, sorted.length - shown.length) : 0,
      });
    }

    add("pinned", PINNED, "pin", "pinned", 0, pinned);
    registry.forEach(function (t) {
      add("tag:" + t.id, t.name, t.icon, "tag", t.colour, byTag[t.id] || [], t.id);
    });
    add("none", UNTAGGED, "inbox", "none", 0, loose);
    return sections;
  }

  /** How many chats the panel is showing, across every section. */
  function countRows(sections) {
    var n = 0;
    (Array.isArray(sections) ? sections : []).forEach(function (s) {
      n += num(s && s.count, 0);
    });
    return n;
  }

  /* ------------------------------------------------------------------ *
   * ONE chat's words, for the row menu's Export and Copy (2026-11-15)
   * ------------------------------------------------------------------ */

  /** The role word a transcript line starts with: the owner's own words are
   *  "You", the assistant's are "Atlas" (the owner's ruling, 2026-11-18: the
   *  product is Atlas wherever a person reads it; the PC's own role key stays
   *  "assistant"). The PC keeps no other roles in a chat
   *  (JARVIS-API section 18); an unexpected one is its own name, never a
   *  guess at whose words they are. */
  function roleWord(role) {
    var r = norm(role);
    if (r === "user") return "You";
    if (r === "assistant") return "Atlas";
    return r ? r.charAt(0).toUpperCase() + r.slice(1) : "Turn";
  }

  /** The turns of ONE `/api/history/conversation` answer, or none. */
  function turnsOf(conv) {
    var c = conv && typeof conv === "object" ? conv : {};
    return Array.isArray(c.turns) ? c.turns : [];
  }

  /** Said before a chat is written to a file, the phone's words too. */
  var EXPORT_WARNING = "The file is not encrypted: anyone who can open your Downloads folder can read it.";

  /** The transcript as plain text - what Copy puts on the clipboard. One
   *  blank line between turns, the words exactly as the PC keeps them. NO
   *  HTML: this is a plain string, handed to `writeText` (never a
   *  `ClipboardItem` with a `text/html` flavour), so nothing here escapes or
   *  tags anything. "" when the chat has no words to copy. */
  function transcriptText(conv) {
    var lines = turnsOf(conv).map(function (turn) {
      var t = turn && typeof turn === "object" ? turn : {};
      var words = text(t.text);
      return words ? roleWord(t.role) + ": " + words : "";
    }).filter(function (line) {
      return line;
    });
    return lines.join("\n\n");
  }

  /** The transcript as Markdown - what Export writes into the owner's
   *  Downloads folder. The title is a heading and the words are the owner's
   *  own (not escaped: a Markdown export is meant to be read in any editor).
   *  A chat with no messages still writes a file, with one honest line, so
   *  Export never fails on an empty chat. */
  function transcriptMarkdown(conv) {
    var c = conv && typeof conv === "object" ? conv : {};
    var title = text(c.title).trim() || "Untitled chat";
    var turns = turnsOf(c);
    var out = [
      "# " + title,
      "",
      "_Exported from Atlas History on this PC. " +
        (turns.length === 0 ? "This chat has no messages."
          : turns.length + (turns.length === 1 ? " message." : " messages.")) + "_",
    ];
    if (turns.length === 0) return out.join("\n") + "\n";
    out.push("", "---");
    turns.forEach(function (turn) {
      var t = turn && typeof turn === "object" ? turn : {};
      var words = text(t.text);
      if (!words) return;
      out.push("", "**" + roleWord(t.role) + ":**", "", words);
    });
    return out.join("\n") + "\n";
  }

  /** The name Export asks the PC to write: the chat's own title, cleaned of
   *  everything Windows forbids in a file name (`\ / : * ? " < > |` and the
   *  control characters), then the chat's short id so two chats with the same
   *  title never land on one file. The PC checks the shape again and refuses
   *  anything that is not a bare `*.md` file name, so this is a naming
   *  convenience, not the guard. A title of only forbidden characters becomes
   *  "Chat", and a Windows device name (CON, PRN, AUX, NUL, COM1-9, LPT1-9)
   *  is prefixed, because Windows will not create it. */
  function exportFileName(title, id) {
    var stem = text(title).replace(/[<>:"/\\|?*\u0000-\u001f]/g, "-");
    stem = stem.replace(/\s+/g, " ").replace(/^[. ]+/, "").replace(/[. ]+$/, "");
    if (stem.length > 80) stem = stem.slice(0, 80).replace(/[. ]+$/, "");
    if (!stem) stem = "Chat";
    if (/^(con|prn|aux|nul|com[1-9]|lpt[1-9])$/i.test(stem)) stem = "Chat " + stem;
    var shortId = text(id).replace(/[^A-Za-z0-9]/g, "").slice(-8);
    return stem + (shortId ? " (" + shortId + ")" : "") + ".md";
  }

  /* ------------------------------------------------------------------ *
   * The glyphs - the page's own 24-unit grid, stroke=currentColor
   * ------------------------------------------------------------------ */

  /** The ten tag icons of docs/CHAT-TAGS-DESIGN.md, plus this panel's own:
   *  a pin, an inbox (untagged), a clock (the rail button), the kind marks,
   *  and the two row actions added on 2026-11-15 (a download tray for Export,
   *  two sheets for Copy). Each value is the `d` of one 24-unit stroke path. */
  var PATHS = {
    briefcase: "M3 8h18v11H3zM9 8V6h6v2",
    book: "M5 4h9a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3zM17 7h2v13",
    home: "M4 11 12 4l8 7M6 10v10h12V10",
    folder: "M4 6h6l2 2h8v10H4z",
    lightbulb: "M9 18h6M10 21h4M12 3a6 6 0 0 0-3 11v2h6v-2a6 6 0 0 0-3-11z",
    star: "M12 3.5l2.7 5.6 6 .8-4.4 4.2 1.1 6-5.4-2.9-5.4 2.9 1.1-6L3.3 9.9l6-.8z",
    flag: "M6 3v18M6 4h11l-1.6 3.5L17 11H6",
    wrench: "M14.5 4a5 5 0 0 0-4 7.6L4 18.1 5.9 20l6.5-6.5A5 5 0 0 0 20 9.5l-3 1.2-1.7-1.7z",
    leaf: "M5 19c0-8 6-13 14-13 0 8-5 14-13 14M5 19c2-4 5-6 9-7",
    music: "M9 18V6l10-2v12M9 18a3 3 0 1 1-3-3 3 3 0 0 1 3 3zM19 16a3 3 0 1 1-3-3 3 3 0 0 1 3 3z",
    pin: "M14 3l7 7-4 1-1 4-6-6 1-1-1-4zM9 15l-6 6",
    // Putting a chat away, and bringing it back (2026-10-29): a box with its
    // own lid and handle, on the page's 24-unit grid.
    archive: "M4 8h16v12H4zM3 4h18v4H3zM9 12h6",
    inbox: "M4 6h16v12H4zM4 13h4l1 2h6l1-2h4",
    clock: "M12 21a9 9 0 1 1 0-18 9 9 0 0 1 0 18zM12 7v5l3 2",
    chat: "M4 5h16v11H9l-5 4z",
    live: "M4 10v4M8 7v10M12 4v16M16 7v10M20 10v4",
    support: "M4 13a8 8 0 0 1 16 0M4 13v4a2 2 0 0 0 2 2h1v-6H6a2 2 0 0 0-2 2zM20 13v4a2 2 0 0 1-2 2h-1v-6h1a2 2 0 0 1 2 2z",
    chatbot: "M5 8h14v9H5zM9 12h.01M15 12h.01M12 4v4",
    compare: "M4 5h7v14H4zM13 5h7v14h-7z",
    more: "M6 12h.01M12 12h.01M18 12h.01",
    search: "M11 19a8 8 0 1 1 0-16 8 8 0 0 1 0 16zM21 21l-4.5-4.5",
    sort: "M4 7h16M4 12h10M4 17h6",
    plus: "M12 5v14M5 12h14",
    close: "M6 6l12 12M18 6L6 18",
    chevron: "M9 6l6 6-6 6",
    // Saving a chat to a file (the arrow into a tray) and putting its words on
    // the clipboard (two sheets), 2026-11-15.
    download: "M12 4v10M8 11l4 4 4-4M5 20h14",
    copy: "M9 9h11v11H9zM15 5H4v11",
    // Renaming a chat (a pencil), 2026-12-12.
    pencil: "M4 20h4L19 9l-4-4L4 16zM14 6l4 4",
  };

  /** The ten tag icons the shared contract names, in its order. */
  var TAG_ICONS = ["briefcase", "book", "home", "folder", "lightbulb", "star", "flag",
    "wrench", "leaf", "music"];
  /** The conversation kinds the PC keeps (jarvis_chat_log.KINDS). */
  var ICON_KINDS = ["chat", "live", "support", "chatbot", "compare"];

  /** The `d` for one glyph, or the chat bubble for a name this build does
   *  not know (a newer PC's tag icon lands on a safe shape, never a hole). */
  function glyphPath(name) {
    var key = text(name);
    return PATHS[key] || PATHS.chat;
  }

  /* ------------------------------------------------------------------ *
   * The panel
   * ------------------------------------------------------------------ */

  var mounted = null;

  function el(tag, cls, words) {
    var node = root.document.createElement(tag);
    if (cls) node.className = cls;
    if (words !== undefined && words !== null) node.textContent = text(words);
    return node;
  }

  function icon(name, cls) {
    var ns = "http://www.w3.org/2000/svg";
    var svg = root.document.createElementNS(ns, "svg");
    svg.setAttribute("class", "glyph" + (cls ? " " + cls : ""));
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("fill", "none");
    svg.setAttribute("stroke", "currentColor");
    svg.setAttribute("stroke-width", "1.8");
    svg.setAttribute("stroke-linecap", "round");
    svg.setAttribute("stroke-linejoin", "round");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("focusable", "false");
    var path = root.document.createElementNS(ns, "path");
    path.setAttribute("d", glyphPath(name));
    svg.appendChild(path);
    return svg;
  }

  var STYLE_ID = "hud-history-style";


  function tagDots(colour) {
    var palette = ["#5aa9ff", "#5ad2a0", "#ffd166", "#ff8fa3", "#b48cff", "#7fe9ff",
      "#ffa95a", "#9aa1ac"];
    var i = num(colour, 0) % palette.length;
    return palette[i < 0 ? 0 : i];
  }

  /* The Brain leaves the ids of chats it deleted here (chat-history.js,
   * CHAT_GONE_KEY). The Atlas bar already listened; this window did not, so a
   * deleted chat's words stayed on screen (found live, 2026-12-05). The bar
   * removes the key after reading it, so read the event's own value. */
  var CHAT_GONE_KEY = "jarvis.chat.gone";
  function chatWasDeleted(key, value, current) {
    if (key !== CHAT_GONE_KEY || !value || !current) return false;
    try {
      var ids = JSON.parse(value).ids;
      return Array.isArray(ids) && ids.indexOf(current) !== -1;
    } catch (e) {
      return false;
    }
  }

  /* A deleted chat stays deleted (bug audit, 2026-12-31). A delete waits for
   * its approval card, so the chat goes minutes after this window asked, or
   * while it was asked for somewhere else. Nothing told this window, so it
   * carried the chat on: its old words were sent again with the next question.
   * So the window asks the PC, about ONE chat: `GET
   * /api/conversations/clear?id=` answers deleted or not, waiting or not.
   *
   * `read(path)` resolves to the PC's JSON, or rejects; `wait(ms)` resolves
   * later. Both are handed in so a test can run this as it is. */
  var DELETE_ASK_MS = 3000;     // chat-history.js DELETE_ASK_MS
  var DELETE_ASK_MOST = 320;    // a card stops waiting after 15 minutes
  function createDeleteAsk(read, wait) {
    function ask(id) {
      return read("/api/conversations/clear?id=" + encodeURIComponent(id)).then(function (out) {
        return out && typeof out === "object" ? out : {};
      });
    }
    /** true only when the PC says so. An older PC, no answer, or a slow one
     *  (a question must not wait for it) is "not known to be deleted". */
    function wasDeleted(id) {
      if (!id) return Promise.resolve(false);
      return Promise.race([
        ask(id).then(function (out) { return out.deleted === true; }, function () { return false; }),
        wait(1500).then(function () { return false; }),
      ]);
    }
    /** Ask until the card is answered: true deleted, false not deleted, null
     *  when the PC cannot say. A failed read is only asked again. */
    function follow(id, left) {
      var more = left === undefined ? DELETE_ASK_MOST : left;
      if (more <= 0) return Promise.resolve(null);
      return wait(DELETE_ASK_MS).then(function () { return ask(id); }).then(function (out) {
        if (typeof out.deleted !== "boolean") return null;
        return out.waiting === true ? follow(id, more - 1) : out.deleted;
      }, function (error) {
        // 400 and 404 are an older PC without this question, not a busy one.
        return error && (error.status === 404 || error.status === 405) ? null : follow(id, more - 1);
      });
    }
    return { wasDeleted: wasDeleted, follow: follow };
  }

  /* ------------------------------------------------------------------ *
   * Recently deleted, read (audit finding H-3, 2026-12-31)
   * ------------------------------------------------------------------ *
   * The HUD's History -> Recently deleted view reads
   * `/api/conversations/deleted`, whose rows carry a chat's title. While
   * the private lists are hidden the desktop's own redaction
   * (`lock/rules.rs` `redact_hud_read`) answers with `hidden: true`,
   * `hidden_count` and no rows. This pure reader keeps that contract in
   * one place: a hidden marker (or a refusal like `available: false`) yields
   * no rows at all, and a body with no readable rows yields none either, so
   * no title is drawn or kept. */

  /** One Recently deleted answer, read: {hidden, rows, undoMinutes}. */
  function deletedView(out) {
    out = out && typeof out === "object" ? out : {};
    var hidden = out.hidden === true || out.available === false;
    return {
      hidden: hidden,
      rows: hidden || !Array.isArray(out.conversations) ? []
        : out.conversations.filter(function (r) {
            return r && typeof r.id === "string" && r.id;
          }),
      undoMinutes: undoMinutes(out.undo_minutes),
    };
  }

  /* ------------------------------------------------------------------ *
   * "Offer to pick up where we left off" (2026-12-12)
   * ------------------------------------------------------------------ *
   * When a new chat starts, ONE line offers the LAST chat - only that one,
   * and only while the personal touch `pick_up` is on (`GET /api/manner`'s
   * `touches`). It reads the same `/api/history` list this panel reads, so a
   * hidden or locked history offers nothing, and nothing is sent anywhere.
   * Pure helpers here; the line itself is drawn in `mount`. */

  /** How old the last chat may be and still be offered: a week. */
  var PICK_UP_MAX_AGE = 7 * 24 * 3600;
  var PICK_UP_TITLE_MAX = 60;
  /** Messages (both sides) before an unpinned, unfiled chat is more than a
   *  quick question. The phone's PickUp.MIN_TURNS. */
  var PICK_UP_MIN_TURNS = 5;

  /** Whether the PC says the touch `id` is on. Off for an older PC. */
  function touchOn(manner, id) {
    var list = manner && typeof manner === "object" && Array.isArray(manner.touches)
      ? manner.touches : [];
    for (var i = 0; i < list.length; i++) {
      var t = list[i];
      if (t && t.id === id) return t.on === true;
    }
    return false;
  }

  /** The chat to offer: the NEWEST row that is not the one on screen, if it
   *  is not archived, can be carried on, is under a week old, and is worth
   *  going back to (pinned, filed, or PICK_UP_MIN_TURNS messages long). Only
   *  the newest is ever considered - "the last chat only". Null otherwise. */
  function pickUpRow(rows, current, nowSeconds) {
    var list = Array.isArray(rows) ? rows : [];
    for (var i = 0; i < list.length; i++) {
      var r = list[i];
      if (!r || typeof r !== "object") continue;
      var id = text(r.id);
      if (!id || id === current) continue;
      if (r.archived === true || r.continuable === false || r.hidden === true) return null;
      // Only a kind "Continue this chat" may carry on (jarvis_chat_log.CONTINUABLE).
      var kind = text(r.kind) || "chat";
      if (kind !== "chat" && kind !== "live") return null;
      var filed = typeof r.tag_id === "number";
      if (r.pinned !== true && !filed && num(r.turns, 0) < PICK_UP_MIN_TURNS) return null;
      var updated = num(r.updated, 0);
      if (!updated || nowSeconds - updated > PICK_UP_MAX_AGE) return null;
      var title = text(r.title).replace(/\s+/g, " ").trim() || "(no title)";
      if (title.length > PICK_UP_TITLE_MAX) title = title.slice(0, PICK_UP_TITLE_MAX - 1).trimEnd() + "…";
      return { id: id, title: title };
    }
    return null;
  }

  /** The one line, in plain words. */
  function pickUpWords(title) {
    const t = text(title);
    // A title that already ends a sentence needs no second mark.
    return "Pick up where we left off: “" + t + "”" + (/[?.!]$/.test(t) ? "" : "?");
  }

  /**
   * Draw the panel, and wire it. `host` is the page's own three functions
   * (see the top of this file); without one, Open and New chat explain
   * themselves instead of doing nothing.
   */
  function mount(host) {
    if (mounted) return mounted;
    var doc = root.document;
    if (!doc || !doc.getElementById) return null;
    var bar = doc.getElementById("rail-toolbar");
    if (!bar) return null;

    var talk = host && typeof host === "object" ? host : {};
    var state = {
      open: false,
      sort: lsGet(LS_SORT) === "name" ? "name" : "recent",
      query: "",
      expanded: lsJson(LS_COLLAPSED),
      // Which list is on screen: false = the live chats (the PC's default),
      // true = the archived ones (`/api/history?archived=1`, 2026-10-29).
      archived: false,
      // true while Recently deleted is on screen (2026-12-13): the chats still
      // in their undo window, read from `/api/conversations/deleted`.
      deleted: false,
      binned: [],
      // Every load increments this; a read that comes back after the owner
      // switched lists is dropped rather than drawn under the wrong chip.
      loadSeq: 0,
      // Set when a refresh is asked for while one is running: it runs again
      // when the first finishes, so a filter click is never swallowed.
      reload: false,
      list: [],
      tags: [],
      meta: null,
      error: "",
      busy: false,
      current: "",
      menu: null,
      // The `...` button that opened the row menu: focus goes back to it when
      // the menu is closed with Escape.
      menuAnchor: null,
      // The control that opened the panel (the rail icon or the main strip's
      // door): Escape gives the keyboard back to it.
      opener: null,
    };

    /* The column icon, beside Presets and Live. */
    var railBtn = el("button", "rail-toolbar-btn");
    railBtn.type = "button";
    railBtn.id = "rail-history";
    railBtn.title = "History: every conversation kept on this PC";
    railBtn.setAttribute("aria-label", "History: your conversations on this PC");
    railBtn.setAttribute("aria-haspopup", "dialog");
    railBtn.setAttribute("aria-expanded", "false");
    railBtn.appendChild(icon("clock"));
    railBtn.appendChild(el("span", "rt-label", "History"));
    bar.insertBefore(railBtn, bar.firstChild);

    // The page's main strip (jarvis_hud.html `.history-bar`), drawn in every
    // layout shell. The rail icon above is the other door to the same panel;
    // in three shells the rail is an off-canvas drawer, which is why the owner
    // could not find History there ("i want the chat history accesible
    // directly from the jarvis hud on desktop", 2026-10-29). ONE panel, ONE
    // open routine (`setOpen`), two buttons that call it.
    var stripBtn = doc.getElementById("hud-history-open");

    var backdrop = el("div");
    backdrop.id = "hh-backdrop";
    backdrop.hidden = false;

    var panel = el("section", "hh-panel");
    // `#history-sidebar` is the id the page's Space push-to-talk guard names
    // (the Gemini ruling of 2026-10-27): while the sidebar is up, Space belongs
    // to it and must never start the microphone.
    panel.id = "history-sidebar";
    panel.setAttribute("role", "dialog");
    panel.setAttribute("aria-labelledby", "hh-title");
    panel.setAttribute("aria-modal", "false");

    var head = el("div");
    head.id = "hh-head";
    var title = el("h2", null, "History");
    title.id = "hh-title";
    var sortBtn = el("button", "hh-ico");
    sortBtn.type = "button";
    sortBtn.id = "hh-sort";
    sortBtn.appendChild(icon("sort"));
    var newBtn = el("button", "hh-ico");
    newBtn.type = "button";
    newBtn.id = "hh-new-top";
    newBtn.title = "New chat";
    newBtn.setAttribute("aria-label", "New chat");
    newBtn.appendChild(icon("plus"));
    var closeBtn = el("button", "hh-ico");
    closeBtn.type = "button";
    closeBtn.id = "hh-close";
    closeBtn.title = "Close History";
    closeBtn.setAttribute("aria-label", "Close History");
    closeBtn.appendChild(icon("close"));
    head.appendChild(title);
    head.appendChild(sortBtn);
    head.appendChild(newBtn);
    head.appendChild(closeBtn);

    var search = el("div");
    search.id = "hh-search";
    search.appendChild(icon("search"));
    var box = el("input");
    box.type = "search";
    box.id = "hh-query";
    box.placeholder = "Search chats";
    box.setAttribute("aria-label", "Search chats by name");
    box.setAttribute("autocomplete", "off");
    search.appendChild(box);

    var body = el("div");
    body.id = "hh-body";

    // The two lists, as two chips (2026-10-29): "Your chats" is the live list
    // the panel has always shown; "Archived" is the PC's archived list. One
    // pressed at a time, so "get back to the live list" is the same one click
    // that got here.
    var filters = el("div");
    filters.id = "hh-filters";
    filters.setAttribute("role", "group");
    filters.setAttribute("aria-label", "Which chats");
    var chipAll = el("button", "hh-filt", "Your chats");
    chipAll.type = "button";
    chipAll.id = "hh-filter-live";
    var chipArchived = el("button", "hh-filt", ARCHIVED);
    chipArchived.type = "button";
    chipArchived.id = "hh-filter-archived";
    // Recently deleted (2026-12-13, the owner's undo window for deleting a
    // chat): the chats deleted in the last 10 minutes or hour, each with a
    // Restore. A third chip, so getting back is the same one click.
    var chipDeleted = el("button", "hh-filt", RECENTLY_DELETED);
    chipDeleted.type = "button";
    chipDeleted.id = "hh-filter-deleted";
    filters.appendChild(chipAll);
    filters.appendChild(chipArchived);
    filters.appendChild(chipDeleted);

    var foot = el("div");
    foot.id = "hh-foot";
    var say = el("p");
    say.id = "hh-say";
    say.setAttribute("role", "status");
    say.setAttribute("aria-live", "polite");
    var newRow = el("button", null);
    newRow.type = "button";
    newRow.id = "hh-new";
    newRow.appendChild(icon("plus"));
    newRow.appendChild(el("span", null, "New chat"));
    foot.appendChild(say);
    foot.appendChild(newRow);

    panel.appendChild(head);
    panel.appendChild(search);
    panel.appendChild(filters);
    panel.appendChild(body);
    panel.appendChild(foot);
    (doc.body || doc.documentElement).appendChild(backdrop);
    (doc.body || doc.documentElement).appendChild(panel);

    var menu = el("div");
    menu.className = "hh-menu";
    menu.hidden = true;
    menu.setAttribute("role", "menu");
    (doc.body || doc.documentElement).appendChild(menu);

    function announce(words) {
      say.textContent = text(words);
    }

    function paintSort() {
      var name = state.sort === "name";
      sortBtn.setAttribute("aria-pressed", name ? "true" : "false");
      sortBtn.title = name ? "Sorted A to Z (click for newest first)"
        : "Newest first (click for A to Z)";
      sortBtn.setAttribute("aria-label", sortBtn.title);
    }

    function paintFilters() {
      chipAll.setAttribute("aria-pressed", state.archived || state.deleted ? "false" : "true");
      chipArchived.setAttribute("aria-pressed", state.archived ? "true" : "false");
      chipDeleted.setAttribute("aria-pressed", state.deleted ? "true" : "false");
      chipDeleted.title = "Chats you deleted that can still be brought back";
      chipAll.title = state.archived ? "Back to your live chats" : "The chats you are still using";
      chipArchived.title = state.archived
        ? "The archived chats (already on screen)"
        : "Chats put away, kept on this PC";
    }

    /** The one control that switches list (2026-10-29): reads the other list,
     *  and paints the chips from what the panel is really showing. */
    function setArchived(on) {
      var want = !!on;
      if (state.archived === want && !state.deleted) return;
      state.archived = want;
      state.deleted = false;
      paintFilters();
      refresh();
      if (box.focus) box.focus();
    }

    function setOpen(on) {
      state.open = !!on;
      panel.classList.toggle("hh-on", state.open);
      backdrop.classList.toggle("hh-on", state.open);
      doc.documentElement.classList.toggle("hh-open", state.open);
      railBtn.setAttribute("aria-expanded", state.open ? "true" : "false");
      if (stripBtn) stripBtn.setAttribute("aria-expanded", state.open ? "true" : "false");
      if (!state.open) {
        closeMenu(false);
        // Closing leaves the keyboard on the control that opened the panel:
        // the rail icon, or the main strip's door in the shells where the rail
        // is a drawer. Escape from anywhere in it comes back here, not to the
        // top of the page (the Gemini ruling of 2026-10-27).
        var back = state.opener || railBtn;
        var active = doc.activeElement;
        if (!active || active === doc.body || active === doc.documentElement ||
            panel.contains(active)) {
          if (back === railBtn) railBtn.focus();
          else if (back && back.focus) back.focus();
        }
        return;
      }
      refresh();
      box.focus();
    }

    /* ---- the reads ---- */

    function readJson(path) {
      // In the desktop shell `window.fetch` is hud_bootstrap's shim: a GET
      // goes to Rust's `hud_get`, which adds the token and allows only the
      // reads on its list. In a browser this is an ordinary same-origin GET
      // with this page's own token/cookie. One code path, either way.
      return root.fetch(path, {
        cache: "no-store",
        headers: { "X-Jarvis-Client": "hud" },
      }).then(function (res) {
        if (!res || !res.ok) {
          var error = new Error("the PC answered " + ((res && res.status) || "nothing"));
          // Attached so a 423 (the PC's own "hidden" refusal) can be told
          // apart from a real error without parsing the sentence.
          error.status = (res && res.status) || 0;
          throw error;
        }
        return res.json();
      });
    }

    /** Recently deleted: one read, no tags. An older PC has no such route and
     *  answers 404 - it deletes at once, and the panel says so. */
    function loadDeleted(seq) {
      announce("Reading Recently deleted…");
      return readJson("/api/conversations/deleted").then(function (out) {
        if (seq !== state.loadSeq) return;
        var view = deletedView(out);
        // Replace, never merge: a hidden answer leaves no earlier read's title.
        state.binned = view.rows;
        state.meta = { undo_minutes: view.undoMinutes, hidden: view.hidden };
        paint();
      }, function (error) {
        if (seq !== state.loadSeq) return;
        state.binned = [];
        if (error && error.status === 423) {
          // The PC's own refusal while the lists are hidden (a browser's
          // direct read, or a backend that already knows): the same hidden
          // state as a hidden marker, never an error that keeps old rows.
          state.meta = { undo_minutes: undoMinutes(undefined), hidden: true };
          paint();
          return;
        }
        var why = String((error && error.message) || error);
        state.error = /404|405/.test(why)
          ? "this PC's Atlas is older and deletes a chat at once, so there is nothing to bring back"
          : why;
        paint();
      });
    }

    function load() {
      state.error = "";
      if (state.deleted) return loadDeleted(++state.loadSeq);
      announce(state.archived ? "Reading your archived chats…" : "Reading your chats…");
      // Which list this read is for. The owner can switch chips while it runs;
      // the answer then belongs to the list that is no longer on screen, so it
      // is dropped (2026-10-29).
      var seq = ++state.loadSeq;
      var archived = state.archived;
      var path = "/api/history?limit=" + MAX_ROWS + (archived ? "&archived=1" : "");
      return Promise.all([
        readJson(path),
        readJson("/api/history/tags").catch(function () {
          // Tags are a newer route than History (2026-09-30): a PC that
          // cannot answer it still lists chats, just with no sections.
          return { tags: [] };
        }),
      ]).then(function (answers) {
        if (seq !== state.loadSeq) return;
        var list = answers[0] && typeof answers[0] === "object" ? answers[0] : {};
        var tags = answers[1] && typeof answers[1] === "object" ? answers[1] : {};
        // A hidden marker keeps no rows and no tag names in memory, even if
        // a body somehow carried them along. The paint below says hidden.
        var hidden = list.hidden === true;
        state.list = hidden ? [] : (Array.isArray(list.conversations) ? list.conversations : []);
        state.meta = list;
        state.tags = hidden ? [] : (Array.isArray(tags.tags) ? tags.tags : []);
        paint();
      }, function (error) {
        if (seq !== state.loadSeq) return;
        state.list = [];
        state.tags = [];
        state.error = String((error && error.message) || error);
        paint();
      });
    }

    function refresh() {
      if (state.busy) {
        // A filter click, a write or another open while a read is running: run
        // once more when it finishes rather than swallow the request.
        state.reload = true;
        return Promise.resolve();
      }
      state.busy = true;
      return load().then(function () {
        state.busy = false;
        if (state.reload) {
          state.reload = false;
          return refresh();
        }
      }, function () {
        state.busy = false;
        if (state.reload) {
          state.reload = false;
          return refresh();
        }
      });
    }

    /* ---- the paint ---- */

    function sections() {
      return buildSections(state.list, state.tags, {
        now: Math.floor(Date.now() / 1000),
        current: state.current || (typeof talk.current === "function" ? talk.current() : ""),
        query: state.query,
        sort: state.sort,
        expanded: state.expanded,
        cap: CAP,
        archived: state.archived,
      });
    }

    /** One chat's time as the `datetime` a `<time>` wants (ISO 8601), or ""
     *  for a chat with no time of its own - a `<time>` with no datetime would
     *  be a date invented by the page. */
    function isoOf(seconds) {
      var n = num(seconds, 0);
      if (!(n > 0)) return "";
      var d = new Date(n * 1000);
      return isFinite(d.getTime()) ? d.toISOString() : "";
    }

    /**
     * ONE row: a `<div role="listitem">` holding TWO SIBLING buttons - the chat
     * and its `...` - never a button inside a button (the Gemini ruling of
     * 2026-10-27): a nested button is invalid, a keyboard cannot reach it the
     * way a button should be reached, and a click on it reads as a click on the
     * row. Two siblings means Tab stops on the chat and then on its menu, and
     * Space on either is that button's own Space - which is what lets the
     * page's push-to-talk key bail out for `#history-sidebar` safely.
     */
    function rowItem(row) {
      var item = el("div", "hh-item");
      item.setAttribute("role", "listitem");
      var button = el("button", "hh-open");
      button.type = "button";
      button.setAttribute("data-id", row.id);
      var label = row.title + (row.ageLong ? ", " + row.ageLong : "");
      if (row.pinned) label += ", pinned";
      if (row.archived) label += ", archived";
      button.setAttribute("aria-label", label);
      button.appendChild(icon(ICON_KINDS.indexOf(row.kind) >= 0 ? row.kind : "chat"));
      button.appendChild(el("span", "hh-t", row.title));
      // A real <time>: the short words for the eye ("7d"), the ISO moment for
      // anything reading the markup, the long words on hover. Hidden from a
      // screen reader because the row's own name already says the age, and a
      // clock that is ahead of the PC is clamped by `ageWords`, so no row can
      // say "in 3 minutes".
      var age = el("time", "hh-age", row.age);
      var when = isoOf(row.updated);
      if (when) age.setAttribute("datetime", when);
      if (row.ageLong) age.setAttribute("title", row.ageLong);
      age.setAttribute("aria-hidden", "true");
      button.appendChild(age);
      if (row.current) button.setAttribute("aria-current", "true");
      button.addEventListener("click", function () {
        openChat(row);
      });
      button.addEventListener("contextmenu", function (event) {
        event.preventDefault();
        openMenu(row, dots);
      });
      var dots = el("button", "hh-dots");
      dots.type = "button";
      dots.setAttribute("aria-label", "More for " + row.title);
      dots.setAttribute("aria-haspopup", "menu");
      dots.setAttribute("aria-expanded", "false");
      dots.appendChild(icon("more"));
      dots.addEventListener("click", function (event) {
        event.stopPropagation();
        openMenu(row, dots);
      });
      item.appendChild(button);
      item.appendChild(dots);
      return item;
    }

    /** Recently deleted, drawn: each chat's title, the time it has left, and
     *  Restore. Nothing here opens a chat - it is not in your chats until it
     *  is restored. */
    function paintDeleted() {
      if (state.error) {
        announce("Recently deleted could not be read: " + state.error);
        return;
      }
      // The PC's own redaction (or its 423) held the list back: draw the
      // same "hidden" line as the regular list and NOTHING else. The rows
      // are dropped here too, so a repaint can never put back a title an
      // earlier read left in memory (audit finding H-3, 2026-12-31).
      if (state.meta && state.meta.hidden === true) {
        state.binned = [];
        announce(HISTORY_HIDDEN);
        return;
      }
      var minutes = state.meta ? state.meta.undo_minutes : 10;
      var rowsShown = state.binned.filter(function (r) {
        return !state.query || String(r.title || "").toLowerCase().indexOf(state.query.toLowerCase()) >= 0;
      });
      if (!rowsShown.length) {
        announce(state.query ? "No recently deleted chat has that in its name." : deletedEmpty(minutes));
        return;
      }
      announce(rowsShown.length + (rowsShown.length === 1 ? " chat" : " chats") +
        " can still be brought back.");
      var list = el("div", "hh-rows");
      list.setAttribute("role", "list");
      rowsShown.forEach(function (r) {
        var item = el("div", "hh-item hh-binned");
        item.setAttribute("role", "listitem");
        item.style.padding = "4px 2px 4px 7px";
        item.style.gap = "6px";
        var title = String(r.title || "(no title)");
        var name = el("span", "hh-t", title);
        var left = el("span", "hh-age", timeLeft(r.seconds_left));
        // The chips' own look, sized to its words: no new stylesheet rule, so
        // the page's CSS (and its hashes) stay exactly as they are.
        var back = el("button", "hh-filt hh-restore", ACTION_LABELS.restore);
        back.type = "button";
        back.style.flex = "0 0 auto";
        back.style.marginLeft = "6px";
        back.setAttribute("data-id", r.id);
        back.setAttribute("aria-label", ACTION_LABELS.restore + " " + title + ", " + timeLeft(r.seconds_left));
        back.addEventListener("click", function () {
          back.disabled = true;
          act("restore", r.id, null).then(function (ok) {
            if (!ok) back.disabled = false;
          });
        });
        item.appendChild(name);
        item.appendChild(left);
        item.appendChild(back);
        list.appendChild(item);
      });
      body.appendChild(list);
    }

    function paint() {
      paintSort();
      paintFilters();
      body.textContent = "";
      if (state.deleted) {
        paintDeleted();
        return;
      }
      var groups = sections();
      var total = countRows(groups);
      // The archived list says why its rows do not open: archiving is a
      // reversible putting-away, and carrying one on is a deliberate Unarchive
      // (the same sentence the Brain's History tab says).
      if (state.archived) {
        body.appendChild(el("div", "hh-note-block", ARCHIVED_NOT_CONTINUED));
      }

      if (state.error) {
        announce(
          (state.archived ? "Your archived chats" : "Your chats") + " could not be read: " + state.error
        );
      } else if (state.meta && state.meta.hidden === true) {
        // The PC's own redaction: Windows Hello has not been given, so there
        // is nothing here to show and the panel says so rather than a blank.
        announce(HISTORY_HIDDEN);
      } else if (state.meta && (state.meta.enabled === false || state.meta.recording === false)) {
        announce(
          text(state.meta.why_not) ||
            "Chat history is off on this PC, so nothing new is being kept. What is already kept is " +
              "listed here."
        );
      } else if (!groups.length) {
        announce(
          state.archived
            ? (state.query ? "No archived chat has that in its name." : "No chats are archived on this PC.")
            : state.query ? "No chat has that in its name." : "No chats are kept on this PC yet."
        );
      } else if (state.archived) {
        announce(
          total + (total === 1 ? " archived chat." : " archived chats.") +
            " Archived chats are not carried on from here."
        );
      } else {
        announce(total + (total === 1 ? " chat" : " chats") + " on this PC.");
      }

      groups.forEach(function (section) {
        var wrap = el("div", "hh-sec");
        wrap.setAttribute("data-open", section.open ? "1" : "0");
        wrap.setAttribute("data-key", section.key);
        var headBtn = el("button", "hh-head");
        headBtn.type = "button";
        headBtn.setAttribute("aria-expanded", section.open ? "true" : "false");
        headBtn.setAttribute(
          "aria-label",
          section.title + ", " + section.count + (section.count === 1 ? " chat" : " chats") +
            (section.open ? "" : ", collapsed")
        );
        var caret = icon("chevron", "hh-caret");
        headBtn.appendChild(caret);
        if (section.kind === "tag") {
          var dot = el("span", "hh-tagdot");
          dot.style.background = tagDots(section.colour);
          dot.setAttribute("aria-hidden", "true");
          headBtn.appendChild(dot);
        } else {
          headBtn.appendChild(icon(section.icon));
        }
        headBtn.appendChild(el("span", "hh-name", section.title));
        headBtn.appendChild(el("span", "hh-count", String(section.count)));
        headBtn.addEventListener("click", function () {
          var open = section.open;
          if (open) state.expanded[section.key] = false;
          else delete state.expanded[section.key];
          lsSet(LS_COLLAPSED, JSON.stringify(state.expanded));
          paint();
          // paint() empties #hh-body, so the header that was just pressed no
          // longer exists and the keyboard would drop to the top of the page.
          // Put it back on the SAME section's header (the Gemini ruling of
          // 2026-10-27: this panel's own repaint never loses the keyboard).
          var again = body.querySelector(
            '.hh-sec[data-key="' + section.key + '"] .hh-head'
          );
          if (again && again.focus) again.focus();
        });
        wrap.appendChild(headBtn);

        // A list of `div[role="listitem"]` rows, not an <ul> of buttons: the
        // listitem is what a screen reader announces, and it holds the chat's
        // own button beside its menu button (see `rowItem`).
        var rows = el("div", "hh-rows");
        rows.setAttribute("role", "list");
        section.rows.forEach(function (row) {
          rows.appendChild(rowItem(row));
        });
        wrap.appendChild(rows);
        // "Show N more sessions" is a CONTROL beside the list, not a row in
        // it: a `role="list"` may hold only listitems, so a button inside one
        // is both invalid markup and read out as if it were a chat.
        if (section.more > 0) {
          var more = el("button", "hh-more");
          more.type = "button";
          more.textContent = "Show " + section.more + " more session" + (section.more === 1 ? "" : "s");
          // How many rows this section is showing now: the first NEW one is at
          // that index after the repaint, and it is where focus goes.
          var shownBefore = section.rows.length;
          more.addEventListener("click", function () {
            state.expanded[section.key] = true;
            // "Show more" is a one-off expansion: it is remembered only for
            // this visit, so a section does not quietly become unbounded on
            // every open. Collapsing and expanding again restores the cap.
            state.expanded["!" + section.key] = true;
            lsSet(LS_COLLAPSED, JSON.stringify(pickRemembered(state.expanded)));
            paint();
            // Focus the FIRST chat the click revealed, so a keyboard user lands
            // where the new rows begin instead of back at the top of them (the
            // Gemini ruling of 2026-10-27).
            var sec = body.querySelector('.hh-sec[data-key="' + section.key + '"]');
            var items = sec ? sec.querySelectorAll(".hh-item .hh-open") : [];
            var target = items[shownBefore] || items[items.length - 1];
            if (target && target.focus) target.focus();
          });
          wrap.appendChild(more);
        }
        body.appendChild(wrap);
      });
    }

    /** Forget every title this panel holds and re-read when it is open.
     *  The lock's own events (`private-hidden` when a Show ends,
     *  `security-changed` when the setting changes) mean the next read is
     *  hidden; clearing first is the rule the Galaxy, Reminders and Calendar
     *  panels keep, so a title already drawn never outlives the lock. */
    function forgetTitles() {
      // Invalidate any read already in flight, so a response that began before
      // the lock cannot repaint the rows after this point.
      state.loadSeq += 1;
      state.list = [];
      state.binned = [];
      state.tags = [];
      state.meta = { hidden: true };
      state.error = "";
      body.textContent = "";
      // The pick-up offer and an open row menu live outside this panel's
      // `body`; clear them too, and cancel an in-flight pick-up read.
      pickUpSeq++;
      clearPickUp();
      closeMenu(false);
      announce(HISTORY_HIDDEN);
      if (state.open) refresh();
    }

    /** Only the COLLAPSED flags are remembered across restarts; a one-off
     *  "Show N more" expansion is not. */
    function pickRemembered(expanded) {
      var out = {};
      Object.keys(expanded).forEach(function (key) {
        if (key.charAt(0) === "!") return;
        out[key] = expanded[key];
      });
      return out;
    }

    /* ---- the writes ---- */

    function invoke(command, args) {
      var tauri = root.__TAURI__;
      if (tauri && tauri.core && typeof tauri.core.invoke === "function") {
        return tauri.core.invoke(command, args);
      }
      // A browser: the page talks to the backend itself, exactly as the rest
      // of this page does. The route each action is the one the PC documents,
      // and the body comes from `history-actions.js` - the same module the
      // Brain's window reads its words from, so the two cannot drift.
      var paths = {
        pin: "/api/history/pin",
        tag: "/api/history/tag",
        archive: "/api/history/archive",
        rename: "/api/conversations/rename",
        merge: "/api/conversations/merge",
        unmerge: "/api/conversations/unmerge",
        restore: "/api/conversations/restore",
        delete: "/api/conversations/clear",
      };
      var body = actBody(args.action, args.id,
        args.action === "pin" ? args.pinned
          : args.action === "archive" ? args.archived
            : args.action === "rename" ? args.title
              : args.action === "merge" ? args.other
                : args.action === "tag" ? args.tag : null);
      if (!body || !paths[args.action]) {
        return Promise.reject(new Error("That was not a change this window can send."));
      }
      return root.fetch(paths[args.action], {
        method: "POST",
        cache: "no-store",
        headers: { "Content-Type": "application/json", "X-Jarvis-Client": "hud" },
        body: JSON.stringify(body),
      }).then(function (res) {
        if (!res || !res.ok) {
          // The PC's own sentence when it sent one (a rename's refusals are
          // plain words: the crisis title, a chat that is gone, App lock).
          return res && typeof res.json === "function"
            ? res.json().then(function (out) {
              var said = out && typeof out.message === "string" ? out.message : "";
              throw new Error(said || "the PC answered " + res.status);
            }, function () {
              throw new Error("the PC answered " + ((res && res.status) || "nothing"));
            })
            : Promise.reject(new Error("the PC answered nothing"));
        }
        return res.json();
      });
    }

    function act(action, id, value) {
      var args = actArgs(action, id, value);
      if (!args) {
        announce("That was not a change this window can send.");
        return Promise.resolve(false);
      }
      announce("Saving…");
      return invoke("hud_history_act", args).then(function (result) {
        if (action === "delete" && result && result.waiting === true) {
          // The PC raised its approval card: the chat is NOT deleted yet, so
          // say so, keep the row, and never start a new chat for it.
          announce("Waiting for your OK on the approval card. The chat stays until you approve it.");
          refresh();
          followDelete(id);
          return false;
        }
        var said = action === "pin" ? (value ? "Pinned." : "Unpinned.")
          : action === "archive" ? (value ? ARCHIVE_DONE : UNARCHIVE_DONE)
            : action === "rename" && result && typeof result.title === "string"
              ? renameDone(result.title, result.was)
              : action === "merge" ? mergeDone(result && result.title)
                : action === "unmerge" ? UNMERGE_DONE
                  : action === "restore" ? restoreDone(result && result.title)
                    : "Saved.";
        // Archiving the chat this window is IN must not leave the next message
        // filed into a chat the live list no longer shows: start a fresh
        // conversation, as the delete path already does. Unarchiving one is
        // the owner putting it back, so it is said and nothing else happens.
        // A merge archives the chat this window may be in, so it is the same
        // case: the window moves on rather than write into an archived chat.
        var resetCurrent = (action === "archive" && value === true && state.current === id) ||
          (action === "merge" && (state.current === id || state.current === value)) ||
          (action === "unmerge" && state.current === id);
        return refresh().then(function () {
          if (resetCurrent && typeof talk.newChat === "function") {
            // The chat this window was in has just been put away. Start a fresh
            // conversation rather than keep filing new messages into a chat the
            // live list no longer shows (the delete path does the same); the
            // archived chat itself is untouched and waits under Archived.
            talk.newChat();
            state.current = typeof talk.current === "function" ? talk.current() : "";
            paint();
            announce(action === "archive" ? ARCHIVE_CURRENT_DONE
              : said + " This window started a new conversation.");
            return true;
          }
          announce(said);
          return true;
        });
      }, function (error) {
        announce(String((error && error.message) || error));
        return false;
      });
    }

    var deleteAsk = createDeleteAsk(readJson, function (ms) {
      return new Promise(function (done) { root.setTimeout(done, ms); });
    });

    /** The chat this window is really in: the page's own answer, because a new
     *  chat started there does not pass through this panel. */
    function inChat() {
      var page = root.hudHistoryHost || null;
      return typeof talk.current === "function" ? talk.current()
        : page && typeof page.current === "function" ? page.current() : "";
    }

    /** The chat on screen was deleted: a fresh one, and it is said. */
    function leaveDeleted() {
      newChat();
      var page = root.hudHistoryHost || null;
      if (page && typeof page.sayDeleted === "function") page.sayDeleted();
      announce("That chat was deleted, so this is a new one.");
      refresh();
    }

    /** A delete asked for here, followed until its card is answered. Then the
     *  other windows are told (the Brain leaves the same note), and this one
     *  moves on if it is in that chat. */
    function followDelete(id) {
      deleteAsk.follow(id).then(function (gone) {
        if (gone === null) return;
        if (!gone) {
          announce("That chat was not deleted.");
          refresh();
          return;
        }
        lsSet(CHAT_GONE_KEY, JSON.stringify({ ids: [id], at: Date.now() }));
        if (inChat() === id) { leaveDeleted(); return; }
        announce("Deleted from this PC.");
        refresh();
      });
    }

    /** Deleted in the Brain or on the phone while this window was away? */
    function checkOnScreen() {
      var id = inChat();
      deleteAsk.wasDeleted(id).then(function (gone) {
        if (gone && inChat() === id) leaveDeleted();
      });
    }

    function openChat(row) {
      // An archived chat is not opened or carried on by accident (2026-10-29):
      // it was put away on purpose, and the way back is Unarchive. Reading it
      // here would make the next message continue an archived conversation.
      if (row && row.archived === true) {
        announce(ARCHIVED_NOT_CONTINUED);
        return;
      }
      // The page's own host may be defined AFTER this module mounted (a stale
      // or re-ordered page), so look once more here rather than refuse a door
      // that really exists. The host's `open` is the page's own addMessage /
      // S.conversationId path - this module never invents a second chat.
      var host = root && root.hudHistoryHost ? root.hudHistoryHost : null;
      var opener = talk && typeof talk.open === "function" ? talk.open
        : host && typeof host.open === "function" ? function (c) { host.open(c); } : null;
      if (typeof opener !== "function") {
        announce("This window cannot open a chat on its own - open the Brain's History tab.");
        return;
      }
      announce("Opening…");
      readJson("/api/history/conversation?id=" + encodeURIComponent(row.id)).then(function (conv) {
        if (!conv || typeof conv !== "object") throw new Error("that chat could not be read");
        if (conv.hidden === true || conv.available === false) {
          announce(
            "Your chat history is hidden. Press Show on the Brain's History tab first."
          );
          return;
        }
        // The list row said live; the PC's own conversation answer says it has
        // been put away since (archived on the phone, or in the Brain). That is
        // still not an accidental continuation: the chat is left alone, the
        // list is read again, and Unarchive is named as the way on.
        if (conv.archived === true) {
          announce(ARCHIVED_NOT_CONTINUED);
          refresh();
          return;
        }
        state.current = text(conv.id) || row.id;
        opener(conv);
        setOpen(false);
      }, function (error) {
        announce("That chat could not be opened: " + String((error && error.message) || error));
      });
    }

    function newChat() {
      var host = root && root.hudHistoryHost ? root.hudHistoryHost : null;
      var starter = talk && typeof talk.newChat === "function" ? talk.newChat
        : host && typeof host.newChat === "function" ? function () { host.newChat(); } : null;
      if (typeof starter !== "function") {
        announce("This window cannot start a new chat on its own - open the Brain's History tab.");
        return;
      }
      starter();
      state.current = typeof talk.current === "function" ? talk.current() : "";
      setOpen(false);
    }

    /* ---- ONE chat's words, out of the panel (2026-11-15) ---- */

    /** Read ONE chat through the SAME read `openChat` makes - the History
     *  list's own `/api/history/conversation?id=`, through this page's one
     *  read path (`readJson`: Rust's `hud_get` in the desktop, an ordinary
     *  same-origin GET in a browser). It does NOT open the chat: the panel,
     *  the list and the window the owner is looking at all stay exactly as
     *  they are. A hidden list or a chat deleted since the list was read is
     *  said in the panel's own status line, in `openChat`'s own words. */
    function withTranscript(row, use) {
      readJson("/api/history/conversation?id=" + encodeURIComponent(row.id)).then(function (conv) {
        if (!conv || typeof conv !== "object") throw new Error("that chat could not be read");
        if (conv.hidden === true || conv.available === false) {
          announce("Your chat history is hidden. Press Show on the Brain's History tab first.");
          return;
        }
        use(conv);
      }).catch(function (error) {
        announce("That chat could not be read: " + String((error && error.message) || error));
      });
    }

    /** Copy ONE chat's transcript to the clipboard as plain text. `writeText`,
     *  never `write(ClipboardItem)`: there is no HTML flavour on the clipboard
     *  at all. It is the same call the answer menu's "Copy answer" makes, and
     *  the receipt is this panel's own status line, not a toast. */
    function copyChat(row) {
      announce("Reading that chat…");
      withTranscript(row, function (conv) {
        var body = transcriptText(conv);
        if (!body) {
          announce("That chat has no messages to copy.");
          return;
        }
        var clip = root.navigator && root.navigator.clipboard;
        if (!clip || typeof clip.writeText !== "function") {
          announce("This window cannot copy to the clipboard.");
          return;
        }
        clip.writeText(body).then(function () {
          announce("Copied this chat's transcript to the clipboard.");
        }, function () {
          announce("The clipboard refused the copy.");
        });
      });
    }

    /** Export ONE chat's transcript as Markdown into the owner's Downloads
     *  folder. The file is written by the PC, not by this page: the page has
     *  no file access at all, so it hands the PC the name and the text and
     *  `hud_history_export` writes ONE `*.md` file inside Downloads (it
     *  refuses a path and NEVER overwrites - a second export of the same
     *  chat gets " (2)", then " (3)") and answers with the full path, which
     *  is what the status line says. In a plain browser there is no such
     *  command, and the item says so instead of pretending. */
    function exportChat(row) {
      var tauri = root.__TAURI__;
      if (!(tauri && tauri.core && typeof tauri.core.invoke === "function")) {
        announce("Saving a chat to a file needs the Atlas desktop app. Copy works here.");
        return;
      }
      announce("Reading that chat…");
      withTranscript(row, function (conv) {
        var name = exportFileName(text(conv.title) || text(row.title),
          text(conv.id) || text(row.id));
        announce("Saving…");
        invoke("hud_history_export", { name: name, markdown: transcriptMarkdown(conv) })
          .then(function (out) {
            var saved = out && typeof out === "object" ? text(out.saved) : "";
            announce(saved ? "Exported to " + saved : "Exported.");
          }, function (error) {
            announce("That chat could not be exported: " +
              String((error && error.message) || error));
          });
      });
    }

    /* ---- the row menu ---- */

    /** Shut the row menu. `focusBack` puts the keyboard back on the `...` that
     *  opened it - which is what Escape does (the Gemini ruling of 2026-10-27):
     *  a menu that closes and drops focus at the top of the document loses a
     *  keyboard user's place. A close by clicking elsewhere leaves focus where
     *  the click went. */
    function closeMenu(focusBack) {
      menu.hidden = true;
      if (state.menuAnchor) state.menuAnchor.setAttribute("aria-expanded", "false");
      var anchor = state.menuAnchor;
      state.menu = null;
      state.menuAnchor = null;
      if (focusBack && anchor && anchor.focus) anchor.focus();
    }

    function menuItem(words, glyph, danger) {
      var item = el("button");
      item.type = "button";
      item.setAttribute("role", "menuitem");
      if (danger) item.setAttribute("data-danger", "1");
      item.appendChild(icon(glyph));
      item.appendChild(el("span", "hh-mtext", words));
      return item;
    }

    /** Beside the row it belongs to, kept on screen. The panel is 304px and
     *  the menu 190px, so it opens to the RIGHT of the row and is pulled
     *  back in on a narrow window. */
    function place(box, anchor) {
      var rect = anchor && anchor.getBoundingClientRect
        ? anchor.getBoundingClientRect()
        : { right: 300, top: 80 };
      var width = 190;
      var left = Math.min(rect.right + 4, (root.innerWidth || 1280) - width - 8);
      var top = Math.min(rect.top, (root.innerHeight || 800) - 360);
      box.style.left = Math.max(4, left) + "px";
      box.style.top = Math.max(4, top) + "px";
      box.hidden = false;
    }

    function openMenu(row, anchor) {
      // One menu at a time: a second `...` closes the first before opening its
      // own, and the first one's button forgets it was expanded.
      if (state.menuAnchor) state.menuAnchor.setAttribute("aria-expanded", "false");
      menu.textContent = "";

      // The archived list's own menu (2026-10-29): the way on is Unarchive,
      // then Delete, which still asks its question. No Open - an archived chat
      // is not opened or carried on from here - and no pin/move, which belong
      // to the live list this chat is not in.
      if (row.archived === true) {
        var un = menuItem(labelFor("archive", row.pinned, true), "archive");
        un.addEventListener("click", function () {
          closeMenu(false);
          act("archive", row.id, false);
        });
        // An archived chat is still the owner's chat: reading it out (Export)
        // or copying it changes nothing, so both stay on its menu. They are
        // the same two functions the live menu calls - one read, one file
        // writer and one clipboard call for both lists.
        var expArch = menuItem(ACTION_LABELS.export, "download");
        expArch.addEventListener("click", function () {
          askExport(row, anchor);
        });
        var copyArch = menuItem(ACTION_LABELS.copy, "copy");
        copyArch.addEventListener("click", function () {
          closeMenu(false);
          copyChat(row);
        });
        var sepArch = el("div", "hh-sep");
        var delArch = menuItem(ACTION_LABELS.delete, "close", true);
        delArch.addEventListener("click", function () {
          askDelete(row, anchor);
        });
        var addArch = menuItem(ACTION_LABELS.newChat, "plus");
        addArch.addEventListener("click", function () {
          closeMenu(false);
          newChat();
        });
        menu.appendChild(un);
        menu.appendChild(expArch);
        menu.appendChild(copyArch);
        menu.appendChild(sepArch);
        menu.appendChild(delArch);
        menu.appendChild(addArch);
        place(menu, anchor);
        state.menu = row.id;
        state.menuAnchor = anchor;
        if (anchor && anchor.setAttribute) anchor.setAttribute("aria-expanded", "true");
        var firstArch = menu.querySelector("button");
        if (firstArch) firstArch.focus();
        return;
      }

      var open = menuItem(ACTION_LABELS.open, "chat");
      open.addEventListener("click", function () {
        closeMenu(false);
        openChat(row);
      });
      var pin = menuItem(labelFor("pin", row.pinned), "pin");
      pin.addEventListener("click", function () {
        closeMenu(false);
        act("pin", row.id, !row.pinned);
      });
      // Rename (2026-12-12): opens a one-line box in this same menu, filled
      // with the chat's title. It changes only the name, so it asks no
      // question; the answer says the old name, so it can be put back.
      var renameItem = menuItem(ACTION_LABELS.rename, "pencil");
      renameItem.addEventListener("click", function () {
        askRename(row, anchor);
      });
      // Merge (2026-12-12): pick ONE other chat, answer one question, and the
      // two become one new chat; both originals are archived, never deleted.
      // A chat a merge made offers Undo merge instead, which needs no
      // question - it only puts things back.
      var mergeItem = null;
      if (row.merged) {
        mergeItem = menuItem(ACTION_LABELS.unmerge, "archive");
        mergeItem.addEventListener("click", function () {
          closeMenu(false);
          act("unmerge", row.id, null);
        });
      } else if (row.mergeable) {
        mergeItem = menuItem(ACTION_LABELS.merge, "folder");
        mergeItem.setAttribute("aria-haspopup", "menu");
        mergeItem.addEventListener("click", function () {
          askMerge(row, anchor);
        });
      }
      var move = menuItem(ACTION_LABELS.move, "folder");
      move.setAttribute("aria-haspopup", "menu");
      move.setAttribute("aria-expanded", "false");
      var sub = el("div");
      sub.className = "hh-menu";
      sub.hidden = true;
      sub.setAttribute("role", "menu");
      var subNote = el("div", "hh-note", state.tags.length ? "One project per chat." : "No projects yet.");
      sub.appendChild(subNote);
      state.tags.forEach(function (t) {
        var pick = el("button");
        pick.type = "button";
        pick.setAttribute("role", "menuitem");
        var dot = el("span", "hh-tagdot");
        dot.style.background = tagDots(t.colour);
        pick.appendChild(dot);
        pick.appendChild(el("span", "hh-mtext", text(t.name) || "Tag " + t.id));
        if (row.tag_id === num(t.id)) pick.setAttribute("aria-current", "true");
        pick.addEventListener("click", function () {
          closeMenu(false);
          act("tag", row.id, num(t.id));
        });
        sub.appendChild(pick);
      });
      var none = el("button");
      none.type = "button";
      none.setAttribute("role", "menuitem");
      none.appendChild(icon("inbox"));
      none.appendChild(el("span", "hh-mtext", ACTION_LABELS.noTag));
      none.addEventListener("click", function () {
        closeMenu(false);
        act("tag", row.id, null);
      });
      sub.appendChild(none);
      move.addEventListener("click", function () {
        sub.hidden = !sub.hidden;
        move.setAttribute("aria-expanded", sub.hidden ? "false" : "true");
      });
      // Export and Copy (2026-11-15, the owner: "i also want an export and
      // copy button on the sub menu of each individual chat"). Both sit above
      // Archive because both only READ the chat: neither changes, files or
      // deletes anything, and neither asks a question.
      var exportItem = menuItem(ACTION_LABELS.export, "download");
      exportItem.addEventListener("click", function () {
        askExport(row, anchor);
      });
      var copyItem = menuItem(ACTION_LABELS.copy, "copy");
      copyItem.addEventListener("click", function () {
        closeMenu(false);
        copyChat(row);
      });
      // Archive: reversible, so no question and no confirm box - it moves the
      // chat to the Archived list and the row disappears from the live one.
      var archive = menuItem(labelFor("archive", row.pinned, row.archived), "archive");
      archive.addEventListener("click", function () {
        closeMenu(false);
        act("archive", row.id, true);
      });
      var del = menuItem(ACTION_LABELS.delete, "close", true);
      del.addEventListener("click", function () {
        askDelete(row, anchor);
      });
      var sep = el("div", "hh-sep");
      var add = menuItem(ACTION_LABELS.newChat, "plus");
      add.addEventListener("click", function () {
        closeMenu(false);
        newChat();
      });

      menu.appendChild(open);
      menu.appendChild(pin);
      menu.appendChild(renameItem);
      if (mergeItem) menu.appendChild(mergeItem);
      menu.appendChild(move);
      menu.appendChild(sub);
      menu.appendChild(exportItem);
      menu.appendChild(copyItem);
      menu.appendChild(archive);
      menu.appendChild(sep);
      menu.appendChild(del);
      menu.appendChild(add);
      place(menu, anchor);
      state.menu = row.id;
      state.menuAnchor = anchor;
      if (anchor && anchor.setAttribute) anchor.setAttribute("aria-expanded", "true");
      var first = menu.querySelector("button");
      if (first) first.focus();
    }

    /* ---- rename, in the menu's own box ---- */

    /** The rename box: one line, filled with the chat's title, Save and
     *  Cancel. Enter saves and Escape cancels. A title the PC could never take
     *  (empty, over 80 characters) is said here and nothing is sent. */
    function askRename(row, anchor) {
      menu.textContent = "";
      var label = el("label", "hh-note", RENAME_LABEL);
      label.setAttribute("for", "hh-rename-input");
      var input = el("input");
      input.type = "text";
      input.id = "hh-rename-input";
      input.maxLength = TITLE_MAX;
      input.value = text(row.title) === "(no title)" ? "" : text(row.title);
      input.setAttribute("autocomplete", "off");
      input.setAttribute("spellcheck", "true");
      // Styled here, not in the page's style block, so the page's CSP hashes
      // are untouched.
      input.style.margin = "0 6px 6px";
      input.style.padding = "6px 8px";
      input.style.borderRadius = "6px";
      input.style.border = "1px solid var(--hh-hair-4)";
      input.style.background = "var(--hh-hair-3)";
      input.style.color = "var(--hh-panel-fg)";
      input.style.font = "inherit";
      var save = menuItem(ACTION_LABELS.save, "pencil");
      var cancel = menuItem(ACTION_LABELS.cancel, "close");
      function send() {
        var title = cleanTitle(input.value);
        if (title === null) {
          label.textContent = RENAME_BAD;
          input.focus();
          return;
        }
        closeMenu(false);
        if (title === text(row.title)) return;
        act("rename", row.id, title);
      }
      save.addEventListener("click", send);
      cancel.addEventListener("click", function () {
        closeMenu(true);
      });
      input.addEventListener("keydown", function (event) {
        if (event.key === "Enter") {
          event.preventDefault();
          send();
        }
      });
      menu.appendChild(label);
      menu.appendChild(input);
      menu.appendChild(save);
      menu.appendChild(cancel);
      place(menu, anchor);
      input.focus();
      if (typeof input.select === "function") input.select();
    }

    /* ---- merge, in the menu's own box ---- */

    /** The merge box: the most recent other chats that can be merged, one
     *  button each; picking one asks the one question, in the same box. */
    function askMerge(row, anchor) {
      menu.textContent = "";
      var others = (state.list || []).map(function (c) {
        return rowOf(c, Date.now() / 1000, state.current);
      }).filter(function (r) {
        return r.id && r.id !== row.id && r.mergeable && !r.archived;
      }).sort(function (a, b) {
        return b.updated - a.updated;
      }).slice(0, MERGE_CHOICES);
      menu.appendChild(el("div", "hh-note", others.length ? MERGE_PICK : MERGE_NONE));
      others.forEach(function (r) {
        var pick = menuItem(r.title, "chat");
        pick.addEventListener("click", function () {
          confirmMerge(row, r, anchor);
        });
        menu.appendChild(pick);
      });
      var cancel = menuItem(ACTION_LABELS.cancel, "close");
      cancel.addEventListener("click", function () {
        closeMenu(true);
      });
      menu.appendChild(cancel);
      place(menu, anchor);
      var first = menu.querySelector("button");
      if (first) first.focus();
    }

    function confirmMerge(row, other, anchor) {
      menu.textContent = "";
      var note = el("div", "hh-note", mergeQuestion(row.title, other.title));
      note.setAttribute("id", "hh-merge-note");
      var yes = menuItem(ACTION_LABELS.mergeGo, "folder");
      yes.setAttribute("aria-describedby", "hh-merge-note");
      yes.addEventListener("click", function () {
        closeMenu(false);
        act("merge", row.id, other.id);
      });
      var cancel = menuItem(ACTION_LABELS.cancel, "close");
      cancel.addEventListener("click", function () {
        closeMenu(true);
      });
      menu.appendChild(note);
      menu.appendChild(yes);
      menu.appendChild(cancel);
      place(menu, anchor);
      yes.focus();
    }

    /* ---- delete, with the page's own are-you-sure ---- */

    /** The delete confirm, in the menu's own box. The three sentences are the
     *  Brain's own, word for word and in its order (`history-actions.js`: the
     *  Gemini ruling of 2026-10-27 - one confirmation, both windows), only laid
     *  out for this box: there is no `window.confirm` here, because a webview
     *  may not draw one, and a dialog the page cannot see is a delete with no
     *  question at all. */
    function askDelete(row, anchor) {
      menu.textContent = "";
      var note = el(
        "div",
        "hh-note",
        DELETE_QUESTION + " " +
          deleteRemoves(state.meta && [0, 10, 60].indexOf(state.meta.undo_minutes) >= 0
            ? state.meta.undo_minutes : 0) + " " + DELETE_KEEPS_FACTS
      );
      note.setAttribute("id", "hh-del-note");
      var keep = menuItem(ACTION_LABELS.keep, "chat");
      keep.addEventListener("click", function () {
        closeMenu(true);
      });
      var yes = menuItem(ACTION_LABELS.delete, "close", true);
      yes.setAttribute("aria-describedby", "hh-del-note");
      yes.addEventListener("click", function () {
        closeMenu(false);
        act("delete", row.id, null).then(function (ok) {
          if (ok && state.current === row.id) {
            // The chat on screen has just gone: start a fresh one rather than
            // keep a dead id that the next message would be filed under.
            newChat();
          }
        });
      });
      menu.appendChild(note);
      menu.appendChild(yes);
      menu.appendChild(keep);
      place(menu, anchor);
      var first = menu.querySelector("button");
      if (first) first.focus();
    }

    /* ---- save to a file, after saying it is not encrypted ---- */

    /** History is kept encrypted; a saved file is not, so the press that
     *  writes one comes after that sentence (the owner, 2026-12-23). */
    function askExport(row, anchor) {
      menu.textContent = "";
      var note = el("div", "hh-note", EXPORT_WARNING);
      note.setAttribute("id", "hh-export-note");
      var yes = menuItem(ACTION_LABELS.export, "download");
      yes.setAttribute("aria-describedby", "hh-export-note");
      yes.addEventListener("click", function () {
        closeMenu(false);
        exportChat(row);
      });
      var no = menuItem("Cancel", "close");
      no.addEventListener("click", function () {
        closeMenu(true);
      });
      menu.appendChild(note);
      menu.appendChild(yes);
      menu.appendChild(no);
      place(menu, anchor);
      var first = menu.querySelector("button");
      if (first) first.focus();
    }

    /* ---- wiring ---- */

    railBtn.addEventListener("click", function () {
      state.opener = railBtn;
      setOpen(!state.open);
    });
    if (stripBtn) {
      // The main strip's door (2026-10-29): ONE always-visible History control
      // in every layout shell. It opens the SAME panel through the SAME
      // `setOpen` the rail icon calls - there is no second panel and no second
      // list. The button's markup lives in the page (`#hud-history-open`); its
      // click is wired here, from this external module, so the page's inline
      // script and every CSP hash stay exactly as they were.
      stripBtn.setAttribute("aria-haspopup", "dialog");
      stripBtn.setAttribute("aria-controls", panel.id);
      stripBtn.setAttribute("aria-expanded", "false");
      stripBtn.addEventListener("click", function () {
        if (state.open) {
          // Already on screen: put the keyboard where the panel starts rather
          // than close what one click just opened.
          box.focus();
          return;
        }
        state.opener = stripBtn;
        setOpen(true);
      });
    }
    chipAll.addEventListener("click", function () {
      setArchived(false);
    });
    chipArchived.addEventListener("click", function () {
      setArchived(true);
    });
    chipDeleted.addEventListener("click", function () {
      if (state.deleted) return;
      state.deleted = true;
      state.archived = false;
      paintFilters();
      refresh();
      if (box.focus) box.focus();
    });
    closeBtn.addEventListener("click", function () {
      setOpen(false);
    });
    backdrop.addEventListener("click", function () {
      setOpen(false);
    });
    if (root.addEventListener) {
      root.addEventListener("storage", function (event) {
        if (chatWasDeleted(event.key, event.newValue, inChat())) leaveDeleted();
      });
      root.addEventListener("focus", checkOnScreen);
    }
    // The lock's own events (the Brain, Reminders, Calendar and Galaxy panels
    // listen for the same two): a title on screen or in this panel's memory
    // goes the moment the private lists are hidden, before the re-read.
    var privacy = root.__TAURI__ && root.__TAURI__.event;
    if (privacy && typeof privacy.listen === "function") {
      privacy.listen("private-hidden", forgetTitles).catch(function () {});
      privacy.listen("security-changed", forgetTitles).catch(function () {});
    }
    newBtn.addEventListener("click", newChat);
    newRow.addEventListener("click", newChat);
    sortBtn.addEventListener("click", function () {
      state.sort = state.sort === "name" ? "recent" : "name";
      lsSet(LS_SORT, state.sort);
      paint();
    });
    var typing = 0;
    box.addEventListener("input", function () {
      state.query = box.value;
      if (typing) root.clearTimeout(typing);
      typing = root.setTimeout(function () {
        typing = 0;
        paint();
      }, 90);
    });
    panel.addEventListener("keydown", function (event) {
      if (event.key !== "Escape") return;
      event.stopPropagation();
      // Escape in the panel: the row menu first, then the panel itself - and
      // the second Escape puts the keyboard back on the left column's History
      // icon (the Gemini ruling of 2026-10-27).
      if (state.menu) closeMenu(true);
      else setOpen(false);
    });
    // The menu is appended to <body>, not to the panel, so its own Escape does
    // not reach the handler above: this one closes it and returns focus to the
    // `...` that opened it.
    doc.addEventListener("keydown", function (event) {
      if (event.key !== "Escape" || !state.menu) return;
      event.stopPropagation();
      closeMenu(true);
    });
    doc.addEventListener("click", function (event) {
      // The path, not `menu.contains(event.target)`: Rename, Merge, Delete and
      // Export redraw the menu in their own click handler, which takes the
      // clicked button out of the page before the click bubbles to here. The
      // path was fixed when the click was sent, so it still names the menu.
      if (state.menu && event.composedPath().indexOf(menu) >= 0) return;
      if (state.menu) closeMenu(false);
    });

    /* ---- "Offer to pick up where we left off" (2026-12-12) ---- */

    var logBox = doc.getElementById("log");
    var pickUpEl = null;
    var pickUpSeq = 0;
    var pickUpSkipped = {};

    function clearPickUp() {
      if (pickUpEl && pickUpEl.parentNode) pickUpEl.parentNode.removeChild(pickUpEl);
      pickUpEl = null;
    }

    function drawPickUp(row) {
      clearPickUp();
      if (!logBox || !logBox.parentNode || logBox.children.length) return;
      var line = doc.createElement("div");
      line.id = "pick-up-offer";
      line.setAttribute("role", "note");
      line.style.display = "flex";
      line.style.alignItems = "center";
      line.style.gap = "8px";
      line.style.margin = "4px 0 8px";
      var go = doc.createElement("button");
      go.type = "button";
      go.className = "ghost";
      go.textContent = pickUpWords(row.title);
      go.addEventListener("click", function () {
        clearPickUp();
        openChat({ id: row.id, archived: false });
      });
      var no = doc.createElement("button");
      no.type = "button";
      no.className = "ghost";
      no.textContent = "Not now";
      no.setAttribute("aria-label", "Not now - do not offer that chat again here");
      no.addEventListener("click", function () {
        pickUpSkipped[row.id] = true;
        clearPickUp();
      });
      line.appendChild(go);
      line.appendChild(no);
      logBox.parentNode.insertBefore(line, logBox);
      pickUpEl = line;
    }

    /** Offer the last chat, when this window shows an empty, new chat. Two
     *  reads; any failure, a hidden history or the switch off means no line. */
    function offerPickUp() {
      if (!logBox || logBox.children.length) return;
      var seq = ++pickUpSeq;
      readJson("/api/manner").then(function (manner) {
        if (!touchOn(manner, "pick_up")) return null;
        return readJson("/api/history?limit=3");
      }).then(function (list) {
        if (!list || seq !== pickUpSeq || logBox.children.length) return;
        if (list.hidden === true || list.available === false) return;
        var current = typeof talk.current === "function" ? text(talk.current())
          : root.hudHistoryHost && typeof root.hudHistoryHost.current === "function"
            ? text(root.hudHistoryHost.current()) : "";
        var row = pickUpRow(list.conversations, current, Math.floor(Date.now() / 1000));
        if (row && !pickUpSkipped[row.id]) drawPickUp(row);
      }).catch(function () { /* an offer that cannot be read is simply not made */ });
    }

    if (logBox && typeof root.MutationObserver === "function") {
      // The line goes the moment the chat has anything in it, and comes back
      // (once read again) whenever the chat is emptied for a new one - by New
      // chat here, the page's own shortcut or a deleted chat.
      new root.MutationObserver(function () {
        if (logBox.children.length) {
          pickUpSeq++;
          clearPickUp();
        } else {
          offerPickUp();
        }
      }).observe(logBox, { childList: true });
      offerPickUp();
    }

    mounted = {
      el: panel,
      /** The ONE way the panel is opened - the rail icon, the main strip's
       *  always-visible [History] door and `window.hudHistory.open()` all call
       *  this. A second open routine would be a second panel in disguise. */
      open: function () {
        state.opener = stripBtn || railBtn;
        setOpen(true);
      },
      close: function () {
        setOpen(false);
      },
      isOpen: function () {
        return state.open;
      },
      /** Carry on one kept chat by its id: the SAME open routine a row's
       *  click uses, so every refusal (hidden, archived, gone) is the same. */
      carryOn: function (id) {
        openChat({ id: id, archived: false });
      },
      /** Did the PC delete this chat? The page's send() asks before it carries
       *  a chat on. Never rejects, and never waits long. */
      wasDeleted: deleteAsk.wasDeleted,
      /** Re-read the PC's list. Called when the window opens and after a
       *  write; also on the page's own beat if it asks. */
      refresh: refresh,
      /** Which list is on screen: false for the live chats, true for Archived. */
      archived: function () {
        return state.archived;
      },
      /** What the panel thinks this window is in, for a test. */
      current: function () {
        return state.current;
      },
    };
    paintSort();
    paintFilters();
    return mounted;
  }

  /* ------------------------------------------------------------------ *
   * The exported half
   * ------------------------------------------------------------------ */

  var API = {
    CAP: CAP,
    MAX_ROWS: MAX_ROWS,
    UNTAGGED: UNTAGGED,
    PINNED: PINNED,
    // The words and shapes are `history-actions.js`'s (shared with the Brain);
    // passed through so a test - and the page's own push-to-talk guard - can
    // read one table instead of two.
    ACTION_LABELS: ACTION_LABELS,
    ROW_ACTIONS: ROW_ACTIONS,
    ARCHIVED: ARCHIVED,
    ARCHIVE_DONE: ARCHIVE_DONE,
    UNARCHIVE_DONE: UNARCHIVE_DONE,
    ARCHIVED_NOT_CONTINUED: ARCHIVED_NOT_CONTINUED,
    DELETE_QUESTION: DELETE_QUESTION,
    DELETE_REMOVES: DELETE_REMOVES,
    DELETE_KEEPS_FACTS: DELETE_KEEPS_FACTS,
    RENAME_LABEL: RENAME_LABEL,
    MERGE_PICK: MERGE_PICK,
    MERGE_NONE: MERGE_NONE,
    UNMERGE_DONE: UNMERGE_DONE,
    RECENTLY_DELETED: RECENTLY_DELETED,
    HISTORY_HIDDEN: HISTORY_HIDDEN,
    // Recently deleted's answer, read (audit finding H-3, 2026-12-31): pure,
    // so the Node suite holds the hidden-state check loadDeleted and
    // paintDeleted run.
    deletedView: deletedView,
    deleteRemoves: deleteRemoves,
    deletedEmpty: deletedEmpty,
    restoreDone: restoreDone,
    timeLeft: timeLeft,
    undoMinutes: undoMinutes,
    RENAME_BAD: RENAME_BAD,
    TITLE_MAX: TITLE_MAX,
    TAG_ICONS: TAG_ICONS,
    ICON_KINDS: ICON_KINDS,
    ageWords: ageWords,
    ageTitle: ageTitle,
    rowOf: rowOf,
    matches: matches,
    sortRows: sortRows,
    buildSections: buildSections,
    countRows: countRows,
    actArgs: actArgs,
    actBody: actBody,
    labelFor: labelFor,
    // The one-chat transcript helpers (2026-11-15), pure and DOM-free so the
    // Node suite can hold the very functions Export and Copy run.
    transcriptText: transcriptText,
    transcriptMarkdown: transcriptMarkdown,
    exportFileName: exportFileName,
    glyphPath: glyphPath,
    tagDots: tagDots,
    chatWasDeleted: chatWasDeleted,
    createDeleteAsk: createDeleteAsk,
    // "Offer to pick up where we left off" (2026-12-12), pure.
    touchOn: touchOn,
    pickUpRow: pickUpRow,
    pickUpWords: pickUpWords,
    mount: mount,
    /** Open the ONE panel through the ONE open routine - what the main strip's
     *  always-visible [History] door calls, and what a test can call instead of
     *  reaching for the DOM. False when the panel is not mounted (no rail). */
    open: function () {
      if (!mounted || typeof mounted.open !== "function") return false;
      mounted.open();
      return true;
    },
    /** Carry on one kept chat (the page's "Carry on the last chat"). False
     *  when the panel is not mounted. */
    carryOn: function (id) {
      if (!mounted || typeof mounted.carryOn !== "function" || !text(id)) return false;
      mounted.carryOn(text(id));
      return true;
    },
    /** Is the sidebar on screen? The page's Space push-to-talk asks this: while
     *  it is open, Space belongs to the panel and must never start the mic. */
    isOpen: function () {
      return !!(mounted && mounted.isOpen && mounted.isOpen());
    },
  };
  root.hudHistory = API;

  /* In the page, mount on the first moment the rail exists. The page's own
   * host (`window.hudHistoryHost`) is defined by its last script, which runs
   * before DOMContentLoaded - so by the time this fires, Open and New chat
   * are wired. Without a host the panel still lists and tidies. */
  function autoMount() {
    if (!root.document || !root.document.getElementById) return;
    if (!root.document.getElementById("rail-toolbar")) return;
    mount(root.hudHistoryHost || null);
  }

  if (typeof root.document !== "undefined" && root.document && root.document.getElementById) {
    if (root.document.readyState === "loading") {
      root.document.addEventListener("DOMContentLoaded", autoMount, { once: true });
    } else {
      autoMount();
    }
  }
})(typeof window !== "undefined" ? window : globalThis);
