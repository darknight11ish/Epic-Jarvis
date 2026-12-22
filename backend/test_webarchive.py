"""test_webarchive.py - old or deleted pages from the web archive
(jarvis_webarchive.py).

    python3 backend/test_webarchive.py

Standard library only; NO test here touches the real network: every fetch is
injected and the name lookup is replaced.

What it proves:

 1. A private, local or credential-carrying address is refused with no card
    and no request.
 2. The card names the address and says archive.org is told it.
 3. The lookup asks only archive.org, falls back to CDX, and the answer says
    it is an archived copy with its capture date.
 4. A gone page is offered the archive in words only; a page that merely
    refuses (403) is not; the switch turns it all off.
 5. The chat phrase is this, not a read of the page as it is now.
"""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import traceback
import urllib.error
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_webarchive.py", "jarvis_readpage.py", "jarvis_local_http.py",
                "jarvis_search.py", "jarvis_agent.py", "jarvis_quick.py")

TMP = tempfile.mkdtemp()
os.environ["JARVIS_CONFIG_DIR"] = TMP

import jarvis_agent as AG  # noqa: E402
import jarvis_local_http as LH  # noqa: E402
import jarvis_readpage as RP  # noqa: E402
import jarvis_search as WS  # noqa: E402
import jarvis_webarchive as WA  # noqa: E402

WS.settings_path = lambda: Path(TMP) / "web-search.json"

NAMES = {"example.com": ["93.184.216.34"], "nas": ["192.168.1.5"],
         "inside.example.com": ["10.0.0.4"], "gone.example.org": []}
LH._resolved_addresses = lambda host: [__import__("ipaddress").ip_address(a)
                                       for a in NAMES.get(host, [host] if host[:1].isdigit()
                                                          else [])]

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def refused(url):
    try:
        WA.prepare(url)
    except WA.ArchiveError as exc:
        return str(exc)
    return ""


def t_private_and_secret_addresses():
    for url in ("http://127.0.0.1/a", "http://192.168.1.1/", "http://nas/files",
                "http://inside.example.com/x", "http://printer.local/", "http://box.ts.net/a",
                "http://localhost:8080/", "https://user:pw@example.com/",
                "https://example.com/a?token=abc", "https://example.com/a?access_token=1",
                "https://example.com/a?email=me%40x.com", "https://example.com/a?user=bob",
                "https://example.com/u/bob@mail.com",
                "https://example.com/reset/9f8e7d6c5b4a39281706",
                "https://example.com/a?q=Zk3J9sLq0PdX7mNv2RtY8aBc",
                "https://example.com:8443/admin", "ftp://example.com/a", ""):
        check(f"refused, no card: {url!r}", refused(url) != "")
    for url in ("https://example.com/", "https://example.com/news/2024/how-to-descale-a-kettle",
                "https://example.com/watch?v=dQw4w9WgXcQ", "https://example.com/p?id=123",
                "https://gone.example.org/old-page"):
        check(f"allowed: {url}", refused(url) == "", refused(url))


def t_dates_and_card():
    for given, digits in (("2023", "2023"), ("2023-05-04", "20230504"), ("May 2023", "202305"),
                          ("4th May 2023", "20230504"), ("May 4, 2023", "20230504"), ("", "")):
        check(f"date {given!r}", WA.parse_date(given)[0] == digits, WA.parse_date(given))
    for bad in ("yesterday", "2023-13-01", "1960"):
        try:
            WA.parse_date(bad)
            check(f"bad date {bad!r}", False)
        except WA.ArchiveError:
            check(f"bad date {bad!r}", True)
    card = WA.describe(WA.prepare("https://example.com/a#frag", "May 2023"))
    check("card: address without the fragment", "https://example.com/a\n" in card, card)
    check("card: archive.org is told", "archive.org" in card and "tell it this" in card)
    check("card: the date", "May 2023" in card)


HTML = b"<html><head><title>Old</title></head><body><main><p>" + b"The old words. " * 20 + \
    b"</p></main></body></html>"


def fake(seen, *, available=True, cdx=True):
    def fetch(url, limit):
        seen.append(url)
        if url.startswith(WA.AVAILABLE_URL):
            snap = {"closest": {"status": "200", "timestamp": "20240303120000",
                                "url": "http://evil.example/"}} if available else {}
            return json.dumps({"archived_snapshots": snap}).encode(), "application/json"
        if url.startswith(WA.CDX_URL):
            rows = [["timestamp"], ["20230101000000"]] if cdx else []
            return json.dumps(rows).encode(), "application/json"
        return HTML, "text/html"
    return WA.Deps(fetch=fetch)


def t_lookup():
    seen = []
    out = WA.run(WA.prepare("https://example.com/a"), deps=fake(seen))
    check("an archived copy with its date",
          out.get("ok") and out["archived"] and out["captured"] == "3 March 2024", out)
    check("told to say so", "archived copy" in out["tell_the_owner"])
    check("only archive.org is asked",
          all(u.startswith(("https://archive.org/", "https://web.archive.org/")) for u in seen),
          seen)
    check("the copy's address is built here",
          seen[-1] == "https://web.archive.org/web/20240303120000id_/https://example.com/a")
    seen = []
    out = WA.run(WA.prepare("https://example.com/a"), deps=fake(seen, available=False))
    check("CDX when availability says nothing", out.get("captured") == "1 January 2023", out)
    out = WA.run(WA.prepare("https://example.com/a"),
                 deps=fake([], available=False, cdx=False))
    check("no copy is said plainly", not out["ok"] and "no saved copy" in out["why"], out)
    check("redirects stay on archive.org",
          not WA._is_archive("http://web.archive.org/x")
          and not WA._is_archive("https://example.com/"))


def t_gone_page_is_offered():
    def failing(code):
        def fetch(url):
            raise urllib.error.HTTPError(url, code, "no", {}, io.BytesIO())
        return RP.Deps(fetch=fetch)
    page = RP.Page("https://example.com/dead")
    for code in (404, 410):
        out = RP.run(page, deps=failing(code))
        check(f"{code}: offered", out.get("gone") is True and "web archive" in out["why"], out)
    for code in (403, 500):
        check(f"{code}: not offered", "web archive" not in RP.run(page, deps=failing(code))["why"])
    try:
        RP.prepare("https://gone.example.org/x")
        check("a site that is gone is offered", False)
    except RP.ReadError as exc:
        check("a site that is gone is offered", "web archive" in str(exc), exc)
    check("never offered for a private address",
          RP.archive_offer("http://192.168.1.1/x") == "")


def t_switch():
    WS.set_archive(False)
    check("off: refused", "switched off" in refused("https://example.com/"))
    check("off: no offer", RP.archive_offer("https://example.com/x") == "")
    check("off: the tool is not offered", "web_archive" not in AG.offered_tools(["web_archive"]))
    WS.set_archive(True)
    check("on: offered to the model", "web_archive" in AG.offered_tools(["web_archive"]))
    code, out = WS.handle_settings({"archive": "yes"})
    check("the route wants true or false", code == 400, out)


def t_chat_phrase():
    import jarvis_quick as Q
    for said in ("show the old version of https://example.com/a",
                 "Show me the archived copy of example.com/a from March 2024",
                 "what did this page say before? https://example.com/a"):
        got = Q._web_archive_intent(said, said.lower())
        check(f"web archive: {said!r}", got is not None and got.name == "web_archive", got)
    got = Q._web_archive_intent("show the old version of https://example.com/a from May 2023",
                                "show the old version of https://example.com/a from may 2023")
    check("its date", got.f["date"] == "May 2023", got.f)
    for said in ("read https://example.com/a", "show the old chats",
                 "what did I say before"):
        check(f"not web archive: {said!r}", Q._web_archive_intent(said, said.lower()) is None)


def main() -> int:
    for name, fn in sorted(globals().items()):
        if name.startswith("t_") and callable(fn):
            try:
                fn()
            except Exception:
                check(name, False, traceback.format_exc())
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
