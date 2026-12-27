"""jarvis_products.py - the product list under a shopping answer.

THE OWNER'S ASK (2026-12-27): answers like other assistants give for product
research - a list he can sort, names that open the page, and next steps to tap.

WHAT IT DOES. When a web search is a shopping search, plain code turns the
results the search already returned into one small card: each item's title,
site, address and a line of the page's own words, plus a few next steps. The
AI model writes NONE of it, so a link can never be invented: the name and the
address come from the same search result.

WHERE PRICES, STARS AND PICTURES COME FROM (the owner's choice, "all three as
choices", default not decided: Answer buttons, "Product prices and pictures").
  none     (default) nothing more is sent; the list shows names and links only.
  pages    the listed pages are opened and the facts each shop publishes about
           its own product (schema.org) are read. Guards as "read me this
           page": no private addresses, no cookies, robots.txt obeyed. Each
           shop sees this PC's address.
  serpapi  the search words also go to serpapi.com (Google Shopping) with the
           owner's own key. Needs the cloud switch; Lockdown refuses it.
The AI model writes none of it either way.

NO CONFLICT OF INTEREST (the owner, 2026-12-27). Atlas takes no money from
anyone and orders nothing for pay: the list keeps the search's own relevance
order, sorting is by price or stars only, advertising redirects are left out,
a page the search marks as an ad is labelled, and affiliate and tracking
codes are cut off every link, so a tap pays nobody.

The card is kept by jarvis_visuals (the same in-memory store as the other
picture cards) and drawn by both apps; docs/JARVIS-API.md says the shape.
"""
from __future__ import annotations

import base64
import json
import os
import re
import threading
import time
import unicodedata
import urllib.parse
import urllib.request
from typing import Optional

TYPE = "products"
MAX_ITEMS = 6
MAX_TITLE = 60
MAX_NAME = 110
MAX_WHY = 180
MAX_URL = 600

#: A search is a shopping search when jarvis_search says so, or it plainly is.
_SHOPPISH = re.compile(
    r"\b(?:buy|price|prices|deal|deals|cheap(?:est|er)?|under \$?\d+|"
    r"best .{0,60}\b(?:for|under)|review(?:s|ed)?|vs\.?|compare)\b", re.I)

#: Characters that are never drawn (the same ones jarvis_visuals strips).
_STRIP = re.compile(r"[<>{}`\\]")

SOURCES = ("none", "pages", "serpapi")
KEY_TARGET = "Jarvis Backend/SerpApi key"
KEY_ENV = "JARVIS_SERPAPI_KEY"
SERPAPI_HOST = "serpapi.com"
SEARCH_URL = "https://serpapi.com/search.json"
ACCOUNT_URL = "https://serpapi.com/account.json"
PAGE_SECONDS = 8.0        # all the pages together; a slow one is left without
MAX_IMAGE = 150_000       # bytes; a bigger picture is left out
_IMAGE_KINDS = ("image/jpeg", "image/png", "image/webp")

#: Added to the web search's card when this setting would send or open more.
CARD_PAGES = ("To show prices, stars and pictures, Atlas will also open the pages it "
              f"lists (up to {MAX_ITEMS}). Those shops will see this PC's address.")
CARD_SERPAPI = ("To show prices, stars and pictures, the same words also go to "
                "serpapi.com with your key.")

NEXT_STEPS = ("Which of these is most reliable and lasts longest?",
              "Compare the top two results",
              "Show cheaper options")


def is_shopping(query) -> bool:
    """True when these search words are about buying something."""
    words = str(query or "")
    try:
        import jarvis_search
        if jarvis_search.wants_shopping(words):
            return True
    except Exception:                                       # noqa: BLE001
        pass
    return bool(_SHOPPISH.search(words))


def clean(text, cap: int) -> str:
    """Outside words, made safe to draw: one line, no control, invisible or
    markup characters, no web address, cut at a word."""
    said = "".join(c for c in str(text or "")
                   if unicodedata.category(c)[0] != "C" or c in " \t\n")
    said = re.sub(r"https?://\S+|\bwww\.\S+", "", _STRIP.sub("", said))
    said = " ".join(said.split())
    if len(said) <= cap:
        return said
    cut = said[:cap].rsplit(" ", 1)[0].rstrip(" ,.;:-")
    return (cut or said[:cap]) + "\u2026"


def site_of(url: str) -> str:
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


#: Query words that only tell someone who sent the visitor (affiliate and ad
#: tracking). Cut from every link; the page is the same without them.
_TRACKING = re.compile(
    r"^(?:utm_.*|gclid|gbraid|wbraid|dclid|fbclid|msclkid|yclid|tag|ascsubtag|"
    r"linkcode|linkid|camp|creative|creativeasin|ref|ref_|affid|aff_id|affiliate|"
    r"irclickid|irgwc|clickid|cjevent|ranmid|raneaid|ransiteid|sscid|awc|"
    r"epik|sfmc_id|mc_cid|mc_eid)$", re.I)
#: Links that only exist to be paid for: never listed.
_AD_HOSTS = ("googleadservices.com", "doubleclick.net", "googlesyndication.com",
             "adservice.google.com", "amazon-adsystem.com")
_AD_PATHS = ("/aclk", "/pagead/")
_AD_WORDS = re.compile(r"\b(?:sponsored|advertisement|promoted listing)\b", re.I)


def is_ad_link(url: str) -> bool:
    parts = urllib.parse.urlsplit(url)
    host = (parts.hostname or "").lower()
    if any(host == h or host.endswith("." + h) for h in _AD_HOSTS):
        return True
    return any(p in parts.path for p in _AD_PATHS)


def untracked(url: str) -> str:
    """The same address without affiliate and tracking codes."""
    parts = urllib.parse.urlsplit(url)
    path = re.sub(r"/ref=[^/]*$", "", parts.path)      # Amazon's path form
    keep = [(k, v) for k, v in urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
            if not _TRACKING.match(k)]
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, path,
                                    urllib.parse.urlencode(keep), ""))


def safe_url(url) -> str:
    """An https address with a plain host and nothing before it, else ""."""
    u = str(url or "").strip()
    if len(u) > MAX_URL or any(c <= " " or c in '"<>\\`{}' for c in u):
        return ""
    try:
        parts = urllib.parse.urlsplit(u)
    except ValueError:
        return ""
    if parts.scheme != "https" or "@" in parts.netloc or "." not in (parts.hostname or ""):
        return ""
    return u


def _item(row) -> Optional[dict]:
    if not isinstance(row, dict):
        return None
    url = safe_url(row.get("url"))
    name = clean(row.get("title"), MAX_NAME)
    if not url or not name or is_ad_link(url):
        return None
    url = untracked(url)
    ad = bool(_AD_WORDS.search(f"{row.get('title') or ''} {row.get('snippet') or ''}"))
    return {"name": name, "url": url, "site": site_of(url), "ad": ad,
            "why": clean(row.get("snippet"), MAX_WHY),
            "price": None, "price_words": "", "rating": None, "reviews": None,
            "image": ""}


def source() -> str:
    """Where prices and pictures come from: the owner's setting, else "none"."""
    try:
        import jarvis_answer_buttons as JAB
        got = str(JAB.current().get("prices") or "")
    except Exception:                                       # noqa: BLE001
        got = ""
    return got if got in SOURCES else "none"


def card_line(query) -> str:
    """The sentence the search's approval card adds, or ""."""
    if not is_shopping(query):
        return ""
    return {"pages": CARD_PAGES, "serpapi": CARD_SERPAPI if key() else ""}.get(source(), "")


# --------------------------------------------------------------------------
#   Pages: the facts a shop publishes about its own product (schema.org)
# --------------------------------------------------------------------------

_LD = re.compile(r"<script[^>]{0,400}?type\s*=\s*[\"']application/ld\+json[\"'][^>]{0,400}?>"
                 r"(.*?)</script>", re.I | re.S)


def _walk(node, depth: int = 0):
    if depth > 6:
        return
    if isinstance(node, list):
        for x in node[:60]:
            yield from _walk(x, depth + 1)
    elif isinstance(node, dict):
        yield node
        for k in ("@graph", "mainEntity", "itemListElement", "item"):
            if k in node:
                yield from _walk(node[k], depth + 1)


def _number(v, lo: float, hi: float) -> Optional[float]:
    if isinstance(v, bool):
        return None
    try:
        got = float(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        return None
    return got if lo <= got <= hi else None


def price_words(price, currency="USD") -> str:
    if price is None:
        return ""
    cur = clean(currency, 4).upper() or "USD"
    return f"${price:,.2f}" if cur == "USD" else f"{cur} {price:,.2f}"


def product_facts(html: str) -> dict:
    """{price, price_words, rating, reviews, image_url} from the page's own
    Product data; missing ones are None or "". Never raises."""
    out = {"price": None, "price_words": "", "rating": None, "reviews": None,
           "image_url": ""}
    for block in _LD.findall(str(html or ""))[:20]:
        try:
            doc = json.loads(block.strip())
        except (ValueError, RecursionError):
            continue
        for node in _walk(doc):
            kind = node.get("@type")
            kinds = kind if isinstance(kind, list) else [kind]
            if not any(k in ("Product", "ProductGroup") for k in kinds):
                continue
            offers = node.get("offers")
            for offer in _walk(offers):
                price = _number(offer.get("price", offer.get("lowPrice")), 0.01, 1e7)
                if price is not None and out["price"] is None:
                    out["price"] = price
                    out["price_words"] = price_words(price, offer.get("priceCurrency"))
            agg = node.get("aggregateRating")
            if isinstance(agg, dict):
                best = _number(agg.get("bestRating"), 1, 100) or 5.0
                stars = _number(agg.get("ratingValue"), 0, best)
                if stars is not None and out["rating"] is None:
                    out["rating"] = round(stars * 5.0 / best, 1)
                    count = _number(agg.get("reviewCount", agg.get("ratingCount")), 0, 1e9)
                    out["reviews"] = None if count is None else int(count)
            image = node.get("image")
            for img in (image if isinstance(image, list) else [image]):
                url = img.get("url") if isinstance(img, dict) else img
                if isinstance(url, str) and safe_url(url) and not out["image_url"]:
                    out["image_url"] = url
    return out


def _fetch():
    import jarvis_readpage as RP
    return RP.DEPS.fetch or RP._default_fetch


def _guarded_get(url: str, fetch) -> Optional[tuple]:
    """(body, content type) of one public https address, or None."""
    try:
        import jarvis_local_http as LH
        if not safe_url(url) or LH.private_fetch_problem(url):
            return None
        return fetch(url)
    except Exception:                                       # noqa: BLE001
        return None


def picture(url: str, fetch) -> str:
    """The picture as a data: address the apps can draw, or "". The apps
    never fetch a picture themselves: only this PC does."""
    got = _guarded_get(url, fetch)
    if not got:
        return ""
    body, kind = got
    kind = str(kind or "").split(";")[0].strip().lower()
    if kind not in _IMAGE_KINDS or not body or len(body) > MAX_IMAGE:
        return ""
    return f"data:{kind};base64,{base64.b64encode(body).decode('ascii')}"


def read_pages(items: list, *, seconds: float = PAGE_SECONDS) -> None:
    """Fill each item from its own page. A page that is refused, slow or
    silent leaves that item as it was. Never raises."""
    try:
        import jarvis_search
        fetch = _fetch()
    except Exception:                                       # noqa: BLE001
        return
    until = time.monotonic() + seconds

    def one(it: dict) -> None:
        try:
            if not jarvis_search._robots_allows(it["url"], fetch) or time.monotonic() > until:
                return
            got = _guarded_get(it["url"], fetch)
            if not got or time.monotonic() > until:
                return
            facts = product_facts(got[0][:2_000_000].decode("utf-8", "replace"))
            image = picture(facts.pop("image_url"), fetch) if facts["image_url"] else ""
            facts.pop("image_url", None)
            if time.monotonic() <= until:
                it.update(facts, image=image)
        except Exception:                                   # noqa: BLE001
            return

    threads = [threading.Thread(target=one, args=(it,), daemon=True) for it in items]
    for t in threads:
        t.start()
    for t in threads:
        t.join(max(0.0, until - time.monotonic()))


# --------------------------------------------------------------------------
#   SerpApi (Google Shopping), with the owner's own key
# --------------------------------------------------------------------------

def key() -> str:
    """The saved SerpApi key, or "". Hidden from the logs by value."""
    value = str(os.environ.get(KEY_ENV) or "").strip()
    if not value:
        try:
            import jarvis_token_store
            value = str(jarvis_token_store.default_store(KEY_TARGET).read() or "").strip()
        except Exception:                                   # noqa: BLE001
            return ""
    if value:
        try:
            import jarvis_scrub
            jarvis_scrub.register_secret(value)
        except Exception:                                   # noqa: BLE001
            pass
    return value


def _egress_refusal(url: str) -> str:
    """"" when the request may leave this PC. Asked with the address WITHOUT
    the key, so the key is never in the gate's record. The free plan stops at
    its limit, so there is no money cap to read (jarvis_egress_gate
    FREE_TIER_HOSTS); Lockdown and the cloud switch still decide."""
    try:
        import jarvis_egress_gate as gate
        d = gate.check_egress("jarvis_products", url, b"", "web_search",
                              no_money_cap="jarvis_products")
    except Exception:                                       # noqa: BLE001
        return "Atlas could not check whether this may leave the PC."
    return "" if d.allowed else d.words


def _http(req) -> tuple:
    import jarvis_search
    return jarvis_search._http(req, local=False)


#: Set by tests: (request) -> (status, body).
HTTP = None


def shopping(query: str) -> tuple:
    """(items, "") from SerpApi, or ([], why in plain words)."""
    secret = key()
    if not secret:
        return [], "No SerpApi key is saved (say \"connect SerpApi\")."
    plain = SEARCH_URL + "?" + urllib.parse.urlencode(
        {"engine": "google_shopping", "q": str(query or "")[:200], "gl": "us", "hl": "en"})
    why = _egress_refusal(plain)
    if why:
        return [], why
    req = urllib.request.Request(
        plain + "&" + urllib.parse.urlencode({"api_key": secret}),
        headers={"Accept": "application/json", "User-Agent": "Atlas"})
    try:
        status, body = (HTTP or _http)(req)
        doc = json.loads(body.decode("utf-8", "replace"))
    except Exception as exc:                                # noqa: BLE001 - the NAME only
        return [], f"SerpApi did not answer ({type(exc).__name__})."
    if status != 200 or not isinstance(doc, dict):
        return [], f"SerpApi answered HTTP {status}."
    items, seen = [], set()
    for row in doc.get("shopping_results") or []:
        if not isinstance(row, dict):
            continue
        url = safe_url(row.get("product_link") or row.get("link"))
        name = clean(row.get("title"), MAX_NAME)
        if not url or not name or url in seen or is_ad_link(url):
            continue
        seen.add(url)
        price = _number(row.get("extracted_price"), 0.01, 1e7)
        rating = _number(row.get("rating"), 0, 5)
        reviews = _number(row.get("reviews"), 0, 1e9)
        items.append({"name": name, "url": untracked(url), "site": site_of(url),
                      "ad": False, "why": clean(row.get("source"), MAX_WHY),
                      "price": price,
                      "price_words": clean(row.get("price"), 20) or price_words(price),
                      "rating": rating, "reviews": None if reviews is None else int(reviews),
                      "image": "", "_thumb": str(row.get("thumbnail") or "")})
        if len(items) == 20:
            break
    items = own_order(items)[:MAX_ITEMS]
    fetch = _fetch()
    for it in items:
        thumb = it.pop("_thumb", "")
        if thumb:
            it["image"] = picture(thumb, fetch)
    for it in items:
        it.pop("_thumb", None)
    return items, ""


def own_order(items: list) -> list:
    """Atlas's own order: stars, weighted by how many people rated (ten
    imagined average votes), so two five-star votes do not beat a thousand
    4.6-star ones. Nobody pays to move up. Unrated items keep their order."""
    rated = [i for i in items if i.get("rating") is not None]
    if not rated:
        return list(items)
    mean = sum(i["rating"] for i in rated) / len(rated)

    def score(i):
        if i.get("rating") is None:
            return -1.0
        n = i.get("reviews") or 0
        return (i["rating"] * n + mean * 10) / (n + 10)

    return sorted(items, key=score, reverse=True)


def card(query, results, *, cloud: bool = False, prices: str = "none") -> Optional[dict]:
    """The card for one shopping search, or None when there is nothing to list."""
    if not is_shopping(query):
        return None
    why = ""
    if prices == "serpapi":
        items, why = shopping(query)
        if len(items) >= 2:
            return _finish(query, items, cloud,
                           "Prices and stars from SerpApi (Google Shopping), which paying "
                           "advertisers can influence. Order: stars, weighted by how many "
                           "rated. Atlas takes no money.")
    items, seen = [], set()
    for row in results if isinstance(results, list) else []:
        it = _item(row)
        if it is None or it["url"] in seen:
            continue
        seen.add(it["url"])
        items.append(it)
        if len(items) == MAX_ITEMS:
            break
    if len(items) < 2:
        return None
    if prices == "pages":
        read_pages(items)
        items = own_order(items)
        note = ("Prices, stars and pictures are what each shop says about itself; some do "
                "not say. Atlas takes no money and removes affiliate codes from links.")
    else:
        note = ("Pages from your web search; prices and stars not read. Atlas takes no "
                "money and removes affiliate codes from links.")
        if prices == "serpapi" and why:
            note = f"SerpApi was not used: {why} " + note
    return _finish(query, items, cloud, note)


def _finish(query, items: list, cloud: bool, note: str) -> dict:
    out = {"type": TYPE, "title": clean(query, MAX_TITLE) or "What I found", "items": items,
           "note": note, "next": list(NEXT_STEPS), "cloud": ""}
    if cloud:
        names = "; ".join(f'"{it["name"][:60]}"' for it in items[:4])
        out["cloud"] = f"Rank these for reliability and durability, and say why: {names}"
    return out


def cloud_ready() -> bool:
    """The cloud switch is on, so "Ask a cloud model" can be offered."""
    try:
        import jarvis_presets
        return bool(jarvis_presets.escalate_on())
    except Exception:                                       # noqa: BLE001
        return False


def describe(card_: dict) -> str:
    return f"a list of {len(card_.get('items') or [])} results to tap"


def show(query, results) -> str:
    """Keep the card and return its id, or "". Never raises: a card that cannot
    be made costs the card, never the answer."""
    try:
        import jarvis_visuals
        if not jarvis_visuals.enabled(_framework()):
            return ""
        made = card(query, results, cloud=cloud_ready(), prices=source())
        return jarvis_visuals.keep(made) if made else ""
    except Exception:                                       # noqa: BLE001
        return ""


def _framework() -> dict:
    try:
        import jarvis_framework as fw
        return fw.load_framework() or {}
    except Exception:                                       # noqa: BLE001
        return {}
