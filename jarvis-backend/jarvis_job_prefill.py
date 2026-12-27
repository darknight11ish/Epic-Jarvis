"""jarvis_job_prefill.py - fill in a Greenhouse application form for you, never send it (2026-12-09).

WHAT IT IS, IN PLAIN WORDS
    Greenhouse is a hiring system many companies use; its application pages
    look alike. This module does three small things and stops there:
      1. READ: turns the form's HTML into a list of fields (name, label, kind).
         The page is OUTSIDE TEXT, so this step only produces that list. It
         never decides what goes into a field.
      2. PROPOSE: matches those fields against YOUR vault (jarvis_job_hunt) and
         writes a packet: "first name: Sam, email: ..., 3 questions left blank
         for you". Every value comes from the vault, never from the page.
      3. PLAN: turns an APPROVED packet into typing steps for the browser tool.
         The plan has no click on Submit, Apply or Send. Ever.
    Nothing here opens a page, fetches anything or clicks anything: the caller
    reads the page (one turn), shows the packet on an approval card, and only
    after a tap hands the packet to plan_fill() in a LATER turn that read no
    outside text. That split is what keeps a hostile posting from steering the fill.

THE RULES IT KEEPS
    * Off by default: needs the job helper switched on AND `[jobs] prefill = "on"`.
    * Greenhouse addresses only (boards.greenhouse.io, job-boards.greenhouse.io,
      boards.eu.greenhouse.io). Anything else is refused: one site at a time.
    * Values come from the vault only. A label is matched, never obeyed.
    * Never filled, always left for you: password/account fields, ID or SSN,
      bank details, and the voluntary self-identification questions (gender,
      race, veteran, disability), plus any question the vault has no answer to.
      A resume upload is listed for you to attach yourself.
    * Local only: no network, no import of any sender, memory or learner module.
    * The packet carries a digest. plan_fill() refuses a packet whose digest is
      not the one that was approved, so the card and the fill cannot drift apart.
    * It never submits. `plan_fill` builds `type`/`select` steps only, and
      `assert_no_submit` is the check the tests hold it to.
"""
from __future__ import annotations

import hashlib
import json
import re
from html.parser import HTMLParser
from typing import Optional
from urllib.parse import urlparse

try:
    import jarvis_job_hunt as JH
except Exception:                                   # noqa: BLE001
    JH = None

GREENHOUSE_HOSTS = ("boards.greenhouse.io", "job-boards.greenhouse.io", "boards.eu.greenhouse.io",
                    "job-boards.eu.greenhouse.io")
MAX_FIELDS = 120
MAX_LABEL = 200
MAX_HTML = 400000

OFF_MESSAGE = ("Filling in application forms is switched off. Say \"turn on the job helper\", then add "
               "`prefill = \"on\"` under the `[jobs]` heading already in the settings file (never a "
               "second `[jobs]` heading). I will only ever type into the form; you press Submit "
               "yourself.")


def enabled(framework: Optional[dict] = None) -> bool:
    """On only when BOTH the job helper and the prefill switch say "on"."""
    seam = framework
    try:
        if framework is None:
            import jarvis_framework
            framework = jarvis_framework.load_framework() or {}
        jobs = framework.get("jobs") or {}
        import jarvis_job_hunt
        helper = jarvis_job_hunt.enabled(None if seam is None else framework)
        return helper and str(jobs.get("prefill") if jobs.get("prefill") is not None
                              else "").strip().lower() == "on"
    except Exception:                               # noqa: BLE001 - fail closed
        return False


# ------------------------------------------------------------------ the address --

def parse_greenhouse_url(url: str) -> Optional[dict]:
    """{"host","company","job_id"} for a Greenhouse posting address, else None."""
    try:
        u = urlparse(str(url or "").strip())
    except Exception:                               # noqa: BLE001
        return None
    host = (u.hostname or "").lower()
    if u.scheme != "https" or host not in GREENHOUSE_HOSTS or u.username or u.password or u.port:
        return None
    parts = [p for p in u.path.split("/") if p]
    if len(parts) >= 3 and parts[1] == "jobs" and re.fullmatch(r"\d{3,15}", parts[2]):
        return {"host": host, "company": parts[0].lower()[:80], "job_id": parts[2]}
    return None


# ---------------------------------------------------------------------- reading --

class _FormReader(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.fields, self.labels = [], {}
        self._label_for, self._label_buf, self._label_wraps = None, [], None
        self._sel = None
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if tag in ("script", "style"):
            self.skip += 1
        elif tag == "label":
            self._label_for, self._label_buf = a.get("for") or None, []
        elif tag in ("input", "textarea", "select"):
            kind = a.get("type", "text").lower() if tag == "input" else tag
            if kind in ("hidden", "submit", "button", "image", "reset", "checkbox_hidden"):
                return
            f = {"id": a.get("id", ""), "name": a.get("name", ""), "kind": kind,
                 "required": ("required" in a) or a.get("aria-required") == "true",
                 "aria": a.get("aria-label", ""), "options": []}
            self.fields.append(f)
            if tag == "select":
                self._sel = f
        elif tag == "option" and self._sel is not None:
            self._opt = True

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = max(0, self.skip - 1)
        elif tag == "label" and self._label_for:
            self.labels[self._label_for] = " ".join("".join(self._label_buf).split())[:MAX_LABEL]
            self._label_for = None
        elif tag == "select":
            self._sel = None

    def handle_data(self, data):
        if self.skip:
            return
        if self._label_for is not None:
            self._label_buf.append(data)
        if self._sel is not None and data.strip():
            self._sel["options"].append(data.strip()[:80])


def read_form(html: str) -> list:
    """Fields on the page: [{"key","label","kind","required","options"}]. Pure; reads no value."""
    p = _FormReader()
    try:
        p.feed(str(html or "")[:MAX_HTML])
    except Exception:                               # noqa: BLE001
        pass
    out = []
    for f in p.fields[:MAX_FIELDS]:
        key = f["id"] or f["name"]
        if not key:
            continue
        label = p.labels.get(f["id"]) or f["aria"] or key
        label = re.sub(r"\s*\*\s*$", "", label).strip()
        out.append({"key": key[:120], "label": label[:MAX_LABEL], "kind": f["kind"],
                    "required": f["required"], "options": f["options"][:40]})
    return out


# --------------------------------------------------------------------- matching --

#: never typed by Atlas, whatever the vault says
_NEVER = re.compile(
    r"password|passcode|social\s*security|\bssn\b|national\s*id|passport|tax\s*id|bank|account\s*number|"
    r"routing|card\s*number|credit|\bcvv\b|date\s*of\s*birth|\bdob\b|"
    r"gender|\bsex\b|pronoun|race|ethnic|hispanic|latino|veteran|disabilit|sexual\s*orientation|"
    r"self[-\s]*identif|\beeo", re.I)

#: label words -> the vault answer key we look for (first match wins, in this order)
_STANDARD = (
    ("first_name", re.compile(r"^(?:legal\s+)?first\s*name$|^given\s*name$", re.I)),
    ("last_name", re.compile(r"^(?:legal\s+)?last\s*name$|^surname$|^family\s*name$", re.I)),
    ("email", re.compile(r"^e-?mail(?:\s*address)?$", re.I)),
    ("phone", re.compile(r"^(?:mobile\s+|phone\s+)?(?:phone|mobile|telephone)(?:\s*number)?$", re.I)),
    ("location", re.compile(r"^(?:current\s+)?(?:location|city)(?:\s*\(city\))?$", re.I)),
    ("linkedin", re.compile(r"linkedin", re.I)),
    ("website", re.compile(r"^(?:website|portfolio|personal\s*(?:site|website)|github)", re.I)),
)


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(s or "").lower()).strip()


def _lookup(answers: dict, *names) -> str:
    table = {_norm(k): v for k, v in (answers or {}).items()}
    for n in names:
        v = table.get(_norm(n))
        if v:
            return str(v)
    return ""


def propose(fields: list, vault: Optional[dict] = None) -> dict:
    """Match fields to the vault. Returns {"fill","manual","blank","url_hint"}.

    fill   : [{"key","label","kind","value"}]  - what Atlas will type
    manual : [{"key","label","why"}]            - what the owner must do (upload, self-identification...)
    blank  : [{"key","label","required"}]       - questions the vault has no answer for
    """
    vault = vault if vault is not None else (JH.vault_get() if JH else {"answers": {}})
    answers = vault.get("answers") or {}
    fill, manual, blank = [], [], []
    for f in fields or []:
        label, kind = f.get("label", ""), f.get("kind", "text")
        row = {"key": f["key"], "label": label}
        probe = label + " " + f["key"]
        if kind == "file":
            manual.append({**row, "why": "attach this file yourself"})
            continue
        if kind in ("password",) or _NEVER.search(probe):
            manual.append({**row, "why": "I never fill this one; it is yours to answer"})
            continue
        if kind in ("checkbox", "radio"):
            manual.append({**row, "why": "tick this one yourself"})
            continue
        value = ""
        for key, rx in _STANDARD:
            if rx.search(label.strip()):
                value = _lookup(answers, key, key.replace("_", " "))
                break
        if not value and _norm(label):
            value = _lookup(answers, label)         # exact question text saved as a usual answer
        if value and kind == "select":
            opts = [o for o in f.get("options", []) if _norm(o) == _norm(value)]
            value = opts[0] if opts else ""
        if value:
            fill.append({**row, "kind": kind, "value": value[:JH.MAX_ANSWER if JH else 2000]})
        else:
            blank.append({**row, "required": bool(f.get("required"))})
    packet = {"fill": fill, "manual": manual, "blank": blank}
    packet["digest"] = digest(packet)
    return packet


def digest(packet: dict) -> str:
    """Fingerprint of exactly what would be typed; the card shows it, the fill checks it."""
    core = [(r["key"], r["kind"], r["value"]) for r in packet.get("fill", [])]
    return hashlib.sha256(json.dumps(core, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def handover_text(packet: dict, url: str = "") -> str:
    """The words for the approval card: every value that will be typed, and what is left to you."""
    place = parse_greenhouse_url(url)
    lines = ["I will type these into the application form"
             + (f" for {place['company']} (job {place['job_id']})" if place else "")
             + ". I will NOT press Submit; you do that."]
    for r in packet.get("fill", []):
        v = r["value"] if len(r["value"]) <= 120 else r["value"][:117] + "..."
        lines.append(f"  {r['label']}: {v}")
    if packet.get("blank"):
        lines.append("Left blank for you (I have no saved answer): "
                     + "; ".join(b["label"] + (" (required)" if b["required"] else "") for b in packet["blank"][:20]))
    if packet.get("manual"):
        lines.append("Yours to do: " + "; ".join(f"{m['label']} - {m['why']}" for m in packet["manual"][:20]))
    lines.append(f"Check code: {packet.get('digest', '')}")
    return "\n".join(lines)


# ----------------------------------------------------------------------- filling --

_SUBMIT_WORDS = re.compile(r"submit|apply|send|finish|confirm|complete|continue", re.I)


def assert_no_submit(steps: list) -> bool:
    """True when no step can send the form: only navigate/type/select/scroll, none marked final."""
    for s in steps:
        if s.get("action") not in ("navigate", "type", "select", "scroll"):
            return False
        if s.get("final") or (s.get("action") != "navigate" and s.get("role") == "button"):
            return False
    return True


def plan_fill(packet: dict, approved_digest: str, url: str, tab_id: str,
              framework: Optional[dict] = None, turn_read_outside_text: bool = False) -> dict:
    """Typing steps for an APPROVED packet. Returns {"ok", "steps", "message"}.

    Refuses when: the switches are off, the address is not Greenhouse, the packet
    is not the one that was approved, or the turn already read outside text.
    """
    if not enabled(framework):
        return {"ok": False, "message": OFF_MESSAGE}
    if turn_read_outside_text:
        return {"ok": False, "message": "I read the posting in this step, so I will not fill the form in the same "
                                        "step. Approve the card, and I will fill it in the next one."}
    if not parse_greenhouse_url(url):
        return {"ok": False, "message": "I only fill Greenhouse application pages (boards.greenhouse.io), one site at a time."}
    if not packet or not approved_digest or digest(packet) != approved_digest or packet.get("digest") != approved_digest:
        return {"ok": False, "message": "These details are not the ones you approved, so I filled nothing."}
    steps = [{"tab_id": tab_id, "action": "navigate", "value": url, "why": "open the application form"}]
    for r in packet["fill"]:
        steps.append({"tab_id": tab_id, "action": "select" if r["kind"] == "select" else "type",
                      "role": "combobox" if r["kind"] == "select" else "textbox",
                      "name": r["label"], "value": r["value"], "why": f"fill in {r['label']}"})
    if not assert_no_submit(steps):                 # belt and braces; cannot happen from the code above
        return {"ok": False, "message": "That plan could send the form, so I dropped it."}
    return {"ok": True, "steps": steps,
            "message": f"Filled {len(packet['fill'])} field(s). Check the page, attach your resume, "
                       "answer anything left, and press Submit yourself."}
