#!/usr/bin/env python3
"""Hand the desktop's scene drawing to the phone, without a second copy.

jarvis-desktop/src/face-scene.js draws the places, the holidays, the helpers,
the pet round Send and the "Watch with me" lens. The part between `//@scene`
and `//@end` is plain drawing code: numbers, small arrays, a canvas. This
reads that part and writes it as a tree of steps,
jarvis-client/app/src/main/assets/face-scene.json, which the phone's
face/SceneScript.kt walks. So a place is drawn once, and both apps show it.

It is a data file, not downloaded code: it is built here, checked in, read
from the app's own package, and can only call the canvas and the few maths
helpers SceneScript.kt lists. A construct this parser does not know stops it
with the line number.

  python3 tools/gen_face_scene.py           write the file
  python3 tools/gen_face_scene.py --check   fail if it is out of date (CI:
                                            backend/test_face_scene.py)
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "jarvis-desktop" / "src" / "face-scene.js"
OUT = ROOT / "jarvis-client" / "app" / "src" / "main" / "assets" / "face-scene.json"
START, END = "//@scene", "//@end"

TOKEN = re.compile(r"""
    (?P<ws>\s+|//[^\n]*|/\*.*?\*/)
  | (?P<num>0x[0-9a-fA-F]+|(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)
  | (?P<str>"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')
  | (?P<tick>`)
  | (?P<name>[A-Za-z_$][\w$]*)
  | (?P<op>\.\.\.|===|!==|\*\*|=>|==|!=|<=|>=|&&|\|\||\?\?|\+\+|--|[-+*/%]=|[-+*/%<>=!?:;,.(){}\[\]])
""", re.X | re.S)
ESC = {"n": "\n", "t": "\t"}
BINARY = {"??": 1, "||": 2, "&&": 3, "===": 6, "!==": 6, "==": 6, "!=": 6, "<": 7, ">": 7, "<=": 7, ">=": 7,
          "+": 9, "-": 9, "*": 10, "/": 10, "%": 10, "**": 11}
ASSIGN = {"=", "+=", "-=", "*=", "/=", "%="}


class Bad(SystemExit):
    pass


def tokens(src: str, pos: int = 0, until_brace: bool = False) -> tuple:
    """[(kind, value, position)], and where it stopped. A template is one
    token holding its text pieces and the tokens of each ${...}."""
    out, depth = [], 0
    while pos < len(src):
        m = TOKEN.match(src, pos)
        if not m:
            raise Bad(f"face-scene.js: cannot read {src[pos:pos + 40]!r} (line {src.count(chr(10), 0, pos) + 1} of the scene)")
        kind, text = m.lastgroup, m.group()
        at, pos = pos, m.end()
        if kind == "ws":
            continue
        if kind == "tick":
            parts, buf = [], ""
            while src[pos] != "`":
                if src.startswith("${", pos):
                    parts.append(buf)
                    buf = ""
                    inner, pos = tokens(src, pos + 2, True)
                    parts.append(inner)
                elif src[pos] == "\\":
                    buf += ESC.get(src[pos + 1], src[pos + 1])
                    pos += 2
                else:
                    buf += src[pos]
                    pos += 1
            pos += 1
            parts.append(buf)
            out.append(("template", parts, at))
            continue
        if until_brace and text == "{":
            depth += 1
        if until_brace and text == "}":
            if depth == 0:
                out.append(("end", "", at))
                return out, pos
            depth -= 1
        if kind == "num":
            text = float(int(text, 16)) if text.startswith("0x") else float(text)
        elif kind == "str":
            text = re.sub(r"\\(.)", lambda k: ESC.get(k[1], k[1]), text[1:-1])
        out.append((kind, text, at))
    out.append(("end", "", pos))
    return out, pos


class Parser:
    def __init__(self, toks: list, src: str):
        self.t, self.i, self.src = toks, 0, src

    def fail(self, want: str):
        _, v, at = self.t[self.i]
        line = self.src.count("\n", 0, at) + 1
        raise Bad(f"face-scene.js: wanted {want}, found {v!r} (line {line} of the scene: {self.src[at:at + 50]!r})")

    def peek(self, *ops: str) -> bool:
        k, v, _ = self.t[self.i]
        return k in ("op", "name") and v in ops

    def take(self, *ops: str) -> bool:
        if self.peek(*ops):
            self.i += 1
            return True
        return False

    def need(self, op: str) -> None:
        if not self.take(op):
            self.fail(repr(op))

    def name(self) -> str:
        k, v, _ = self.t[self.i]
        if k != "name":
            self.fail("a name")
        self.i += 1
        return v

    # -- statements
    def program(self) -> list:
        out = []
        while self.t[self.i][0] != "end":
            out.append(self.statement())
        return out

    def block(self) -> list:
        if not self.take("{"):
            return [self.statement()]
        out = []
        while not self.take("}"):
            out.append(self.statement())
        return out

    def declare(self) -> list:
        out = []
        while True:
            p = self.pattern()
            out.append([p, self.assign() if self.take("=") else None])
            if not self.take(","):
                return ["let", out]

    def statement(self) -> list:
        if self.take(";"):
            return ["do", []]
        if self.peek("{"):
            return ["do", self.block()]
        if self.take("const", "let"):
            s = self.declare()
            self.take(";")
            return s
        if self.take("return"):
            s = ["return", None if self.peek(";", "}") else self.expression()]
            self.take(";")
            return s
        if self.take("continue"):
            self.take(";")
            return ["continue"]
        if self.take("break"):
            self.take(";")
            return ["break"]
        if self.take("if"):
            self.need("(")
            c = self.expression()
            self.need(")")
            a = self.block()
            return ["if", c, a, self.block() if self.take("else") else []]
        if self.take("while"):
            self.need("(")
            c = self.expression()
            self.need(")")
            return ["for", None, c, None, self.block()]
        if self.take("for"):
            self.need("(")
            first = None
            if self.take("const", "let"):
                back = self.i
                p = self.pattern()
                if self.peek("of", "in"):
                    how = self.name()
                    e = self.expression()
                    self.need(")")
                    return [how, p, e, self.block()]
                self.i = back
                first = self.declare()
            elif not self.peek(";"):
                first = self.expression()
            self.need(";")
            c = None if self.peek(";") else self.expression()
            self.need(";")
            step = None if self.peek(")") else self.expression()
            self.need(")")
            return ["for", first, c, step, self.block()]
        e = self.expression()
        if not self.take(";") and not self.peek("}") and self.t[self.i][0] != "end":
            self.fail("';'")
        return e

    def pattern(self):
        """A name, or ["[]", ...] / ["{}", [key, pattern, default]...],
        or ["rest", name] for the last parameter."""
        if self.take("..."):
            return ["rest", self.name()]
        if self.take("["):
            out = ["[]"]
            while not self.take("]"):
                if self.peek(","):
                    out.append(None)
                else:
                    out.append(self.pattern())
                if not self.peek("]"):
                    self.need(",")
            return out
        if self.take("{"):
            out = ["{}"]
            while not self.take("}"):
                k = self.name()
                p = self.pattern() if self.take(":") else k
                out.append([k, p, self.assign() if self.take("=") else None])
                if not self.peek("}"):
                    self.need(",")
            return out
        return self.name()

    # -- expressions
    def expression(self) -> list:
        e = self.assign()
        if not self.peek(","):
            return e
        out = ["seq", e]
        while self.take(","):
            out.append(self.assign())
        return out

    def arrow(self):
        """The parameters if an arrow function starts here, else None."""
        k, _, _ = self.t[self.i]
        if k == "name" and self.t[self.i + 1][1] == "=>":
            p = [[self.name(), None]]
            self.i += 1
            return p
        if not self.peek("("):
            return None
        d, j = 0, self.i
        while True:
            kk, v, _ = self.t[j]
            if kk == "end":
                return None
            if kk == "op" and v in "([{":
                d += 1
            elif kk == "op" and v in ")]}":
                d -= 1
                if d == 0:
                    break
            j += 1
        if self.t[j + 1][1] != "=>":
            return None
        self.i += 1
        out = []
        while not self.take(")"):
            p = self.pattern()
            out.append([p, self.assign() if self.take("=") else None])
            if not self.peek(")"):
                self.need(",")
        self.need("=>")
        return out

    def assign(self) -> list:
        params = self.arrow()
        if params is not None:
            if self.peek("{"):
                return ["fn", params, self.block()]
            return ["fn", params, [["return", self.assign()]]]
        # A swap or a list assignment: [a, b] = ...
        e = self.ternary()
        if self.t[self.i][0] == "op" and self.t[self.i][1] in ASSIGN:
            op = self.t[self.i][1]
            self.i += 1
            if e[0] not in ("v", ".", "[]"):
                self.fail("something that can be assigned to")
            v = self.assign()
            return ["=", e, v if op == "=" else [op[:-1], e, v]]
        return e

    def ternary(self) -> list:
        c = self.binary(0)
        if self.take("?"):
            a = self.assign()
            self.need(":")
            return ["?", c, a, self.assign()]
        return c

    def binary(self, least: int) -> list:
        e = self.unary()
        while True:
            k, op, _ = self.t[self.i]
            p = BINARY.get(op, 0) if k == "op" else 0
            if not p or p <= least:
                return e
            self.i += 1
            e = [op, e, self.binary(p if op != "**" else p - 1)]

    def unary(self) -> list:
        if self.take("-"):
            e = self.unary()
            return ["n", -e[1]] if e[0] == "n" else ["neg", e]
        if self.take("!"):
            return ["!", self.unary()]
        if self.take("+"):
            return ["num", self.unary()]
        if self.peek("++", "--"):
            op = self.t[self.i][1][0]
            self.i += 1
            e = self.unary()
            return ["=", e, [op, e, ["n", 1.0]]]
        e = self.postfix(self.primary())
        if self.peek("++", "--"):
            op = self.t[self.i][1][0]
            self.i += 1
            return ["post", e, [op, e, ["n", 1.0]]]
        return e

    def args(self, close: str) -> list:
        out = []
        while not self.take(close):
            out.append(["...", self.assign()] if self.take("...") else self.assign())
            if not self.peek(close):
                self.need(",")
        return out

    def postfix(self, e: list) -> list:
        while True:
            if self.take("."):
                e = [".", e, self.name()]
            elif self.take("["):
                e = ["[]", e, self.expression()]
                self.need("]")
            elif self.take("("):
                a = self.args(")")
                e = ["call", e[1], e[2], a] if e[0] == "." else ["()", e, a]
            else:
                return e

    def primary(self) -> list:
        k, v, _ = self.t[self.i]
        if k == "num":
            self.i += 1
            return ["n", v]
        if k == "str":
            self.i += 1
            return ["s", v]
        if k == "template":
            self.i += 1
            out = ["tpl"]
            for part in v:
                if isinstance(part, str):
                    if part:
                        out.append(["s", part])
                else:
                    q = Parser(part, self.src)
                    out.append(q.expression())
                    if q.t[q.i][0] != "end":
                        q.fail("the end of ${...}")
            return out
        if k == "name":
            self.i += 1
            if v in ("true", "false"):
                return ["b", v == "true"]
            if v in ("null", "undefined"):
                return ["null"]
            if v in ("new", "typeof", "function", "class", "this"):
                self.i -= 1
                self.fail("plain drawing code")
            return ["v", v]
        if self.take("("):
            e = self.expression()
            self.need(")")
            return e
        if self.take("["):
            return ["arr", *self.args("]")]
        if self.take("{"):
            out = ["obj"]
            while not self.take("}"):
                if self.take("..."):
                    out.append(["...", self.assign()])
                else:
                    kk, key, _ = self.t[self.i]
                    if kk == "num":
                        key = str(int(key))
                    elif kk not in ("name", "str"):
                        self.fail("a key")
                    self.i += 1
                    if self.take(":"):
                        out.append([key, self.assign()])
                    elif self.peek("("):    # method(a, b) { ... }
                        self.need("(")
                        ps = []
                        while not self.take(")"):
                            p = self.pattern()
                            ps.append([p, self.assign() if self.take("=") else None])
                            if not self.peek(")"):
                                self.need(",")
                        out.append([key, ["fn", ps, self.block()]])
                    else:
                        out.append([key, ["v", key]])
                if not self.peek("}"):
                    self.need(",")
            return out
        self.fail("a value")


def tidy(x):
    """Whole numbers without ".0": a smaller file that reads the same."""
    if isinstance(x, float):
        return int(x) if x == int(x) and abs(x) < 1e15 else x
    return [tidy(i) for i in x] if isinstance(x, list) else x


def built() -> str:
    src = SOURCE.read_text(encoding="utf-8")
    if src.count(START) != 1 or src.count(END) != 1:
        raise Bad(f"face-scene.js must hold one {START} and one {END}")
    scene = src[src.index(START):src.index(END)]
    tree = Parser(tokens(scene)[0], scene).program()
    return json.dumps(tidy(tree), ensure_ascii=False, separators=(",", ":")) + "\n"


def main() -> int:
    want = built()
    if "--check" in sys.argv[1:]:
        have = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
        if have != want:
            print("face-scene.json is out of date: run  python3 tools/gen_face_scene.py")
            return 1
        print("face-scene.json is what face-scene.js says")
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(want, encoding="utf-8", newline="\n")
    print(f"wrote {OUT.relative_to(ROOT)} ({len(want.encode()) // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
