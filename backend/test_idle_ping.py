#!/usr/bin/env python3
"""A slower keepalive for an idle phone (jarvis_devices, 2026-12-26)."""
import sys

import _where  # noqa: F401 - puts the shipped modules on the path
import jarvis_devices as D

FAILED = []


def check(name, ok, detail=""):
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok else f"  {detail}"))
    if not ok:
        FAILED.append(name)


check("unsure means the usual 20", D.keepalive_pace(None) == 20 and D.keepalive_pace("x") == 20)
check("held to 20-120", D.keepalive_pace("5") == 20 and D.keepalive_pace("9999") == 120
      and D.keepalive_pace("60") == 60)


class Raw:
    def __init__(self):
        self.got, self.checked, self.dead = [], 0, False

    def write(self, data):
        self.got.append(data)
        return len(data)

    def _check(self):
        self.checked += 1
        if self.dead:
            raise BrokenPipeError("removed")

    def flush(self):
        pass


now = [0.0]
raw = Raw()
out = D._PacedStream(raw, 60, clock=lambda: now[0])
for t in (20, 40, 60, 80):
    now[0] = t
    out.write(b": keepalive\n\n")
check("one line in three at 60 s", raw.got == [b": keepalive\n\n"], raw.got)
check("a held line still asks whether the device is paired", raw.checked == 3, raw.checked)
now[0] = 81
out.write(b"event: x\n\n")
check("an event goes out at once", raw.got[-1] == b"event: x\n\n")
now[0] = 101
out.write(b": keepalive\n\n")
check("... and restarts the wait", raw.got[-1] == b"event: x\n\n", raw.got)
out.flush()
raw.dead = True
now[0] = 121
try:
    out.write(b": keepalive\n\n")
    cut = False
except BrokenPipeError:
    cut = True
check("a removed device is cut off at the usual beat", cut)


class Handler:
    def __init__(self):
        self.wfile, self.sent = Raw(), []

    def send_header(self, name, value):
        self.sent.append((name, value))

    def end_headers(self):
        self.sent.append("end")


h = Handler()
raw, end = h.wfile, h.end_headers


def serve(handler):
    handler.end_headers()
    check("the stream is paced while it is served", isinstance(handler.wfile, D._PacedStream))


D._paced(h, 60, serve)
check("the answer says the pace", h.sent == [("X-Jarvis-Keepalive", "60"), "end"], h.sent)
check("everything is put back", h.wfile is raw and h.end_headers == end)

print(f"\n{len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
