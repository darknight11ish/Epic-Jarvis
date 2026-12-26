"""Drive the PC main screen (served by the real server) with a stand-in model.

Scratch harness for a field test; this branch is not meant to be merged.
"""
import re
import sys
from playwright.sync_api import sync_playwright

URL = "http://127.0.0.1:4719/?token=test-token"
OUT = sys.argv[1]
errors, bad = [], []


def note(k, v):
    v = re.sub(r"\s+", " ", str(v))[:900]
    print(f"::notice title={k}::{v}")


def send(page, text, wait=2500):
    page.fill("#input", text)
    page.click("#send")
    page.wait_for_timeout(wait)


def talk(page):
    return page.inner_text("#talk")


with sync_playwright() as p:
    b = p.chromium.launch()
    page = b.new_page(viewport={"width": 1280, "height": 800})
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("response", lambda r: bad.append(f"{r.status} {r.url.split('4719')[-1]}") if r.status >= 400 else None)
    step = "open"
    try:
        page.goto(URL)
        page.wait_for_selector("#input", timeout=20000)
        page.wait_for_timeout(4000)
        page.screenshot(path=f"{OUT}/1-open.png")
        note("1 opened", talk(page))
        step = "quick command"
        send(page, "set a timer for 5 minutes")
        send(page, "bring back the christmas tree")
        page.screenshot(path=f"{OUT}/2-commands.png")
        note("2 commands", talk(page)[-700:])
        step = "model answer with a wait"
        send(page, "SLOW:4 tell me about soup", wait=1500)
        page.screenshot(path=f"{OUT}/3-waiting.png")
        note("3 while answering", talk(page)[-400:])
        send(page, "and a second one while you answer", wait=8000)
        page.screenshot(path=f"{OUT}/4-after.png")
        note("4 after the queue", talk(page)[-700:])
        step = "new chat"
        page.click("#new-chat", timeout=5000)
        page.wait_for_timeout(1500)
        page.screenshot(path=f"{OUT}/5-new-chat.png")
        note("5 after new chat", talk(page)[-500:])
        send(page, "first message of the second chat", wait=3000)
        step = "reload"
        page.reload()
        page.wait_for_selector("#input")
        page.wait_for_timeout(4000)
        page.screenshot(path=f"{OUT}/6-reload.png")
        note("6 after reload", talk(page)[-700:])
        step = "narrow window"
        page.set_viewport_size({"width": 700, "height": 560})
        page.wait_for_timeout(800)
        page.screenshot(path=f"{OUT}/7-narrow.png")
        send_box = page.locator("#send").bounding_box()
        note("7 narrow send button", send_box)
    except Exception as exc:
        note(f"STOPPED at {step}", f"{type(exc).__name__}: {exc}")
        page.screenshot(path=f"{OUT}/stopped.png")
    note("page errors", sorted(set(errors))[:12] or "none")
    note("failed requests", sorted(set(bad))[:20] or "none")
    b.close()
