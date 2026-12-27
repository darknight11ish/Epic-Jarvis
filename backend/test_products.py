"""test_products.py - the list under a shopping answer (jarvis_products.py).

    python3 backend/test_products.py

No network, no model.
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_products.py", "jarvis_visuals.py", "jarvis_search.py")

import jarvis_products as P  # noqa: E402

passed = failed = 0


def check(name, cond, detail=""):
    global passed, failed
    if cond:
        passed += 1
        print(f"ok    {name}")
    else:
        failed += 1
        print(f"FAIL  {name}  {detail}")


ROWS = [
    {"title": "Belkin charger <b>review</b>", "url": "https://www.example.com/a?tag=x-20&id=7",
     "snippet": "Stays cool. See http://evil.test now."},
    {"title": "Ugreen pad", "url": "https://shop.example.org/dp/1/ref=sr_1?utm_source=a",
     "snippet": "Sponsored: braided cable."},
    {"title": "Ad", "url": "https://www.googleadservices.com/pagead/aclk?x=1", "snippet": ""},
    {"title": "Plain http", "url": "http://example.com/b", "snippet": ""},
    {"title": "Twin", "url": "https://www.example.com/a?id=7&gclid=2", "snippet": ""},
]

card = P.card("best wireless charger under $40", ROWS)
check("a shopping search makes a card", card and card["type"] == "products", card)
items = card["items"]
check("ads, http and repeats are left out", [i["site"] for i in items]
      == ["example.com", "shop.example.org"], [i["url"] for i in items])
check("affiliate and tracking codes are cut",
      items[0]["url"] == "https://www.example.com/a?id=7"
      and items[1]["url"] == "https://shop.example.org/dp/1", [i["url"] for i in items])
check("a page marked as an ad is labelled", items[1]["ad"] and not items[0]["ad"])
check("names and lines carry no markup or address",
      "<" not in items[0]["name"] and "evil" not in items[0]["why"], items[0])
check("no price, stars or picture are made up",
      all(i["price"] is None and i["rating"] is None and i["image"] == "" for i in items))
check("next steps are fixed words, never the pages'", card["next"] == list(P.NEXT_STEPS))
check("no cloud step unless the switch is on", card["cloud"] == "")
check("with it, the words name the items",
      P.card("best charger under $40", ROWS, cloud=True)["cloud"].startswith("Rank these"))
check("an ordinary search makes no card", P.card("what time is it in Tokyo", ROWS) is None)
check("one result is not a list", P.card("buy a charger", ROWS[:1]) is None)
check("a link with a password in it is refused",
      P.safe_url("https://a:b@example.com/x") == "")

vid = P.show("best wireless charger under $40", ROWS)
import jarvis_visuals  # noqa: E402
check("the card is kept where the apps fetch it",
      vid and jarvis_visuals.fetch(vid)["type"] == "products", vid)

# Prices from the shops' own pages (schema.org), with a fake fetch.
import json  # noqa: E402

PAGE = ("<html><script type=\"application/ld+json\">" + json.dumps({"@graph": [
    {"@type": "Product", "image": "https://cdn.example.com/p.jpg",
     "offers": {"@type": "Offer", "price": "39.99", "priceCurrency": "USD"},
     "aggregateRating": {"ratingValue": 4.4, "reviewCount": "28"}}]}) +
        "</script></html>").encode()
facts = P.product_facts(PAGE.decode())
check("price, stars, count and picture address are read",
      (facts["price_words"], facts["rating"], facts["reviews"], facts["image_url"])
      == ("$39.99", 4.4, 28, "https://cdn.example.com/p.jpg"), facts)
check("a page with no product data gives nothing", P.product_facts("<p>hi</p>")["price"] is None)


def fake(url):
    if url.endswith("robots.txt"):
        return b"User-agent: *\nDisallow: /dp/", "text/plain"
    if url.endswith(".jpg"):
        return b"JPEG", "image/jpeg"
    return PAGE, "text/html"


import jarvis_local_http  # noqa: E402
import jarvis_readpage  # noqa: E402

jarvis_local_http.private_fetch_problem = lambda url: ""
jarvis_readpage.DEPS.fetch = fake
got = P.card("best charger under $40", ROWS, prices="pages")
prices = {i["url"]: i["price"] for i in got["items"]}
check("each shop's own price is filled in",
      prices["https://www.example.com/a?id=7"] == 39.99, prices)
check("a page robots.txt forbids is left alone",
      prices["https://shop.example.org/dp/1"] is None, prices)
check("the picture travels as data, so the apps fetch nothing",
      any(i["image"] == "data:image/jpeg;base64,SlBFRw==" for i in got["items"]))

# SerpApi, with a fake server and key.
import os  # noqa: E402

os.environ.pop(P.KEY_ENV, None)
none = P.card("best charger under $40", ROWS, prices="serpapi")
check("with no key, the plain list and why",
      "No SerpApi key" in none["note"] and none["items"][0]["price"] is None, none["note"])

os.environ[P.KEY_ENV] = "test-key-123456"
seen = []
P._egress_refusal = lambda url: seen.append(url) or ""
P.HTTP = lambda req: (200, json.dumps({"shopping_results": [
    {"title": "Two votes", "product_link": "https://www.google.com/p/1", "source": "A",
     "extracted_price": 10, "price": "$10", "rating": 5.0, "reviews": 2,
     "thumbnail": "https://serpapi.com/t/1.jpg"},
    {"title": "Thousand votes", "product_link": "https://www.google.com/p/2", "source": "B",
     "extracted_price": 20, "price": "$20", "rating": 4.8, "reviews": 1000},
    {"title": "Poor", "product_link": "https://www.google.com/p/3", "source": "C",
     "extracted_price": 5, "price": "$5", "rating": 3.0, "reviews": 500}]}).encode())
serp = P.card("best charger under $40", ROWS, prices="serpapi")
check("Atlas's own order: many good votes beat two perfect ones",
      [i["name"] for i in serp["items"]] == ["Thousand votes", "Two votes", "Poor"],
      [i["name"] for i in serp["items"]])
check("the card says where they came from", "SerpApi" in serp["note"])
check("the key is never in what the egress gate is asked about",
      seen and "test-key" not in seen[0], seen)

import jarvis_egress_gate as G  # noqa: E402

check("the gate's claim is for serpapi.com only",
      G.FREE_TIER_HOSTS["jarvis_products"] == frozenset({"serpapi.com"}))
check("the search card says what else happens",
      P.CARD_PAGES.startswith("To show prices") and "serpapi.com" in P.CARD_SERPAPI)
os.environ.pop(P.KEY_ENV, None)

# "Want to X or Y?" offers two next steps to tap.
import jarvis_answer_buttons as B  # noqa: E402

got = B.buttons_for("Here are three.\n\nWant to compare the top two or check wall chargers?",
                    prefs=B.DEFAULTS)
check("two next steps become two buttons",
      got and got["options"] == ["Compare the top two", "Check wall chargers"], got)
check("a plain yes-or-no question is still Do it / Not now",
      (B.buttons_for("Should I send it or not?", prefs=B.DEFAULTS) or {}).get("kind") == "confirm")

print(f"\n{passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
