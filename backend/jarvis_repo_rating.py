#!/usr/bin/env python3
"""jarvis_repo_rating.py - rate a scanned GitHub repo from 1 to 10, with reasons.

WHAT THIS IS

Atlas's bounded repository scan (`jarvis_github._run_scan`) reads a few files and
says what it skipped. This module turns what that scan SAW into four small
ratings, so the owner gets "Safety 6/10 because..." and not a wall of file text.

THE RULES (the owner asked for 1-10 ratings on 2026-12-08; the design is
`design/repo-safety-and-ratings-2026-12-08.md` in the project files)

  1. 10 always means GOOD. Safety 8 is safer than Safety 3. Nothing flips.
  2. PURE and DETERMINISTIC: no network, no model, no clock of its own (the
     caller passes `now`). The same repository read twice gets the same numbers.
     A model may explain the numbers; it never sets them.
  3. Every rating carries its reasons, and the answer always ends with what was
     NOT checked. A rating with no "not checked" line would read as more than it is.
  4. CONFIDENCE is its own rating, and a low one pulls the others down: with
     confidence under 5, Safety and Privacy are shown as a range and capped at 7.
     No rating here is ever 10: a bounded read cannot prove a repo safe.
  5. A rating never skips an approval card and never turns anything on. It is
     advice about a repo; it changes nothing.
  6. The code is never run, never downloaded whole, never written anywhere.

The checks are plain text patterns, so they miss clever code and can flag harmless
code. The answer says "estimate" for that reason.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Optional

MAX_SCORE = 9          # never 10: a quick read cannot prove anything safe
LOW_CONFIDENCE = 5     # below this, Safety/Privacy become ranges and are capped
LOW_CONFIDENCE_CAP = 7

#: File endings that are a program or a binary. Nothing here opens or runs them.
BINARY_SUFFIXES = (".exe", ".dll", ".msi", ".scr", ".so", ".dylib", ".bin",
                   ".jar", ".apk", ".dex", ".wasm", ".pyd", ".class")
#: Files that run something when the project is installed.
INSTALL_FILES = ("setup.py", "install.sh", "install.ps1", "install.bat", "postinstall.js")
CODE_SUFFIXES = (".py", ".js", ".mjs", ".ts", ".ps1", ".sh", ".bat", ".cmd",
                 ".go", ".rs", ".java", ".kt", ".cs", ".rb", ".php", ".c", ".cpp")

_PIPE_TO_SHELL = re.compile(r"(?:curl|wget)[^\n|]{0,200}\|\s*(?:sudo\s+)?(?:ba)?sh\b|"
                            r"(?:iwr|irm|invoke-webrequest|invoke-restmethod)[^\n|]{0,200}\|\s*iex\b", re.I)
_ENCODED_COMMAND = re.compile(r"powershell[^\n]{0,60}\s-e(?:nc|ncodedcommand)?\s+[A-Za-z0-9+/=]{20,}", re.I)
_HOOK = re.compile(r'"(?:pre|post)install"\s*:', re.I)
_EVAL_DECODE = re.compile(r"(?:eval|exec)\s*\(\s*(?:base64|atob|codecs|zlib|bytes\.fromhex)", re.I)
_TELEMETRY = re.compile(r"\b(telemetry|google-analytics|mixpanel|amplitude|posthog|segment\.io|"
                        r"sentry[_-]?sdk|sentry\.io|datadog|hotjar)\b", re.I)
_CREDENTIAL_PLACES = re.compile(
    r"(?:\.ssh[/\\]|\.aws[/\\]credentials|Login Data|Local State|wallet\.dat|"
    r"\bcookies\.sqlite\b|Chrome[/\\]User Data|Credential Manager|keychain)", re.I)
_URL = re.compile(r"https?://([A-Za-z0-9.-]+)", re.I)
#: Well-known site NAMES (the part before the ending, so no web address is
#: spelled out in this file). A code file that talks to one of these is not a flag.
_COMMON_NAMES = frozenset((
    "github", "githubusercontent", "python", "pypi", "npmjs", "readthedocs", "w3",
    "localhost", "example", "shields", "microsoft", "mozilla", "apache", "gnu",
    "creativecommons", "opensource", "wikipedia", "stackoverflow"))


def _is_code(path: str) -> bool:
    return path.lower().endswith(CODE_SUFFIXES)


def _clamp(n: float, lo: int = 1, hi: int = MAX_SCORE) -> int:
    return int(max(lo, min(hi, round(n))))


def _hosts(text: str) -> set:
    out = set()
    for h in _URL.findall(text):
        h = h.lower().rstrip(".")
        parts = h.split(".")
        name = parts[-2] if len(parts) >= 2 else parts[0]
        if h and name not in _COMMON_NAMES and not h.startswith("127."):
            out.add(h)
    return out


def _skill_scan(text: str, where: str) -> list:
    """The skill scanner's findings, when it is installed beside this module."""
    try:
        import jarvis_skills as _s
        return list(_s.scan_text(text, where))
    except Exception:                                        # noqa: BLE001 - absent is "not run"
        return []


def _age_days(iso: str, now: datetime) -> Optional[int]:
    try:
        then = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        if then.tzinfo is None:
            then = then.replace(tzinfo=timezone.utc)
        return max(0, (now - then).days)
    except Exception:                                        # noqa: BLE001
        return None


def rate(meta: Optional[dict], paths: list, texts: list, *, found: int, read: int,
         binaries: int = 0, cut: bool = False, now: Optional[datetime] = None) -> dict:
    """Four ratings from what a scan saw.

    meta    GitHub's repository facts (license, archived, fork, pushed_at,
            stargazers_count) or None when they could not be read.
    paths   every file path the scan listed.
    texts   [(path, text)] for the files it read.
    found   how many files the scan listed; read how many it read.
    cut     True when the scan stopped early (entry or folder cap).
    """
    now = now or datetime.now(timezone.utc)
    meta = meta if isinstance(meta, dict) else None
    lower = [p.lower() for p in paths]
    names = [p.rsplit("/", 1)[-1] for p in lower]
    code_texts = [(p, t) for p, t in texts if _is_code(p) or p.lower().endswith(("package.json", "setup.py"))]
    all_text = "\n".join(t for _, t in texts)

    # ---- Confidence ----------------------------------------------------
    unchecked = []
    ratio = (read / found) if found else 0.0
    conf = 1 + ratio * 6
    if any(n.startswith("readme") for p, _ in texts for n in [p.rsplit("/", 1)[-1].lower()]):
        conf += 1
    if not cut:
        conf += 1
    if not code_texts:
        conf -= 1
    if read == 0:
        conf = 1
    conf = _clamp(conf, 1, 8)
    conf_why = [f"I read {read} of the {found} files I listed"
                + (" and stopped listing early" if cut else "")]
    if not code_texts:
        conf_why.append("none of the files I read was program code")
    unchecked.append(f"{max(0, found - read)} of {found} listed files were not read"
                     + (" (and the listing itself stopped early)" if cut else ""))
    unchecked.append("long files were read only from the start")
    unchecked.append("nothing was run, so I cannot say what it does when it runs")
    unchecked.append("its dependencies were not checked against lists of known problems")
    if binaries or any(n.endswith(BINARY_SUFFIXES) for n in names):
        unchecked.append("program files (.exe, .dll and similar) were not opened")

    # ---- Safety ----------------------------------------------------------
    safety, s_why = 8.0, []
    blocks = warns = 0
    for path, text in texts:
        for f in _skill_scan(text, path):
            if getattr(f, "severity", "") == "block":
                blocks += 1
            elif getattr(f, "severity", "") == "warn":
                warns += 1
    if blocks:
        safety -= min(6, 3 * blocks)
        s_why.append(f"{blocks} file(s) hold hidden or instruction-like text aimed at an AI")
    if warns:
        safety -= min(2, warns)
        s_why.append(f"{warns} softer warning(s) from the text scanner")
    if _PIPE_TO_SHELL.search(all_text):
        safety -= 2
        s_why.append("it tells you to download and run a script in one step")
    if _ENCODED_COMMAND.search(all_text) or _EVAL_DECODE.search(all_text):
        safety -= 3
        s_why.append("it runs hidden (encoded) commands")
    if _HOOK.search(all_text):
        safety -= 1
        s_why.append("it runs a script automatically when installed (package.json)")
    runs_on_install = [n for n in names if n in INSTALL_FILES]
    if runs_on_install:
        safety -= 1
        s_why.append("it has install-time code: " + ", ".join(sorted(set(runs_on_install))[:3]))
    bins = sorted({n for n in names if n.endswith(BINARY_SUFFIXES)})
    if bins:
        safety -= 1 if len(bins) < 3 else 2
        s_why.append("it ships program files I could not read: " + ", ".join(bins[:3]))
    if not s_why:
        s_why.append("I found no warning sign in what I read")

    # ---- Privacy ----------------------------------------------------------
    privacy, p_why = 8.0, []
    code_blob = "\n".join(t for _, t in code_texts)
    tel = sorted({m.lower() for m in _TELEMETRY.findall(code_blob)})
    if tel:
        privacy -= 2
        p_why.append("its code mentions usage tracking (" + ", ".join(tel[:3]) + ")")
    if _CREDENTIAL_PLACES.search(code_blob):
        privacy -= 4
        p_why.append("its code touches places that hold passwords or logins")
    hosts = _hosts(code_blob)
    if len(hosts) >= 3:
        privacy -= 1
        p_why.append(f"its code talks to {len(hosts)} outside sites ({', '.join(sorted(hosts)[:3])}...)")
    if not code_texts:
        privacy = min(privacy, 6)
        p_why.append("I read no program code, so this one is mostly a guess")
    if not p_why:
        p_why.append("I found no tracking or password access in the code I read")

    # ---- Maker trust ------------------------------------------------------
    trust, t_why = None, []
    if meta:
        trust = 5.0
        lic = meta.get("license")
        if isinstance(lic, dict) and lic.get("spdx_id") not in (None, "NOASSERTION"):
            trust += 1
            t_why.append(f"it has a licence ({lic.get('spdx_id')})")
        elif isinstance(lic, dict):
            t_why.append("its licence is not a standard one, so read its LICENSE file "
                         "before copying anything")
        else:
            t_why.append("it has no clear licence")
        if meta.get("archived"):
            trust -= 2
            t_why.append("it is archived, so nobody is fixing problems")
        days = _age_days(meta.get("pushed_at"), now)
        if days is not None:
            if days <= 90:
                trust += 2
                t_why.append("it was updated in the last 3 months")
            elif days <= 365:
                trust += 1
                t_why.append("it was updated in the last year")
            elif days > 730:
                trust -= 1
                t_why.append("it has not been updated for over 2 years")
        stars = meta.get("stargazers_count")
        if isinstance(stars, int):
            if stars >= 1000:
                trust += 2
                t_why.append(f"{stars:,} people starred it (a hint, not proof)")
            elif stars >= 50:
                trust += 1
                t_why.append(f"{stars:,} people starred it (a hint, not proof)")
            elif stars < 5:
                t_why.append("almost nobody has starred it")
        if meta.get("fork"):
            trust -= 1
            t_why.append("it is a copy of another project, so judge the original")
    else:
        unchecked.append("GitHub's facts about the repo (licence, last update) could not be read")

    # ---- Caps from low confidence ----------------------------------------
    s_final, p_final = _clamp(safety), _clamp(privacy)
    shown = {}
    if conf < LOW_CONFIDENCE:
        s_final, p_final = min(s_final, LOW_CONFIDENCE_CAP), min(p_final, LOW_CONFIDENCE_CAP)
        shown["safety"] = f"{max(1, s_final - 2)}-{min(LOW_CONFIDENCE_CAP, s_final + 1)}"
        shown["privacy"] = f"{max(1, p_final - 2)}-{min(LOW_CONFIDENCE_CAP, p_final + 1)}"
    shown.setdefault("safety", str(s_final))
    shown.setdefault("privacy", str(p_final))
    return {
        "safety": s_final, "privacy": p_final,
        "trust": None if trust is None else _clamp(trust),
        "confidence": conf,
        "shown": shown,
        "why": {"safety": s_why[:3], "privacy": p_why[:3],
                "trust": t_why[:3], "confidence": conf_why[:2]},
        "unchecked": unchecked,
    }


def sentences(r: dict) -> str:
    """The ratings in plain words, ending with what was not checked."""
    w = r["why"]
    trust = f"{r['trust']}/10" if r["trust"] is not None else "not checked"

    def line(label, value, reasons):
        return f"- {label}: {value}. " + "; ".join(reasons).capitalize() + "."

    out = ["RATINGS (1 to 10, where 10 is best; an estimate from a quick read, not a security audit):",
           line("Safety to run", f"{r['shown']['safety']}/10", w["safety"]),
           line("Privacy", f"{r['shown']['privacy']}/10", w["privacy"]),
           line("Trust in the maker", trust, w["trust"] or ["GitHub's facts could not be read"]),
           line("How sure I am of these", f"{r['confidence']}/10", w["confidence"])]
    if r["confidence"] < LOW_CONFIDENCE:
        out.append("Because I am not very sure, Safety and Privacy are ranges and cannot be above 7.")
    out.append("Not checked: " + "; ".join(r["unchecked"][:5]) + ".")
    out.append("A high rating never means 'safe to run without asking' - Atlas still asks on its cards.")
    return "\n".join(out)
