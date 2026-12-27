#!/usr/bin/env python3
"""Find colours a theme cannot reach.

A literal colour inside a `:root` or `[data-theme]` block is a token being
defined, which is what should happen. A literal anywhere else is a value
welded into a component, and no amount of theme switching will move it.

Run before and after the token refactor; the second number is the deliverable.
"""
import re, sys, pathlib

FILES = ["style.css", "stories.css", "stories-write.css", "widget.css", "settings.css", "brain.css", "theme.css", "projects.css",
         "forget-range.css", "retirement.css",
         # The widget's own blocks (2026-11-14): one sheet for the widget
         # window and the Brain's preview, and it obeys the same rule - its
         # colours are `--board-*` properties, never a literal.
         "board.css",
         # Visual cards (2026-12-12): the hand-drawn charts, flashcards and
         # flowcharts - every fill and stroke is a token.
         "visual-card.css",
         # The glass look (2026-12-19): see-through panels, every colour a
         # token mixed toward transparent.
         "glass.css",
         # Real switches and their movement (2026-12-20).
         "switches.css",
         # The floating needs-you card (2026-12-19).
         "needs-you-card.css",
         # The press-and-hold message menu (2026-12-27).
         "message-menu.css",
         # 2026-09-27 (UI audit item 11, Q6): the one page here that is not a
         # plain stylesheet. `only_style_block` below keeps this check to its
         # `<style>` element and blanks out the rest of the page, so a colour
         # fallback in its own JS (`tk("--edge", "#356f8c")`, for when a
         # custom property somehow fails to resolve) is not mistaken for a
         # literal CSS declaration.
         "jarvis_hud.html"]
# Beside this script (jarvis-desktop/scripts/ -> jarvis-desktop/src), unless a
# folder is given. It used to default to one machine's absolute path, so on CI
# every file printed "(missing)" and the check passed having checked nothing.
SRC = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-")
                   else pathlib.Path(__file__).resolve().parent.parent / "src")
# Where defining a literal is legitimate.
DEFINING = re.compile(r'(?::root\b|\[data-theme[^\]]*\])[^{]*\{')
# `\b` alone treats `-` as a boundary, so an ID selector like `#face-frame`
# reads as the hex colour `#face` followed by `-frame` - a false positive
# this script itself was raising. CSS identifiers (and so ID selectors) can
# continue past a hyphen, so the colour must not.
HEX = re.compile(r'#[0-9a-fA-F]{3,8}\b(?![-\w])')
FUNC = re.compile(r'\b(?:rgba?|hsla?)\(')


def colours(src):
    """Every literal colour, as (offset, text).

    `rgb(var(--accent-rgb) / 0.07)` is the TOKEN form, not a literal: the hue
    comes from the theme and only the alpha is local. Telling the two apart
    needs the function's balanced body, because a naive `[^)]*` stops at the
    `)` that closes `var(` — and a lookahead over the rest of the declaration
    would wrongly forgive a real literal that merely sits beside a var, as in
    `box-shadow: 0 0 0 1px rgba(0,0,0,.6), 0 0 22px var(--glow)`.
    """
    for m in HEX.finditer(src):
        yield m.start(), m.group(0)
    for m in FUNC.finditer(src):
        depth, j = 0, m.end() - 1
        while j < len(src):
            if src[j] == "(":
                depth += 1
            elif src[j] == ")":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        body = src[m.end():j]
        if "var(" in body:
            continue
        yield m.start(), src[m.start():j + 1]


def strip_comments(src):
    """Blank out /* ... */ but keep the byte offsets, so reported line numbers
    still point at the real line. A hex code quoted in a comment explaining why
    the token contract exists is documentation, not a leak."""
    out = list(src)
    i = 0
    while True:
        a = src.find("/*", i)
        if a < 0:
            break
        b = src.find("*/", a + 2)
        if b < 0:
            b = len(src) - 2
        for j in range(a, b + 2):
            if out[j] != "\n":
                out[j] = " "
        i = b + 2
    return "".join(out)


def only_style_block(src):
    """For a page with its CSS and JS in the same file (`jarvis_hud.html`):
    keep the `<style>...</style>` text and blank out everything before and
    after it, the same way `strip_comments` blanks out comments - so offsets
    and reported line numbers still point at the real line. Without this, a
    colour fallback string in the page's own JS reads as a literal CSS
    declaration the theme cannot reach, when it is neither CSS nor literal."""
    start = src.find("<style>")
    end = src.find("</style>")
    if start < 0 or end < 0:
        return src
    out = list(src)
    for j in range(0, start + len("<style>")):
        if out[j] != "\n":
            out[j] = " "
    for j in range(end, len(src)):
        if out[j] != "\n":
            out[j] = " "
    return "".join(out)


def blocks(src):
    out = []
    for m in DEFINING.finditer(src):
        i = src.index("{", m.start()); depth = 0; j = i
        while j < len(src):
            if src[j] == "{": depth += 1
            elif src[j] == "}":
                depth -= 1
                if depth == 0: break
            j += 1
        out.append((m.start(), j + 1))
    return out

# 2026-12-27, one design style (docs/DESIGN-STYLE.md): a text size or corner
# that has a shared name is written with the name, so a change to it reaches
# every screen. Other sizes are left alone.
NAMED = re.compile(r"\b(?:font-size:\s*(?:10|11|12|14|17)px|border-radius:\s*(?:9|14|18|999)px)\s*[;}]")
total = 0
missing = 0
typed = 0
for name in FILES:
    path = SRC / name
    if not path.exists():
        # A file this check cannot read is a failure, not a pass: silence
        # here is exactly how it once checked nothing at all.
        print(f"{name:<14} MISSING - looked for {path}")
        missing += 1
        continue
    src = path.read_text()
    if name.endswith(".html"):
        src = only_style_block(src)
    src = strip_comments(src)
    spans = blocks(src)
    hits = []
    for at, text in colours(src):
        if any(a <= at < b for a, b in spans): continue
        hits.append((src[:at].count("\n") + 1, text))
    total += len(hits)
    if name.endswith(".css") and name != "theme.css":
        for m in NAMED.finditer(src):
            typed += 1
            print(f"{name}:{src[:m.start()].count(chr(10)) + 1}  {m.group(0).rstrip(';}').strip()}"
                  "  - use the shared name from theme.css")
    print(f"{name:<14} {len(hits):>3} unreachable  ({len(spans)} defining block(s))")
    if "-v" in sys.argv:
        for line, colour in hits: print(f"     {name}:{line}  {colour}")
print(f"{'TOTAL':<14} {total:>3}")
if missing:
    print(f"{missing} file(s) could not be read, so this check did not run on them.")
print(f"{'HAND-TYPED':<14} {typed:>3}")
sys.exit(1 if total or missing or typed else 0)
