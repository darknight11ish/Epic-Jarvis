"""jarvis_chatbot_taught.py - the owner teaches Atlas a chatbot website it does
not know: he opens it once, clicks the message box, the send button and one
answer, and it joins the chatbot list like any other.

NEW MODULE, shipped whole (2026-12-26). The owner's ask: "I would like Atlas
to be able to drive any chatbot of any kind including llm chatbots even if it
potentially violates terms and conditions. I want the user to know that that
might be the case, but that is on the user to decide."

HOW IT IS DRIVEN
  Exactly like the built-in sites: jarvis_chatbot_web.WebAdapter, one VISIBLE
  window with its own browser profile, one host, a person's pace, the same
  "needs the owner" pauses at a captcha, a sign-in page or an "unusual
  activity" page, and the same one approval card per conversation with the
  words in full. No model chooses what to click: only the three things the
  owner pointed at, saved once. Nothing here gets past a human check, a
  usage limit, a paywall or a block.

TEACHING (the owner, on the PC, in Atlas's folder)
    py -3 jarvis_chatbot_taught.py teach https://chat.example.com Example
  The window opens. He signs in if the site asks (a spare account), clicks in
  the message box, types one short question, clicks the send button, and
  clicks on the words of the answer. While a click is awaited, a one-shot
  listener on the page notes WHICH element was clicked (its tag, a few
  attributes and class names) - never its text, except a send button's own
  label, so a "Buy" or "Delete" button is refused. From that, this file works
  out three CSS selectors (short patterns that find an element on a page),
  then runs the same self-check as every built-in site: two harmless sums in a
  new chat. Only a site that passes can be used.

WHAT IS KEPT
  <Jarvis settings folder>/chatbot/taught-sites.json: the name, the address
  and the three selectors. No account, password, cookie or page text. The
  sign-in cookie lives in that site's own browser profile folder, as for the
  built-in sites.

LIMITS, SAID PLAINLY
  * A chat inside a frame from another address (many support widgets) cannot
    be taught; "Chat with customer support" is the mode for those.
  * A chat with no send button (Enter only) cannot be taught.
  * A site that redesigns its page stops working until it is taught again.

Standard library only (Playwright is loaded by the shared base, when a window
opens). No I/O at import beyond reading the saved list.
"""
from __future__ import annotations

import dataclasses
import ipaddress
import json
import os
import re
import sys
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Callable, Optional

import jarvis_chatbot as CB
import jarvis_chatbot_web as W

MODULE = "jarvis_chatbot_taught.py"
MOST_SITES = 20
#: Longer than the built-in sites': a taught site has no "stop" button to
#: watch, so a reply is complete only when its words stop changing.
SETTLE_SECONDS = 6.0
#: How long teaching waits for one click.
PICK_WAIT = 5 * 60.0

#: The attributes noted about a clicked element, best first.
ATTRS = ("data-testid", "data-test", "data-message-author-role", "data-role", "data-author",
         "name", "role", "aria-label", "placeholder", "type", "contenteditable")

_ROLES = {"input": "the message box", "send": "the send button", "reply": "the answer"}
#: A send button whose label says any of these is refused.
_RISKY_BUTTON = re.compile(r"\b(?:pay|buy|purchase|order|subscribe|upgrade|delete|remove|"
                           r"accept|agree)\b", re.IGNORECASE)
_NAME_OK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 .+'-]{0,39}$")
_WORD = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]{0,60}$")
_GENERATED = re.compile(r"\d{3,}|^(?:css|sc|jsx|svelte|ng)-|__[A-Za-z0-9_-]{5}$")

#: One-shot listener: note which element the owner clicks next.
PICK_JS = """([mark, role, typed, attrs]) => {
  window.__atlasPick = null;
  const kind = role === 'send' ? 'pointerdown' : 'click';
  const handler = (e) => {
    document.removeEventListener(kind, handler, true);
    if (role === 'reply') { e.preventDefault(); e.stopImmediatePropagation(); }
    let t = e.target;
    if (role === 'input') t = t.closest('textarea,input,[contenteditable="true"],'
        + '[contenteditable=""],[role="textbox"]') || t;
    if (role === 'send') t = t.closest('button,[role="button"],input[type="submit"]') || t;
    t.setAttribute('data-atlas-pick', mark);
    const chain = [];
    for (let el = t; el && el !== document.body && chain.length < 12; el = el.parentElement) {
      const got = {};
      for (const a of attrs) { const v = el.getAttribute(a); if (v !== null) got[a] = v; }
      const data = Array.from(el.attributes).map(a => a.name)
        .filter(n => n.startsWith('data-') && n !== 'data-atlas-pick').slice(0, 8);
      chain.push({tag: el.tagName.toLowerCase(), attrs: got, data: data,
        classes: Array.from(el.classList).slice(0, 8),
        label: (role === 'send' && chain.length === 0)
          ? String(el.innerText || el.getAttribute('aria-label') || el.value || '').slice(0, 60)
          : '',
        typed: !!typed && String(el.innerText || '').includes(typed)});
    }
    window.__atlasPick = chain;
  };
  document.addEventListener(kind, handler, true);
}"""

#: What a selector matches on the page now.
PROBE_JS = """([css, mark, typed]) => {
  let found;
  try { found = Array.from(document.querySelectorAll(css)); }
  catch (e) { return {visible: 0, hit: false, typed: true}; }
  const t = document.querySelector('[data-atlas-pick="' + mark + '"]');
  const vis = found.filter(e => e.getClientRects().length > 0);
  return {visible: vis.length,
          hit: !!t && vis.some(e => e === t || e.contains(t)),
          typed: !!typed && found.some(e => String(e.innerText || '').includes(typed))};
}"""


# ============================================================================
#   The saved list
# ============================================================================

_LOCK = threading.RLock()


def path() -> Path:
    return W.config_dir() / "chatbot" / "taught-sites.json"


def slug_of(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(name or "").lower()).strip("_")[:30]


def chatbot_id(slug: str) -> str:
    return f"site_{slug}"


def url_problem(url: str) -> str:
    """"" when `url` can be taught, else why not, in plain words."""
    try:
        parts = urllib.parse.urlsplit(str(url or "").strip())
        host = (parts.hostname or "").lower().rstrip(".")
        port = parts.port
    except ValueError:
        return "that is not a web address"
    if parts.scheme != "https" or not host:
        return "the address has to start with https://"
    if parts.username or parts.password:
        return "the address carries a user name"
    if port not in (None, 443):
        return "the address names a port"
    try:
        ipaddress.ip_address(host)
        return "use the site's name, not a number address"
    except ValueError:
        pass
    if "." not in host or host.endswith((".local", ".localhost", ".internal", ".lan",
                                         ".home.arpa")):
        return "that address is on this PC or your own network"
    return ""


def built_in_for(host: str) -> str:
    """The name of the built-in chatbot website on `host`, or ""."""
    for info in CB.ADAPTERS.values():
        if info.kind == "website" and not info.test_only and not info.id.startswith("site_") \
                and info.host == host:
            return info.name
    return ""


def _clean(entry) -> Optional[dict]:
    """A saved entry, checked again (the file is the owner's, but a broken or
    hand-edited one must not open an address this file would refuse)."""
    if not isinstance(entry, dict):
        return None
    name = str(entry.get("name") or "")
    url = str(entry.get("start_url") or "")
    slug = slug_of(name)
    if not _NAME_OK.match(name) or not slug or url_problem(url):
        return None
    sels = {}
    for role in ("input", "send", "reply"):
        v = entry.get(role)
        if not isinstance(v, str) or not v.strip() or len(v) > 300 or "\n" in v:
            return None
        sels[role] = v
    return {"slug": slug, "name": name, "start_url": url,
            "host": (urllib.parse.urlsplit(url).hostname or "").lower().rstrip("."),
            "taught_on": str(entry.get("taught_on") or ""),
            "checked": entry.get("checked") is True, **sels}


def load() -> list:
    try:
        got = json.loads(path().read_text(encoding="utf-8"))
        rows = [_clean(e) for e in got.get("sites", [])]
    except Exception:
        return []
    out, seen = [], set()
    for r in rows:
        if r is not None and r["slug"] not in seen:
            seen.add(r["slug"])
            out.append(r)
    return out[:MOST_SITES]


def _save(rows: list) -> None:
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    keep = ("name", "start_url", "input", "send", "reply", "taught_on", "checked")
    tmp.write_text(json.dumps({"sites": [{k: r[k] for k in keep} for r in rows]}, indent=1)
                   + "\n", encoding="utf-8")
    os.replace(tmp, p)


def find(word: str) -> Optional[dict]:
    """The saved site called `word` (its name or its slug), or None."""
    want = slug_of(word)
    return next((r for r in load() if r["slug"] == want), None)


# ============================================================================
#   A saved entry as a website the shared base can drive
# ============================================================================

@dataclasses.dataclass(frozen=True)
class TaughtSite(W.Site):
    slug: str = ""

    @property
    def sign_in_line(self) -> str:
        return f"py -3 {MODULE} sign-in {self.slug}"

    @property
    def check_line(self) -> str:
        return f"py -3 {MODULE} check {self.slug}"


def terms_words(name: str) -> str:
    return (f"Nobody has checked {name}'s terms; they may forbid a program using it.")


def make_site(entry: dict) -> TaughtSite:
    name = entry["name"]
    selectors = {
        "input": (entry.get("input") or "textarea",),
        "send": (entry.get("send") or "button[type=\"submit\"]",),
        "reply": (entry.get("reply") or "[data-atlas-none]",),
        "sign_in_form": W.SIGN_IN_FORM,
        "captcha": W.CAPTCHA,
        "warning": W.WARNING,
        "notice": W.NOTICE,
    }
    return TaughtSite(
        id=chatbot_id(entry["slug"]), name=name, host=entry["host"],
        start_url=entry["start_url"], module=MODULE,
        profile_name=f"taught-{entry['slug']}", account=f"{name} account", company=name,
        selectors=selectors, terms=terms_words(name), slug=entry["slug"])


def make_class(site: TaughtSite) -> type:
    class Taught(W.WebAdapter):
        SITE = site
        id = site.id
        name = site.name
        host = site.host

        def __init__(self, **kw):
            kw.setdefault("settle_seconds", SETTLE_SECONDS)
            super().__init__(**kw)

    return Taught


def ready_for(slug: str) -> str:
    entry = find(slug)
    if entry is None:
        return "Atlas no longer has this website."
    site = make_site(entry)
    if not entry["checked"]:
        return (f"{entry['name']} has not passed its check, so Atlas will not use it. Run it "
                f"again in PowerShell in Atlas's folder: {site.check_line}")
    return W.ready(site)


def register(entry: dict) -> None:
    site = make_site(entry)
    cls = make_class(site)
    W.register(site, cls, lambda slug=entry["slug"]: ready_for(slug))


def load_taught() -> None:
    for entry in load():
        try:
            register(entry)
        except Exception:       # one broken entry never takes the others down
            continue


def forget(word: str) -> str:
    """Remove a taught website. At once: it only lets Atlas do less. Its
    browser profile (the sign-in) is deleted too."""
    with _LOCK:
        entry = find(word)
        if entry is None:
            return "Atlas has no website by that name."
        _save([r for r in load() if r["slug"] != entry["slug"]])
    CB.ADAPTERS.pop(chatbot_id(entry["slug"]), None)
    folder = W.profile_dir(make_site(entry))
    gone = True
    if folder.is_dir():
        import shutil
        shutil.rmtree(folder, ignore_errors=True)
        gone = not folder.exists()
    return (f"Forgot {entry['name']}."
            + ("" if gone else f" Its browser profile could not be deleted: {folder}."))


# ============================================================================
#   Working out the three selectors from what was clicked
# ============================================================================

def _generated(word: str) -> bool:
    """A name a page builder made up, which will change next week."""
    if _GENERATED.search(word):
        return True
    return (any(c.isupper() for c in word) and any(c.islower() for c in word)
            and any(c.isdigit() for c in word))


def _quoted(value) -> Optional[str]:
    v = str(value)
    if len(v) > 80 or "\n" in v or "\r" in v or re.search(r"\d{3,}", v):
        return None
    return '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'


def candidates(entry: dict, *, for_reply: bool = False) -> list:
    """CSS selectors that could name this one noted element, best first."""
    tag = str(entry.get("tag") or "")
    if not _WORD.match(tag):
        return []
    out = []
    attrs = entry.get("attrs") or {}
    ident = str(attrs.get("id") or "")
    if ident and not for_reply and _WORD.match(ident) and not _generated(ident):
        out.append(f"{tag}#{ident}")
    for a in ATTRS:
        if a in attrs:
            q = _quoted(attrs[a])
            if q is not None:
                out.append(f"{tag}[{a}={q}]")
    classes = [c for c in entry.get("classes") or [] if _WORD.match(str(c))
               and not _generated(str(c))]
    if len(classes) > 1:
        out.append(tag + "".join("." + c for c in classes[:3]))
    out += [f"{tag}.{c}" for c in classes[:4]]
    out += [f"{tag}[{a}]" for a in entry.get("data") or [] if _WORD.match(str(a))]
    return out


def choose(role: str, chain: list, probe: Callable[[str], dict]) -> str:
    """The selector for `role` from the noted `chain` (the clicked element
    first, then its parents), or "". `probe(css)` asks the page what it
    matches: {"visible": n, "hit": bool, "typed": bool}."""
    if not chain:
        return ""
    if role in ("input", "send"):
        # One visible element, and it is the one clicked.
        own = []
        for i, entry in enumerate(chain[:3]):
            own += candidates(entry)
            if i == 0 and role == "input" and entry.get("tag") in ("textarea", "input"):
                own.append(entry["tag"])
        for css in own:
            got = probe(css)
            if got.get("visible") == 1 and got.get("hit"):
                return css
        # Not unique alone: inside one of its parents.
        first = candidates(chain[0]) + [str(chain[0].get("tag") or "")]
        for parent in chain[1:6]:
            for outer in candidates(parent)[:4] + [t for t in ["form"]
                                                    if parent.get("tag") == "form"]:
                for inner in first[:4]:
                    css = f"{outer} {inner}"
                    got = probe(css)
                    if got.get("visible") == 1 and got.get("hit"):
                        return css
        return ""
    # The answer: a pattern that matches answers and never what was typed. The
    # highest such element below the whole conversation, so a long answer is
    # read in full and not one paragraph of it.
    top = next((i for i, e in enumerate(chain) if e.get("typed")), len(chain))
    for i in range(top - 1, -1, -1):
        for css in candidates(chain[i], for_reply=True):
            got = probe(css)
            if got.get("hit") and not got.get("typed"):
                return css
    return ""


# ============================================================================
#   Teaching
# ============================================================================

def _pick(a, role: str, typed: str, out: Callable, wait: float) -> Optional[list]:
    """Wait for the owner's next click and return what was noted about it."""
    mark = f"atlas-{role}"
    a._call(lambda: a._page.evaluate(PICK_JS, [mark, role, typed, list(ATTRS) + ["id"]]), 30)
    end = time.monotonic() + wait
    while time.monotonic() < end:
        try:
            if not a._call(a._page_alive, 30):
                break
            got = a._call(lambda: a._page.evaluate("() => window.__atlasPick"), 30)
        except Exception:
            got = None
        if got:
            return got
        time.sleep(0.3)
    out(f"No click on {_ROLES[role]} was seen, so nothing was saved.")
    return None


def _learn(a, role: str, typed: str, out: Callable, wait: float) -> str:
    chain = _pick(a, role, typed, out, wait)
    if chain is None:
        return ""
    if role == "send" and _RISKY_BUTTON.search(str(chain[0].get("label") or "")):
        out("That button does not look like a send button (its label is about paying, "
            "deleting or agreeing), so nothing was saved.")
        return ""
    mark = f"atlas-{role}"
    probe = lambda css: a._call(lambda: a._page.evaluate(PROBE_JS, [css, mark, typed]), 30)  # noqa: E731
    css = choose(role, chain, probe)
    if not css:
        out(f"Atlas could not work out a lasting pattern for {_ROLES[role]} on this page, "
            "so it cannot be taught.")
    return css


def teach(url: str, name: str = "", *, out: Callable = print, ask: Callable = input,
          make_adapter: Optional[Callable] = None, wait: float = PICK_WAIT,
          reply_wait: float = 120.0) -> int:
    """The whole lesson, on the PC. Returns 0 when the site passed its check."""
    url = str(url or "").strip()
    why = url_problem(url)
    if why:
        out(f"Atlas cannot learn that address: {why}.")
        return 1
    host = (urllib.parse.urlsplit(url).hostname or "").lower().rstrip(".")
    known = built_in_for(host)
    if known:
        out(f"Atlas already knows {known}; there is nothing to teach.")
        return 1
    name = " ".join(str(name or "").split()) or host.split(".")[-2].capitalize()
    if not _NAME_OK.match(name) or not slug_of(name):
        out("Give it a short plain name, for example: Example Chat")
        return 1
    rows = load()
    if len(rows) >= MOST_SITES and not find(name):
        out(f"Atlas keeps at most {MOST_SITES} taught websites. Forget one first.")
        return 1
    if make_adapter is None:
        try:
            W.import_playwright()
        except W.WebUnavailable as exc:
            out(exc.owner_words)
            return 1
        make_adapter = lambda site: make_class(site)(open_wait=3.0)  # noqa: E731
    entry = {"slug": slug_of(name), "name": name, "start_url": url, "host": host,
             "taught_on": time.strftime("%Y-%m-%d"), "checked": False}
    site = make_site(entry)
    out(f"{terms_words(name)} If you go on, that is your choice.")
    a = make_adapter(site)
    try:
        a.open()
    except Exception as exc:
        out(getattr(exc, "owner_words", "") or f"The window did not open ({type(exc).__name__}).")
        a.close()
        return 1
    try:
        out(f"A window opened on {host}. Sign in there if it asks, with a spare account. "
            "Atlas does not see or keep the password.")
        ask("When you can see the chat's message box, press Enter here. ")
        out("Now click once inside the message box.")
        entry["input"] = _learn(a, "input", "", out, wait)
        if not entry["input"]:
            return 1
        ask("Type this in the box but do NOT send it yet: Say the word banana\n"
            "Then press Enter here. ")
        typed = a._call(lambda: a._input_text(a._page.locator(entry["input"]).first), 30)
        typed = " ".join(str(typed or "").split())
        if len(typed) < 4:
            out("Nothing was found typed in that box, so nothing was saved.")
            return 1
        out("Now click the send button.")
        entry["send"] = _learn(a, "send", "", out, wait)
        if not entry["send"]:
            return 1
        ask("Wait until the answer has finished, then press Enter here. ")
        out("Now click once on the words of the answer.")
        entry["reply"] = _learn(a, "reply", typed, out, wait)
        if not entry["reply"]:
            return 1
    finally:
        a.close()
    with _LOCK:
        _save([r for r in load() if r["slug"] != entry["slug"]] + [entry])
    site = make_site(entry)
    W.mark_signed_in(W.profile_dir(site))
    out(f"Saved. Now checking {name} with two short sums in a new chat.")
    return check(entry["slug"], out=out, make_adapter=make_adapter, reply_wait=reply_wait)


def check(word: str, *, out: Callable = print, make_adapter: Optional[Callable] = None,
          reply_wait: float = 120.0) -> int:
    """The same two-question check as every built-in site. Only a pass makes
    the website usable."""
    entry = find(word)
    if entry is None:
        out("Atlas has no website by that name.")
        return 1
    site = make_site(entry)
    cls = make_class(site)
    a = make_adapter(site) if make_adapter is not None else None
    code = W.self_check(site, cls, out=out, adapter=a, reply_wait=reply_wait) \
        if a is not None or W.signed_in_marker(W.profile_dir(site)).is_file() else 1
    entry["checked"] = code == 0
    with _LOCK:
        _save([r for r in load() if r["slug"] != entry["slug"]] + [entry])
    register(entry)
    if code == 0:
        out(f"{entry['name']} passed. It is now in the chatbot list, in both apps.")
    else:
        out(f"{entry['name']} did not pass, so Atlas will not use it. Teach it again, or "
            f"run the check again: {site.check_line}")
    return code


def main(argv: list, *, out: Callable = print) -> int:
    cmd = argv[1] if len(argv) > 1 else ""
    rest = argv[2:]
    if cmd == "teach" and rest:
        return teach(rest[0], " ".join(rest[1:]), out=out)
    if cmd == "check" and rest:
        return check(" ".join(rest), out=out)
    if cmd == "sign-in" and rest:
        entry = find(" ".join(rest))
        if entry is None:
            out("Atlas has no website by that name.")
            return 1
        site = make_site(entry)
        return W.sign_in(site, make_class(site), out=out)
    if cmd == "forget" and rest:
        out(forget(" ".join(rest)))
        return 0
    if cmd == "list":
        rows = load()
        out("\n".join(f"{r['name']} - {r['host']} - "
                      + ("ready" if r["checked"] else "not passed its check")
                      for r in rows) or "No websites taught yet.")
        return 0
    out("Teach Atlas a chatbot website. In Atlas's folder:\n"
        f"  py -3 {MODULE} teach https://chat.example.com Example Chat\n"
        f"  py -3 {MODULE} list | check <name> | sign-in <name> | forget <name>")
    return 2


load_taught()


if __name__ == "__main__":
    # Run through the module's one imported copy, so the registry the check
    # fills is the driver's own.
    import jarvis_chatbot_taught as _self
    sys.exit(_self.main(sys.argv))
