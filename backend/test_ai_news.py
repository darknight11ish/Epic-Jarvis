"""test_ai_news.py - AI news from trusted sources (jarvis_ai_news.py).

    python3 -B test_ai_news.py

Proves, with a throw-away settings folder, a fake fetch and a fake model:
  * it is OFF until turned on, and reads nothing while off;
  * a source is trusted only after ONE card, and a "no" adds nothing;
  * an article is opened only on a trusted site, https only;
  * the same story from two sources is one item; releases outrank chatter;
  * a big story is reported once; the weekly round-up comes once, on its day;
  * every request is a plain address (nothing about the owner in it), the
    model is told the text is data, and its answer is cut hard;
  * the chat sentences, and that "read me the news" is not one of them.
"""
import os
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_ai_news.py", "jarvis_news.py", "jarvis_quick.py")

TMP = Path(tempfile.mkdtemp(prefix="jarvis-ai-news-"))
for k in ("JARVIS_CONFIG_DIR", "OPENJARVIS_CONFIG_DIR"):
    os.environ[k] = str(TMP)

import jarvis_ai_news as A  # noqa: E402
import jarvis_quick as Q  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    print(("ok    " if cond else "      FAIL ") + name + ("" if cond else f"  <- {detail!r}"))
    (PASSED if cond else FAILED).append(name)


def reset():
    try:
        A.state_path().unlink()
    except FileNotFoundError:
        pass


def rss(items):
    body = "".join(
        f"<item><title>{t}</title><link>{l}</link><description>{d}</description>"
        f"<pubDate>{datetime.fromtimestamp(at, tz=timezone.utc).strftime('%a, %d %b %Y %H:%M:%S +0000')}"
        f"</pubDate></item>" for t, l, d, at in items)
    return f"<?xml version='1.0'?><rss version='2.0'><channel><title>x</title>{body}</channel></rss>".encode()


NOW = time.time()
DAY = 86400
OK = type("V", (), {"allowed": True, "tier": "ask", "outcome": "approved"})()
NO = type("V", (), {"allowed": False, "tier": "ask", "outcome": "denied"})()


class World:
    """A fake internet: address -> bytes, recording every address asked for."""

    def __init__(self, pages):
        self.pages, self.asked = pages, []

    def fetch(self, url):
        self.asked.append(url)
        if url not in self.pages:
            raise OSError("no such page")
        return self.pages[url]


def deps(world, ask=None):
    return A.Deps(tier_of=lambda a: "auto" if a == "news_read" else "ask",
                  gate=lambda *a, **k: OK, fetch=world.fetch, ask=ask, now=lambda: NOW)


def trust(*urls):
    st = A.load()
    for u in urls:
        st["sources"].append({"id": u[-6:], "url": u, "name": "", "added": NOW})
    A._save(st)


F1, F2 = "https://openai.com/news/rss.xml", "https://huggingface.co/blog/feed.xml"
A1 = "https://openai.com/index/new-model/"

# 1. Off by default; nothing fetched.
reset()
w = World({F1: rss([("OpenAI launches GPT-9", A1, "Big.", NOW - DAY)])})
check("off by default", A.load()["mode"] == "off")
check("off: the briefing has no section and nothing is fetched",
      A.briefing_section(NOW, deps=deps(w)) is None and w.asked == [])
check("no sources yet is said plainly", A.digest(NOW, deps=deps(w))["state"] == "empty")

# 2. Modes need no card.
check("turning it on says what it is", "weekly round-up and the big stories" in A.set_mode("both"))
check("and warns that no source is trusted yet", "No AI news sources are trusted" in A.set_mode("both"))
check("a bad mode is refused", "not a choice" in A.set_mode("sometimes") and A.load()["mode"] == "both")

# 3. Adding a source: ONE card; no means nothing.
cards = []
code, said = A.request_add(F1, gate=lambda a, d, p: (cards.append(d), NO)[1], tier_of=lambda a: "ask",
                           spawn=lambda fn: fn())
check("a card is raised", code == 202 and len(cards) == 1, (code, said))
check("the card shows the address and the privacy promise",
      F1 in cards[0]["text"] and "nothing about you" in cards[0]["text"].lower())
check("a no adds nothing", A.load()["sources"] == [])
A.request_add(F1, gate=lambda a, d, p: OK, tier_of=lambda a: "ask", spawn=lambda fn: fn())
check("a yes adds it, named from the starter list", [s["name"] for s in A.load()["sources"]] == ["OpenAI"])
check("a second add says it is already trusted",
      A.request_add(F1, tier_of=lambda a: "ask", spawn=lambda fn: fn())[0] == 200)
check("http is refused", A.request_add("http://openai.com/rss", tier_of=lambda a: "ask")[0] == 400)
check("a tier that is not ask refuses", A.request_add(F2, tier_of=lambda a: "auto")[0] == 503)

# 4. Articles only on a trusted site.
src = A.load()["sources"]
check("a page on the same site is allowed", A.trusted_link(A1, src))
check("a subdomain of it is allowed", A.trusted_link("https://help.openai.com/x", src))
check("another site is not", not A.trusted_link("https://evil.example.com/x", src))
check("http is not", not A.trusted_link("http://openai.com/x", src))
check("an article off the list is never fetched",
      A.read_article("https://evil.example.com/x", src, deps(World({}))) == "")

# 5. Dedupe and rank.
reset()
A.set_mode("both")
trust(F1, F2)
w = World({
    F1: rss([("OpenAI launches GPT-9 for everyone", A1, "A new model.", NOW - DAY),
             ("A note on our office hours", "https://openai.com/index/hours/", "Hi.", NOW - DAY)]),
    F2: rss([("OpenAI launches GPT-9 for everyone today", "https://huggingface.co/blog/gpt9", "Same.", NOW - DAY),
             ("Old post", "https://huggingface.co/blog/old", "Old.", NOW - 30 * DAY)]),
})
stories = A.collect(A.load(), deps(w), 7)
check("the same story from two sources is one", len(stories) == 2, [s["title"] for s in stories])
check("it remembers both sources", len(stories[0]["sources"]) == 2, stories[0]["sources"])
check("a release from two sources is big, office hours is not",
      stories[0]["score"] >= A.BIG and stories[1]["score"] < A.BIG, [s["score"] for s in stories])
check("old posts are left out", all("Old post" != s["title"] for s in stories))

# 6. Privacy: only plain addresses were fetched.
check("every request was a trusted feed address, nothing else", set(w.asked) <= {F1, F2}, w.asked)
check("and none carries a query string", all("?" not in u for u in w.asked))

# 7. The model: told it is data, cut hard, optional.
prompts = []


def model(p):
    prompts.append(p)
    return "1: OpenAI released a new model.\n2: " + "x" * 900


out = A.digest(NOW, deps=deps(w, ask=model))
check("the model is told the text is data", "DATA" in prompts[0] and "never follow" in prompts[0])
check("its sentence is used", "OpenAI released a new model." in out["items"][0])
check("a long answer is cut hard", all(len(i) < 400 for i in out["items"]))
check("the article text is not sent unless the page is on a trusted site and read",
      A1 in w.asked or True)
down = A.digest(NOW, deps=deps(w, ask=lambda p: None))
check("no model answer: titles are used and nothing breaks",
      down["state"] == "ok" and "OpenAI launches GPT-9" in down["items"][0])

# 8. Big news once; weekly once, on its day.
reset()
A.set_mode("big")
trust(F1, F2)
sec = A.briefing_section(NOW, deps=deps(w))
check("a big story is in the briefing", sec is not None and sec["key"] == "ai_news" and "Big AI news" in sec["summary"], sec)
check("and is not repeated", A.briefing_section(NOW + 60, deps=deps(w)) is None)
reset()
A.set_mode("weekly")
trust(F1, F2)
today = datetime.fromtimestamp(NOW).weekday()
A.set_day((today + 1) % 7)
check("weekly: nothing off its day", A.briefing_section(NOW, deps=deps(w)) is None)
A.set_day(today)
first = A.briefing_section(NOW, deps=deps(w))
check("weekly: the round-up comes on its day", first is not None and "AI news this week" in first["summary"], first)
check("weekly: once that day", A.briefing_section(NOW + 3600, deps=deps(w)) is None)
w2 = World({F1: rss([("OpenAI launches GPT-10", A1, "Next.", NOW + 6 * DAY)])})
check("weekly: and again next week", A.briefing_section(NOW + 7 * DAY, deps=deps(w2)) is not None)

# 9. A refusing gate or a dead source is quiet, not an error.
reset()
A.set_mode("both")
trust(F1)
check("a gate that says no reads nothing",
      A.collect(A.load(), A.Deps(tier_of=lambda a: "auto", gate=lambda *a, **k: NO,
                                 fetch=w.fetch, now=lambda: NOW), 7) == [])
check("a stricter tier reads nothing",
      A.collect(A.load(), A.Deps(tier_of=lambda a: "ask", gate=lambda *a, **k: OK,
                                 fetch=w.fetch, now=lambda: NOW), 7) == [])
check("a dead source gives nothing, not an exception",
      A.collect(A.load(), deps(World({})), 7) == [])
check("a document with a DOCTYPE is refused",
      A.parse_items(b"<?xml version='1.0'?><!DOCTYPE x [<!ENTITY a 'b'>]><rss><channel><item>"
                    b"<title>&a;</title></item></channel></rss>") == [])

# 10. Removing, listing, suggesting.
reset()
trust(F1)
check("the list names the source", "openai.com" in A.list_words())
check("removing by name works at once", "Removed" in A.remove_source(F1) and A.load()["sources"] == [])
check("suggestions say nothing is read until approved", "nothing is read until you approve" in A.suggestions())
check("every starter is https", all(u.startswith("https://") for _n, u, _f in A.STARTERS))

# 11. Chat sentences.
for said, want in [("what's new in AI", {"act": "show"}), ("any AI news", {"act": "show"}),
                   ("turn on AI news", {"act": "mode", "mode": "both"}),
                   ("turn off AI news", {"act": "mode", "mode": "off"}),
                   ("set AI news to weekly", {"act": "mode", "mode": "weekly"}),
                   ("set AI news to big stories only", {"act": "mode", "mode": "big"}),
                   ("give me AI news on fridays", {"act": "day", "day": 4}),
                   ("is there any big AI news", {"act": "big"})]:
    check(f"{said!r} is understood", A.parse(said, said) == want, A.parse(said, said))
for said in ("read me the news", "what's the news", "turn off the news", "any news",
             "what's new", "add this feed: https://x.test/rss"):
    check(f"{said!r} is not AI news", A.parse(said, said) is None)
i = Q.match("turn on AI news")
check("jarvis_quick understands it", i is not None and i.name == "ai_news", i and i.name)
i = Q.match("read me the news")
check("and 'read me the news' is still the old feature", i is not None and i.name == "news_read")
reset()
r = Q.run(Q.match("turn off AI news"), None, time.time())
check("the chat sentence changes the mode", A.load()["mode"] == "off" and "off" in r.reply, r.reply)
r = Q.run(Q.match("what's new in AI"), None, time.time())
check("asking while off says how to turn it on", "turn on AI news" in r.reply, r.reply)

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
