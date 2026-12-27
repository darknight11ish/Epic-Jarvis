"""jarvis_skill_import.py - bring in ONE skill from an outside skill market
(OpenClaw's ClawHub, or the Hermes Agent's official skills), scanned, locked to
the exact version that was checked, and OFF until the owner turns it on.

THE OWNER'S ASK (2026-12-19)
Offered "Safe add-on import: bring in one skill at a time from OpenClaw's or
Hermes's markets, scanned for problems, locked to the checked version, and off
until you turn it on. This means Atlas downloads things from outside for the
first time, which is why it needs your yes", the owner answered "Build all 5"
and then "Start all 5". That reverses one half of the 2026-11-02 ruling ("no
marketplace and no network install"): Atlas may now DOWNLOAD one named skill,
behind its own card. Everything else that ruling said still holds, and this
module is built on top of it rather than beside it.

HOW ONE IMPORT GOES, IN ORDER
  1. CHECK (`check`). The owner names one skill - `clawhub:weather`,
     `clawhub:weather@1.2.0`, `hermes:productivity/decision-questionnaire`, or
     the skill's page address. Nothing is fetched yet. ONE card
     (`skill_market_fetch`, tier "ask") names the site, the skill and exactly
     what this PC will send (the skill's name and version, nothing of the
     owner's). Only after a yes does this PC ask the market for that one skill.
       * ClawHub: the skill's public page data first. A skill ClawHub itself
         marks as malware-blocked or suspicious, or whose scan says malicious
         or suspicious, is REFUSED before its archive is downloaded. Then the
         archive of that EXACT version (never "latest": "latest" is turned into
         a version number first, and that number is what is pinned).
       * Hermes: the official repository (NousResearch/hermes-agent) at one
         exact commit. Every file is checked against the git hash GitHub lists
         for it at that commit, so a file that changed on the way is refused.
     The download lands in ONE staging folder beside the settings (never the
     skills folder), and `jarvis_packs.scan_source` - the same full scan the
     local `.zip` install uses - reads it. The answer is the scan report plus
     the PIN: market, skill, exact version, every address fetched, and the
     archive's SHA-256.
  2. INSTALL (`install`). Only a skill that was checked can be installed, and
     only the exact bytes that were checked: the staged archive is hashed again
     and must still equal the pin. Then `jarvis_packs.install_pack` - the
     existing door: the same scanner, the same ONE `modify_own_code` card (now
     with a line naming the market, the version and the pin), and the pack is
     moved to `skills-off` straight after the copy. The ledger row gets an
     `origin` block, so the list and the removal card can say where it came
     from.
  3. TURNING IT ON is not here at all. It is the existing ON card in the skills
     menu, which re-scans the skill first.

WHAT THIS NEVER DOES
  * It never runs anything it downloads. Since 2026-12-26 a skill's scripts
    are read for danger and then LEFT OUT (jarvis_addon_check); a dangerous one,
    or a ready-built program, refuses the whole skill. A skill's text is only ever read by the model after the owner turns it
    on.
  * It never updates anything. There is no update check, no "newer version"
    poll and no background fetch: a newer version is a new import, with its own
    download card and its own install card.
  * It never imports more than one skill per request, and never installs
    without the install card. No bulk import, no "yes to all".
  * It sends nothing of the owner's: no key, no token (not even the GitHub one
    Atlas may hold), no memory, no file. A request carries the skill's name and
    version and a plain `User-Agent`, and nothing else.
  * It only talks to the hosts in ALLOWED_HOSTS, over https, and refuses a
    redirect to any other host.
  * It never browses. There is no catalogue to scroll and no search here: the
    owner names the one skill.

THE HONEST BOUNDARY, SAID ON EVERY ANSWER
A scan lowers the risk; it does not sandbox. The pin proves the bytes did not
change between the check and the install, and the market's own scan is the
market's opinion - neither proves who wrote the skill, so every import still
reads NOT VERIFIED.

Standard library only. No child process. The only sockets are the https GETs in
`_http_get`, and they are opened only after the card above was answered yes.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

#: The ONE gate action a download is asked under. Tier "ask" in both shipped
#: settings copies, and `check` refuses any other tier (a config that set it to
#: "notify" would otherwise download with nobody asked).
ACTION = "skill_market_fetch"

#: The two markets, by the word the owner types before the colon.
CLAWHUB = "clawhub"
HERMES = "hermes"
SOURCES = (CLAWHUB, HERMES)

#: What each market is called in a sentence.
SOURCE_NAMES = {CLAWHUB: "ClawHub (OpenClaw's skill market)",
                HERMES: "the Hermes Agent's official skills (Nous Research)"}

#: Where each market's requests go. ClawHub's public API (documented at
#: docs.openclaw.ai/clawhub/http-api); the Hermes repository through GitHub's
#: API (the folder list and the commit) and its raw file host (the files).
CLAWHUB_API = "https://clawhub.ai/api/v1"
HERMES_REPO = "NousResearch/hermes-agent"
GITHUB_API = "https://api.github.com"
GITHUB_RAW = "https://raw.githubusercontent.com"

#: The only hosts this module will open a connection to.
ALLOWED_HOSTS = frozenset({"clawhub.ai", "api.github.com",
                           "raw.githubusercontent.com"})

#: The folders a Hermes skill may live in, in the order they are tried.
HERMES_ROOTS = ("optional-skills", "skills")

#: Bounds. Every one is a refusal, never a truncation.
MAX_ARCHIVE = 2 * 1024 * 1024        # one ClawHub archive
MAX_JSON = 512 * 1024                # one API answer
MAX_FILE = 256 * 1024                # one Hermes file
MAX_FILES = 40                       # files in one Hermes skill
MAX_DEPTH = 3                        # folder depth inside one Hermes skill
MAX_CATEGORY_PROBES = 40             # folders looked in for a bare Hermes name
TIMEOUT = 20                         # seconds, per request

#: What every request says it is. No address, account or version of the owner's.
USER_AGENT = "Atlas-skill-import/1"

#: The staging folder and the import ledger, beside the settings.
STAGING_NAME = "skill-imports"
LEDGER_NAME = "skill-imports.json"
DIR_ENV = "JARVIS_SKILL_IMPORTS_DIR"
SCHEMA = 1

#: The one sentence about the limit, used everywhere.
TRUST_LINE = ("A scan lowers the risk; it does not sandbox anything. The pin proves "
              "the bytes did not change between the check and the install, and the "
              "market's own scan is only the market's opinion - neither proves who "
              "wrote the skill, so it reads NOT VERIFIED.")

_SLUG = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
_OWNER = re.compile(r"^@?[A-Za-z0-9][A-Za-z0-9_-]{0,38}$")
_SEMVER = re.compile(r"^v?(\d{1,6}\.\d{1,6}\.\d{1,6}(?:-[0-9A-Za-z.-]{1,40})?"
                     r"(?:\+[0-9A-Za-z.-]{1,40})?)$")
_COMMIT = re.compile(r"^[0-9a-f]{40}$")
_PART = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")


# --------------------------------------------------------------------------
#   Naming one skill
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Ref:
    """One skill in one market, as the owner named it. Nothing fetched yet."""

    source: str
    slug: str                       # ClawHub slug, or the Hermes skill's folder name
    owner: str = ""                 # ClawHub owner handle, when named
    category: str = ""              # Hermes category folder, when named
    version: str = ""               # an exact version (ClawHub) or commit (Hermes)

    @property
    def key(self) -> str:
        """The name this skill is staged and remembered under."""
        if self.source == CLAWHUB:
            who = f"{self.owner}/" if self.owner else ""
            return f"{CLAWHUB}:{who}{self.slug}"
        where = f"{self.category}/" if self.category else ""
        return f"{HERMES}:{where}{self.slug}"

    def said(self) -> str:
        """The skill as a sentence names it."""
        return f"{self.key}" + (f"@{self.version}" if self.version else "")


def looks_like_ref(text: Any) -> bool:
    """True when `text` names a market skill rather than a path on this PC.

    Cheap and syntax-only: the agent uses it to send a `pack_inspect` /
    `pack_install` source here instead of to the local scanner.
    """
    t = str(text or "").strip().lower()
    return (t.startswith(f"{CLAWHUB}:") or t.startswith(f"{HERMES}:")
            or t.startswith("https://clawhub.ai/")
            or t.startswith(f"https://github.com/{HERMES_REPO.lower()}/"))


def parse_ref(text: Any) -> tuple:
    """(Ref, "") for a skill this module can fetch, or (None, why not).

    Accepted, and nothing else:
      clawhub:<slug>[@<version>]           clawhub:<owner>/<slug>[@<version>]
      https://clawhub.ai/<owner>/<slug>    https://clawhub.ai/skills/<slug>
      hermes:<skill>[@<commit>]            hermes:<category>/<skill>[@<commit>]
      https://github.com/NousResearch/hermes-agent/tree/<commit>/<root>/<category>/<skill>
    A version must be exact (1.2.0); a Hermes pin must be a full 40-letter
    commit. Anything else - another site, a search, a wildcard - is refused in
    words, before any card.
    """
    raw = str(text or "").strip()
    if not raw:
        return None, "name one skill, for example clawhub:weather or hermes:productivity/decision-questionnaire"
    if len(raw) > 300 or any(c.isspace() for c in raw):
        return None, "name ONE skill, with no spaces - for example clawhub:weather"
    low = raw.lower()
    if low.startswith("https://") or low.startswith("http://"):
        return _parse_url(raw)
    source, _, rest = raw.partition(":")
    source = source.lower()
    if source not in SOURCES:
        return None, (f"{source!r} is not a skill market Atlas can import from; the two "
                      f"it knows are clawhub: and hermes:")
    rest, _, version = rest.partition("@")
    parts = [p for p in rest.strip("/").split("/") if p]
    if source == CLAWHUB:
        if len(parts) == 1:
            owner, slug = "", parts[0]
        elif len(parts) == 2:
            owner, slug = parts
        else:
            return None, "a ClawHub skill is clawhub:<name> or clawhub:<owner>/<name>"
        return _clawhub_ref(owner, slug, version)
    if len(parts) == 1:
        category, slug = "", parts[0]
    elif len(parts) == 2:
        category, slug = parts
    else:
        return None, "a Hermes skill is hermes:<name> or hermes:<category>/<name>"
    return _hermes_ref(category, slug, version)


def _clawhub_ref(owner: str, slug: str, version: str) -> tuple:
    slug = slug.strip().lower()
    owner = owner.strip().lstrip("@")
    if not _SLUG.match(slug) or ".." in slug:
        return None, f"{slug!r} is not a ClawHub skill name (letters, numbers and dashes)"
    if owner and not _OWNER.match(owner):
        return None, f"{owner!r} is not a ClawHub owner name"
    exact = ""
    if version:
        m = _SEMVER.match(version.strip())
        if not m:
            return None, (f"{version!r} is not an exact version; give one like 1.2.0, "
                          f"or leave it out to check the newest one")
        exact = m.group(1)
    return Ref(CLAWHUB, slug, owner=owner, version=exact), ""


def _hermes_ref(category: str, slug: str, version: str) -> tuple:
    slug = slug.strip().lower()
    category = category.strip().lower()
    if not _PART.match(slug) or ".." in slug:
        return None, f"{slug!r} is not a Hermes skill name"
    if category and (not _PART.match(category) or ".." in category):
        return None, f"{category!r} is not a Hermes skill category"
    commit = ""
    if version:
        commit = version.strip().lower()
        if not _COMMIT.match(commit):
            return None, ("a Hermes skill is pinned to one exact commit: give its full "
                          "40-letter id, or leave it out to check the newest one")
    return Ref(HERMES, slug, category=category, version=commit), ""


def _parse_url(raw: str) -> tuple:
    try:
        parts = urllib.parse.urlsplit(raw)
    except ValueError:
        return None, "that address could not be read"
    if parts.scheme.lower() != "https":
        return None, "only an https address can name a skill"
    if parts.query or parts.fragment or parts.username or parts.password or parts.port:
        return None, "give the skill's own page address, with nothing after it"
    host = (parts.hostname or "").lower()
    path = [urllib.parse.unquote(p) for p in parts.path.split("/") if p]
    if host == "clawhub.ai":
        if len(path) == 2 and path[0].lower() == "skills":
            return _clawhub_ref("", path[1], "")
        if len(path) == 2:
            return _clawhub_ref(path[0], path[1], "")
        return None, "a ClawHub address is https://clawhub.ai/<owner>/<skill>"
    if host == "github.com":
        repo = "/".join(path[:2]).lower()
        if repo != HERMES_REPO.lower():
            return None, (f"only the official Hermes repository ({HERMES_REPO}) is a "
                          f"market here, not {repo or 'that address'}")
        # /<o>/<r>/tree/<ref>/<root>/<category>/<skill>
        if (len(path) == 7 and path[2] == "tree" and path[4] in HERMES_ROOTS):
            ref = path[3].lower()
            return _hermes_ref(path[5], path[6], ref if _COMMIT.match(ref) else "")
        return None, ("a Hermes address is the skill's folder on GitHub: "
                      f"https://github.com/{HERMES_REPO}/tree/<commit>/optional-skills/<category>/<skill>")
    return None, (f"{host or 'that address'} is not a skill market Atlas can import from; "
                  f"the two it knows are clawhub.ai and the Hermes repository on GitHub")


# --------------------------------------------------------------------------
#   The card
# --------------------------------------------------------------------------

def card_text(ref: Ref) -> str:
    """The download card's words. Says what is sent, where, and what is NOT
    done yet - nothing is installed, nothing is turned on, nothing is run."""
    if ref.source == CLAWHUB:
        where = "clawhub.ai"
        what = (f"the skill name {ref.slug!r}"
                + (f", the owner {ref.owner!r}" if ref.owner else "")
                + (f" and the exact version {ref.version}" if ref.version
                   else " (and then the exact number of its newest version)"))
    else:
        where = "api.github.com and raw.githubusercontent.com"
        what = (f"the Hermes skill name {ref.slug!r}"
                + (f" in {ref.category!r}" if ref.category else "")
                + (f" at commit {ref.version[:12]}" if ref.version
                   else " (and then the exact commit it is read at)"))
    return (
        f"Download ONE skill from {SOURCE_NAMES[ref.source]} to check it: {ref.said()}\n"
        f"This PC will contact {where} and send only {what}. Nothing of yours goes "
        f"with it - no key, no memory, no file.\n"
        f"What happens next: the download is kept in a staging folder and scanned. "
        f"Nothing is installed, nothing is turned on and nothing in it is run. If "
        f"you then want it, installing it is its own card, and turning it on after "
        f"that is another.")


# --------------------------------------------------------------------------
#   Where things are kept
# --------------------------------------------------------------------------

def _packs():
    try:
        import jarvis_packs
        return jarvis_packs
    except Exception:                                  # noqa: BLE001 - absent
        return None


def imports_dir() -> Path:
    """The folder that holds the staging folder and the import ledger."""
    env = os.environ.get(DIR_ENV, "").strip()
    if env:
        return Path(env)
    packs = _packs()
    if packs is not None:
        try:
            return Path(packs.config_dir())
        except Exception:                              # noqa: BLE001
            pass
    return Path.home() / ".openjarvis"


def _addon():
    """jarvis_addon_check, or None on an older install."""
    try:
        import jarvis_addon_check
        return jarvis_addon_check
    except Exception:                                   # noqa: BLE001
        return None


def staging_dir() -> Path:
    return imports_dir() / STAGING_NAME


def ledger_path() -> Path:
    return imports_dir() / LEDGER_NAME


def read_ledger() -> dict:
    """{"schema": 1, "checks": [...]}. A damaged ledger reads as empty, and
    an empty ledger installs nothing (there is no pin to install against)."""
    try:
        data = json.loads(ledger_path().read_text(encoding="utf-8"))
    except Exception:                                  # noqa: BLE001
        return {"schema": SCHEMA, "checks": []}
    if not isinstance(data, dict) or not isinstance(data.get("checks"), list):
        return {"schema": SCHEMA, "checks": []}
    return data


def _write_ledger(data: dict) -> bool:
    path = ledger_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
        os.replace(tmp, path)
        return True
    except OSError:
        return False


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _git_blob_sha(data: bytes) -> str:
    """The id git gives a file's bytes - what GitHub lists for it at a commit."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()  # noqa: S324 - git's own id, not a password


# --------------------------------------------------------------------------
#   The network: https GETs to the allowed hosts, and nothing else
# --------------------------------------------------------------------------

class FetchError(Exception):
    """A request that failed or was refused. Its words are for the owner."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Follow a redirect only to https on an allowed host (ClawHub may hand an
    archive to a file host of its own; anything else is refused)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        target = urllib.parse.urlsplit(newurl)
        host = (target.hostname or "").lower()
        if target.scheme != "https" or not _host_ok(host):
            raise FetchError(f"the market sent the download on to {host or 'another address'}, "
                             f"which is not a host Atlas imports from, so it was not followed")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _host_ok(host: str) -> bool:
    return host in ALLOWED_HOSTS


def _http_get(url: str, *, limit: int) -> tuple:
    """(status, content type, body bytes) for one https GET to an allowed host.

    No cookie, no auth header, no proxy setting of Atlas's own; the body is read
    up to `limit` bytes and a longer one is refused, never cut.
    """
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or not _host_ok((parts.hostname or "").lower()):
        raise FetchError(f"{parts.hostname or url!r} is not a host Atlas imports from")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT,
                                                   "Accept": "*/*"})
    opener = urllib.request.build_opener(_NoRedirect())
    try:
        with opener.open(request, timeout=TIMEOUT) as resp:  # noqa: S310 - https and host checked above
            status = int(getattr(resp, "status", 200) or 200)
            ctype = str(resp.headers.get("Content-Type") or "")
            declared = resp.headers.get("Content-Length")
            if declared and declared.isdigit() and int(declared) > limit:
                raise FetchError(f"the market's answer is larger than {limit // 1024} KB, "
                                 f"which is far more than a skill needs, so it was not read")
            body = resp.read(limit + 1)
    except urllib.error.HTTPError as exc:
        return int(exc.code), str(exc.headers.get("Content-Type") or ""), b""
    except FetchError:
        raise
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise FetchError(f"the market could not be reached ({type(exc).__name__})") from exc
    if len(body) > limit:
        raise FetchError(f"the market's answer is larger than {limit // 1024} KB, which "
                         f"is far more than a skill needs, so it was not read")
    return status, ctype, body


@dataclass
class Deps:
    """The seams a suite replaces: the GET, the gate, and the clock."""

    http_get: Callable[..., tuple] = _http_get
    gate: Optional[Callable[..., Any]] = None
    now: Callable[[], float] = time.time
    fetched: list = field(default_factory=list)


def _get(deps: Deps, url: str, *, limit: int) -> tuple:
    deps.fetched.append(url)
    return deps.http_get(url, limit=limit)


def _get_json(deps: Deps, url: str, *, what: str) -> Any:
    status, _ctype, body = _get(deps, url, limit=MAX_JSON)
    if status == 404:
        raise FetchError(f"{what} was not found")
    if status == 429:
        raise FetchError("the market asked Atlas to slow down; try again in a few minutes")
    if status != 200:
        raise FetchError(f"the market answered {status} for {what}")
    try:
        return json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise FetchError(f"the market's answer for {what} could not be read") from exc


# --------------------------------------------------------------------------
#   ClawHub
# --------------------------------------------------------------------------

_BAD_VERDICTS = ("malicious", "suspicious", "malware", "blocked")


def _clawhub_url(path: str, **params) -> str:
    query = urllib.parse.urlencode({k: v for k, v in params.items() if v})
    return f"{CLAWHUB_API}{path}" + (f"?{query}" if query else "")


def _verdict_words(block: Any) -> list:
    """Every verdict-like word in a ClawHub moderation or scan block."""
    out = []
    if not isinstance(block, dict):
        return out
    for key in ("verdict", "status", "result", "scanVerdict"):
        value = block.get(key)
        if isinstance(value, str) and value.strip():
            out.append(value.strip().lower())
    return out


def _clawhub_market_says(detail: dict, scan: Any) -> tuple:
    """(refusal words or "", one plain line of what ClawHub said)."""
    mod = detail.get("moderation") if isinstance(detail, dict) else None
    if isinstance(mod, dict):
        if mod.get("isMalwareBlocked"):
            return "ClawHub itself has blocked this skill as malware", ""
        if mod.get("isSuspicious"):
            return "ClawHub itself marks this skill as suspicious", ""
        for word in _verdict_words(mod):
            if any(bad in word for bad in _BAD_VERDICTS):
                return f"ClawHub's own check says {word!r}", ""
    security = scan.get("security") if isinstance(scan, dict) else None
    if isinstance(security, dict):
        for word in _verdict_words(security):
            if any(bad in word for bad in _BAD_VERDICTS):
                return f"ClawHub's scan of this version says {word!r}", ""
        if security.get("hasScanResult"):
            words = _verdict_words(security)
            return "", ("ClawHub's own scan of this version: "
                        + (words[0] if words else "finished, with no problem named"))
    return "", "ClawHub has no finished scan of this version (that is not a pass)"


def _fetch_clawhub(ref: Ref, deps: Deps) -> dict:
    """{files: {path: bytes} | archive: bytes, version, urls, market} or raise."""
    detail = _get_json(deps, _clawhub_url(f"/skills/{urllib.parse.quote(ref.slug)}",
                                          owner=ref.owner),
                       what=f"the ClawHub skill {ref.slug!r}")
    if not isinstance(detail, dict):
        raise FetchError("ClawHub's answer about that skill could not be read")
    skill = detail.get("skill") if isinstance(detail.get("skill"), dict) else {}
    owner = detail.get("owner") if isinstance(detail.get("owner"), dict) else {}
    handle = str(owner.get("handle") or "").lstrip("@")
    if ref.owner and handle and handle.lower() != ref.owner.lower():
        raise FetchError(f"that ClawHub skill belongs to {handle!r}, not {ref.owner!r}")
    canonical = str(skill.get("slug") or ref.slug).strip().lower()
    if not _SLUG.match(canonical):
        raise FetchError("ClawHub named the skill with a name Atlas cannot use")
    version = ref.version
    if not version:
        latest = detail.get("latestVersion") if isinstance(detail.get("latestVersion"), dict) else {}
        m = _SEMVER.match(str(latest.get("version") or "").strip())
        if not m:
            raise FetchError("ClawHub did not say which version is the newest, so "
                             "there is no exact version to pin")
        version = m.group(1)
    refused, _ = _clawhub_market_says(detail, None)
    if refused:
        raise FetchError(refused + ", so nothing was downloaded")
    try:
        scan = _get_json(deps, _clawhub_url(f"/skills/{urllib.parse.quote(canonical)}/scan",
                                            version=version),
                         what="ClawHub's scan of that version")
    except FetchError:
        scan = None
    refused, market_line = _clawhub_market_says(detail, scan)
    if refused:
        raise FetchError(refused + ", so nothing was downloaded")
    url = _clawhub_url("/download", slug=canonical, version=version, owner=ref.owner)
    status, ctype, body = _get(deps, url, limit=MAX_ARCHIVE)
    if status == 410:
        raise FetchError(f"ClawHub has withdrawn version {version} of that skill")
    if status == 429:
        raise FetchError("the market asked Atlas to slow down; try again in a few minutes")
    if status != 200:
        raise FetchError(f"ClawHub answered {status} for the download")
    if not body.startswith(b"PK"):
        if "json" in ctype.lower() or body[:1] in (b"{", b"["):
            raise FetchError("ClawHub keeps this skill on GitHub rather than hosting it "
                             "itself, and that kind is not imported yet")
        raise FetchError("ClawHub's download was not a .zip archive")
    files = _files_of_archive(body)
    return {"archive": _zip_of(_skill_name_in(files, canonical), files),
            "market_sha256": sha256_bytes(body), "version": version, "slug": canonical,
            "owner": handle or ref.owner, "market": market_line,
            "summary": str(skill.get("summary") or "")[:300]}


# --------------------------------------------------------------------------
#   Hermes (the official repository on GitHub)
# --------------------------------------------------------------------------

def _gh_contents(deps: Deps, path: str, commit: str) -> Any:
    url = (f"{GITHUB_API}/repos/{HERMES_REPO}/contents/"
           f"{urllib.parse.quote(path)}?ref={commit}")
    return _get_json(deps, url, what=f"the Hermes folder {path!r}")


def _hermes_commit(ref: Ref, deps: Deps) -> str:
    if ref.version:
        return ref.version
    data = _get_json(deps, f"{GITHUB_API}/repos/{HERMES_REPO}/commits/main",
                     what="the Hermes repository's newest commit")
    sha = str((data or {}).get("sha") or "").lower() if isinstance(data, dict) else ""
    if not _COMMIT.match(sha):
        raise FetchError("GitHub did not give an exact commit for the Hermes repository, "
                         "so there is nothing exact to pin")
    return sha


def _hermes_folder(ref: Ref, commit: str, deps: Deps) -> tuple:
    """(repository path of the skill's folder, its listing)."""
    tried = []
    if ref.category:
        for root in HERMES_ROOTS:
            path = f"{root}/{ref.category}/{ref.slug}"
            tried.append(path)
            try:
                listing = _gh_contents(deps, path, commit)
            except FetchError:
                continue
            if isinstance(listing, list):
                return path, listing
        raise FetchError(f"there is no Hermes skill {ref.category}/{ref.slug}")
    probes = 0
    for root in HERMES_ROOTS:
        try:
            cats = _gh_contents(deps, root, commit)
        except FetchError:
            continue
        for row in cats if isinstance(cats, list) else []:
            if not isinstance(row, dict) or row.get("type") != "dir":
                continue
            cat = str(row.get("name") or "")
            if not _PART.match(cat):
                continue
            probes += 1
            if probes > MAX_CATEGORY_PROBES:
                raise FetchError("that name was not found in the first folders looked in; "
                                 "name it as hermes:<category>/<skill>")
            path = f"{root}/{cat}/{ref.slug}"
            try:
                listing = _gh_contents(deps, path, commit)
            except FetchError:
                continue
            if isinstance(listing, list):
                return path, listing
    raise FetchError(f"there is no Hermes skill named {ref.slug!r}")


def _hermes_files(folder: str, listing: list, commit: str, deps: Deps) -> dict:
    """{relative path: bytes}, every file checked against its git hash."""
    files: dict = {}
    queue = [("", listing, 0)]
    while queue:
        prefix, rows, depth = queue.pop(0)
        for row in rows if isinstance(rows, list) else []:
            if not isinstance(row, dict):
                continue
            name = str(row.get("name") or "")
            kind = str(row.get("type") or "")
            if not name or name in (".", "..") or "/" in name or "\\" in name:
                raise FetchError(f"the Hermes folder lists a name Atlas will not use ({name!r})")
            rel = f"{prefix}{name}"
            if kind == "dir":
                if depth + 1 > MAX_DEPTH:
                    raise FetchError("that Hermes skill has folders nested too deep")
                queue.append((rel + "/", _gh_contents(deps, f"{folder}/{rel}", commit),
                              depth + 1))
                continue
            if kind != "file":
                raise FetchError(f"that Hermes skill holds a {kind or 'strange'} entry "
                                 f"({rel!r}), and a skill is only ever plain files")
            if len(files) + 1 > MAX_FILES:
                raise FetchError(f"that Hermes skill has more than {MAX_FILES} files")
            size = row.get("size")
            if isinstance(size, int) and size > MAX_FILE:
                raise FetchError(f"{rel!r} is larger than {MAX_FILE // 1024} KB")
            raw_url = (f"{GITHUB_RAW}/{HERMES_REPO}/{commit}/"
                       f"{urllib.parse.quote(folder + '/' + rel)}")
            status, _ctype, body = _get(deps, raw_url, limit=MAX_FILE)
            if status != 200:
                raise FetchError(f"GitHub answered {status} for {rel!r}")
            want = str(row.get("sha") or "").lower()
            if not want or _git_blob_sha(body) != want:
                raise FetchError(f"{rel!r} did not match the hash GitHub lists for it at "
                                 f"that commit, so nothing was kept")
            files[rel] = body
    if "SKILL.md" not in files:
        raise FetchError("that Hermes folder has no SKILL.md, so it is not a skill")
    return files


def _zip_of(top: str, files: dict) -> bytes:
    """A deterministic .zip of `files` under one top folder: same files, same
    bytes, every time - so the pin of a Hermes skill is reproducible."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel in sorted(files):
            info = zipfile.ZipInfo(f"{top}/{rel}", date_time=(1980, 1, 1, 0, 0, 0))
            info.external_attr = 0o100644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, files[rel])
    return buf.getvalue()


def _skill_name_in(files: dict, fallback: str) -> str:
    """The `name:` a SKILL.md's front matter gives, else `fallback`. Read only
    to name the top folder of the staged .zip - the pack scanner and the skill
    library decide everything else about the skill."""
    text = files.get("SKILL.md", b"")
    try:
        text = text.decode("utf-8") if isinstance(text, bytes) else str(text)
    except UnicodeDecodeError:
        return fallback
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return fallback
    for line in lines[1:60]:
        if line.strip() == "---":
            break
        if line.startswith("name:"):
            value = line[5:].strip().strip("'\"").strip()
            return value if _PART.match(value) and ".." not in value else fallback
    return fallback


def _files_of_archive(archive: bytes) -> dict:
    """{relative path: bytes} from a market's .zip, with ONE wrapper folder
    taken off when every file sits inside it. Every bound is a refusal."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(archive))
    except zipfile.BadZipFile as exc:
        raise FetchError("the market's download was not a readable .zip") from exc
    files: dict = {}
    total = 0
    with zf:
        for info in zf.infolist():
            name = str(info.filename or "").replace("\\", "/")
            if not name or name.endswith("/") or name.startswith("__MACOSX/"):
                continue
            parts = name.split("/")
            if (name.startswith("/") or ":" in name
                    or any(p in ("", ".", "..") for p in parts)):
                raise FetchError(f"the download holds a file with a name that is not a "
                                 f"plain name ({name!r}), so it was not kept")
            if ((info.external_attr >> 16) & 0o170000) == 0o120000:
                raise FetchError(f"the download holds a link ({name!r}), and a skill "
                                 f"is only ever plain files")
            if len(files) + 1 > MAX_FILES:
                raise FetchError(f"the download holds more than {MAX_FILES} files")
            total += int(info.file_size or 0)
            if int(info.file_size or 0) > MAX_FILE or total > 4 * MAX_ARCHIVE:
                raise FetchError("the download unpacks to far more than a skill needs")
            files[name] = zf.read(info)
    tops = {n.split("/", 1)[0] for n in files}
    if len(tops) == 1 and all("/" in n for n in files):
        top = next(iter(tops)) + "/"
        files = {n[len(top):]: b for n, b in files.items()}
    if "SKILL.md" not in files:
        raise FetchError("the download has no SKILL.md at its top, so it is not a skill")
    return files


def _fetch_hermes(ref: Ref, deps: Deps) -> dict:
    commit = _hermes_commit(ref, deps)
    folder, listing = _hermes_folder(ref, commit, deps)
    files = _hermes_files(folder, listing, commit, deps)
    category = folder.split("/")[1] if folder.count("/") >= 2 else ref.category
    return {"archive": _zip_of(_skill_name_in(files, ref.slug), files),
            "market_sha256": "", "version": commit,
            "slug": ref.slug, "category": category, "path": folder,
            "market": ("read from the official Hermes repository at one exact commit; "
                       "every file matched GitHub's own hash for it"),
            "summary": ""}


# --------------------------------------------------------------------------
#   1. Check: ONE card, then download, stage, scan, pin
# --------------------------------------------------------------------------

def _gate_check(deps: Deps, detail: dict, prompt: str):
    if deps.gate is not None:
        return deps.gate(ACTION, detail=detail, prompt=prompt)
    try:
        import jarvis_gate
    except Exception as exc:                            # noqa: BLE001
        class _No:
            allowed, tier, reason = False, "unknown", f"the approval gate is not here ({exc})"
        return _No()
    return jarvis_gate.check(ACTION, detail=detail, prompt=prompt)


def _answer(ok: bool, **kw) -> dict:
    out = {"ok": ok, "installed": False, "trust": TRUST_LINE}
    out.update(kw)
    return out


def check(text: Any, *, deps: Optional[Deps] = None,
          card_lines: Optional[list] = None) -> dict:
    """Name one skill; ONE card; then fetch it, stage it, scan it and pin it.

    Writes only into the staging folder and the import ledger. Installs
    nothing, turns nothing on and runs nothing. `card_lines` are put at the top
    of the card as they are (the agent's reasons a fetch asks with extra care).
    """
    deps = deps or Deps()
    ref, why = parse_ref(text)
    if ref is None:
        return _answer(False, asked=False, fetched=False, error=why)
    packs = _packs()
    if packs is None:
        return _answer(False, asked=False, fetched=False,
                       error="the pack scanner is not beside this file, so nothing "
                             "would be scanned - nothing was downloaded")
    card = card_text(ref)
    lines = [str(x).strip() for x in (card_lines or []) if str(x).strip()]
    if lines:
        # Why this card asks with extra care (the agent's Gap-1 lines: outside
        # text was read this turn, the name was not typed by the owner, ...).
        card = "\n".join(lines) + "\n\n" + card
    verdict = _gate_check(deps, {"source": ref.source, "skill": ref.key,
                                 "version": ref.version}, card)
    tier = getattr(verdict, "tier", "unknown")
    if tier not in ("ask", "never"):
        return _answer(False, asked=False, fetched=False, tier=tier,
                       error=(f"downloading a skill needs a person to answer for it, and "
                              f"{ACTION} is tier {tier!r}. Set it to 'ask' in "
                              f"jarvis-framework.toml, or 'never' to switch imports off. "
                              f"Nothing was downloaded."))
    if not getattr(verdict, "allowed", False):
        return _answer(False, asked=tier == "ask", fetched=False, skill=ref.said(),
                       error=("not downloaded: " + str(getattr(verdict, "reason", "")
                                                       or "the card was not approved")))
    try:
        got = _fetch_clawhub(ref, deps) if ref.source == CLAWHUB else _fetch_hermes(ref, deps)
    except FetchError as exc:
        return _answer(False, asked=True, fetched=False, skill=ref.said(),
                       error=f"{exc}. Nothing was installed.", fetched_urls=list(deps.fetched))
    archive = got["archive"]
    # Fixed rules (the owner, 2026-12-26): leave code and unreadable files out,
    # swap other apps' tool names for Atlas's, and read the left-out code for
    # danger first. What is staged, scanned, pinned and installed is that copy.
    fit: dict = {}
    addon = _addon()
    if addon is not None:
        fit, adapted = addon.adapt_zip(archive)
        if adapted:
            archive = adapted
    digest = sha256_bytes(archive)
    final = Ref(ref.source, got["slug"], owner=got.get("owner", "") if ref.source == CLAWHUB else "",
                category=got.get("category", "") if ref.source == HERMES else "",
                version=got["version"])
    folder = staging_dir()
    try:
        folder.mkdir(parents=True, exist_ok=True)
        safe = re.sub(r"[^a-z0-9._-]+", "-", f"{final.source}-{final.slug}-{final.version[:40]}")
        staged = folder / f"{safe}-{digest[:12]}.zip"
        staged.write_bytes(archive)
    except OSError as exc:
        return _answer(False, asked=True, fetched=True, skill=final.said(),
                       error=f"the download could not be kept in the staging folder ({exc}). "
                             f"Nothing was installed.")
    try:
        if fit.get("verdict") == "dont":
            report = {"verdict": "refuse",
                      "refusal": "; ".join(fit.get("reasons") or [])[:600]}
        else:
            report = packs.scan_source(str(staged))
    except Exception as exc:                            # noqa: BLE001 - the scan
        report = {"verdict": "refuse",
                  "refusal": f"the scan could not finish ({type(exc).__name__})"}
    verdict_word = str(report.get("verdict") or "")
    pin = {
        "key": final.key, "source": final.source, "slug": final.slug,
        "owner": final.owner, "category": final.category,
        "version": final.version, "archive_sha256": digest,
        "archive_bytes": len(archive), "staged": str(staged),
        # The SHA-256 of the archive exactly as ClawHub served it ("" for
        # Hermes, whose files are checked one by one against git instead).
        # `archive_sha256` above is the staged .zip's - the bytes the scan read
        # and the only bytes `install` will accept.
        "market_sha256": got.get("market_sha256", ""),
        "urls": list(deps.fetched),
        "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(deps.now())),
        "market": got.get("market", ""),
        "scan_verdict": verdict_word,
        "pack_name": str((report.get("pack") or {}).get("name") or ""),
        "installed_as": "",
        "warnings": list(fit.get("reasons") or []),
        "left_out": list(fit.get("left_out") or []),
        "swapped": list(fit.get("swapped") or []),
    }
    ledger = read_ledger()
    checks = [c for c in ledger.get("checks", [])
              if isinstance(c, dict) and not (c.get("key") == pin["key"]
                                              and c.get("version") == pin["version"])]
    checks.append(pin)
    ledger["checks"] = checks[-50:]
    ledger["schema"] = SCHEMA
    saved = _write_ledger(ledger)
    refused = verdict_word in ("refuse", "malformed")
    try:
        said = report.get("sentences") or packs.sentences(report)
    except Exception:                                   # noqa: BLE001
        said = {}
    if refused:
        try:
            staged.unlink()
        except OSError:
            pass
    next_line = ("" if refused else
                 f"If you want it, say \"install {final.said()}\" - that is its own card, "
                 f"and it installs these exact bytes, turned OFF.")
    return _answer(
        not refused, asked=True, fetched=True, skill=final.said(),
        verdict=verdict_word, report=report, sentences=said,
        refusal=str(report.get("refusal") or ""), pin=pin, market=got.get("market", ""),
        summary=got.get("summary", ""), ledger_saved=saved, fit=fit,
        error=("the scan refused it: " + str(report.get("refusal") or verdict_word)
               + ". Nothing was installed, and the download was deleted.") if refused else "",
        note=("Checked only: nothing was installed and nothing was turned on. "
              + next_line).strip())


# --------------------------------------------------------------------------
#   2. Install: only what was checked, byte for byte
# --------------------------------------------------------------------------

def _matching_check(ref: Ref) -> Optional[dict]:
    """The newest recorded check for this skill (and version, when named)."""
    rows = [c for c in read_ledger().get("checks", []) if isinstance(c, dict)]
    want_key = ref.key
    hits = []
    for row in rows:
        same = row.get("key") == want_key
        if not same and ref.source == CLAWHUB and not ref.owner:
            same = (row.get("source") == CLAWHUB and row.get("slug") == ref.slug)
        if not same and ref.source == HERMES and not ref.category:
            same = (row.get("source") == HERMES and row.get("slug") == ref.slug)
        if same and (not ref.version or row.get("version") == ref.version):
            hits.append(row)
    return hits[-1] if hits else None


def staged_for(text: Any) -> tuple:
    """(path to the checked archive, its pin, "") or (None, None, why not).

    The archive must still hash to the pin recorded when it was checked: if a
    single byte changed, it is refused and the owner is told to check again.
    """
    ref, why = parse_ref(text)
    if ref is None:
        return None, None, why
    pin = _matching_check(ref)
    if pin is None:
        return None, None, (f"{ref.said()} has not been checked yet. Say \"check "
                            f"{ref.said()}\" first: it downloads and scans it behind its "
                            f"own card, and installs nothing")
    if str(pin.get("scan_verdict")) in ("refuse", "malformed"):
        return None, None, (f"the last check of {pin.get('key')}@{pin.get('version')} "
                            f"was refused by the scan, so it cannot be installed")
    path = Path(str(pin.get("staged") or ""))
    try:
        if path.resolve().parent != staging_dir().resolve():
            return None, None, "that check's file is not in the staging folder"
        data = path.read_bytes()
    except OSError:
        return None, None, (f"the checked download of {pin.get('key')} is gone from the "
                            f"staging folder; check it again")
    if sha256_bytes(data) != str(pin.get("archive_sha256") or ""):
        return None, None, (f"the checked download of {pin.get('key')} changed after it "
                            f"was checked, so it was NOT installed; check it again")
    return path, pin, ""


def origin_of(pin: dict) -> dict:
    """The block the pack ledger keeps for an imported skill."""
    return {
        "market": str(pin.get("source") or ""),
        "skill": str(pin.get("key") or ""),
        "version": str(pin.get("version") or ""),
        "archive_sha256": str(pin.get("archive_sha256") or ""),
        "market_sha256": str(pin.get("market_sha256") or ""),
        "urls": [str(u) for u in (pin.get("urls") or []) if isinstance(u, str)],
        "fetched_at": str(pin.get("fetched_at") or ""),
        "market_said": str(pin.get("market") or ""),
    }


def _changes_line(pin: dict) -> str:
    left, swapped = pin.get("left_out") or [], pin.get("swapped") or []
    warnings = pin.get("warnings") or []
    parts = []
    if warnings:
        parts.append("warnings: " + "; ".join(str(x) for x in warnings[:4]))
    if left:
        parts.append(f"{len(left)} code or unreadable file(s) left out "
                     f"({', '.join(str(x) for x in left[:4])})")
    if swapped:
        parts.append("tool names changed: " + "; ".join(str(x) for x in swapped[:6]))
    return (" Changed for Atlas: " + "; ".join(parts) + ".") if parts else ""


def origin_line(pin: dict) -> str:
    """What the install card says about where this came from."""
    return (f"From {SOURCE_NAMES.get(str(pin.get('source')), 'an outside market')}: "
            f"{pin.get('key')} version {str(pin.get('version'))[:40]}, locked to the "
            f"download checked at {pin.get('fetched_at')} (SHA-256 "
            f"{str(pin.get('archive_sha256'))[:16]}...). It is installed OFF and is never "
            f"updated on its own." + _changes_line(pin))


def install(text: Any, *, accept_warnings: bool = False) -> dict:
    """Install the checked bytes through the existing door, turned OFF.

    `accept_warnings` is for the apps' Add button, which sits under the check's
    warnings. Chat does not pass it.
    """
    path, pin, why = staged_for(text)
    if path is None:
        return _answer(False, asked=False, error=why + ". Nothing was installed.")
    packs = _packs()
    if packs is None:
        return _answer(False, asked=False,
                       error="the pack manager is not beside this file, so nothing was installed")
    out = packs.install_pack(str(path), accept_warnings=accept_warnings,
                             origin=origin_of(pin), origin_note=origin_line(pin))
    out = dict(out or {})
    if out.get("needs") == "accept_warnings":
        out["reason"] = ("This skill has warnings. Read them in Settings, Skills, "
                         "\"Check an add-on first\", and press Add there.")
    out["trust"] = TRUST_LINE
    out["skill"] = f"{pin.get('key')}@{pin.get('version')}"
    out["pin"] = origin_of(pin)
    if out.get("installed"):
        ledger = read_ledger()
        for row in ledger.get("checks", []):
            if (isinstance(row, dict) and row.get("key") == pin.get("key")
                    and row.get("version") == pin.get("version")):
                row["installed_as"] = str(out.get("name") or "")
        _write_ledger(ledger)
    return out


def list_checks() -> dict:
    """What has been checked, newest last. Reads only."""
    rows = []
    for row in read_ledger().get("checks", []):
        if not isinstance(row, dict):
            continue
        rows.append({k: row.get(k) for k in ("key", "version", "fetched_at",
                                             "scan_verdict", "installed_as",
                                             "archive_sha256", "market")})
    return {"ok": True, "checks": rows, "trust": TRUST_LINE}


if __name__ == "__main__":                              # pragma: no cover
    import sys
    if len(sys.argv) == 2 and sys.argv[1] == "list":
        print(json.dumps(list_checks(), indent=2))
    else:
        print("usage: jarvis_skill_import.py list")
