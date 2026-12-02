"""The context-size measuring tool's own tests - hermetic, against a pretend Ollama.

    python3 backend/test_measure_model_ctx.py

`tools/measure_model_ctx.py` loads one model at several window sizes and reports
spill, speed and whether the model can find a fact hidden in a long text. These
tests run it against a small fake server on this machine (never a real model)
and prove:

  * each size is reported with the numbers the server gave, not typed-in ones;
  * the recall check is real: a fake model that cannot see the whole text is
    reported MISSED, and one that can is PASS - the tool does not print PASS
    by default;
  * a size that fails stops the run, is reported FAILED with a reason and no
    invented numbers, and larger sizes are skipped;
  * the model is put back at the size it was found at, last, and also after a
    failure;
  * a host that is not this PC is refused.

No network beyond 127.0.0.1, no Ollama, no owner files.
"""
from __future__ import annotations

import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
import measure_model_ctx as M  # noqa: E402

FAILS = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("ok    " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


class Fake(BaseHTTPRequestHandler):
    state = {"ctx": 32768, "calls": [], "max_seen": 65536, "fail_at": None}

    def log_message(self, *a):  # quiet
        pass

    def _send(self, obj):
        data = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        s = Fake.state
        self._send({"models": [{"name": "m:1", "size": 20 * M.GIB if s["ctx"] > 40000 else 15 * M.GIB,
                                "size_vram": 15 * M.GIB, "context_length": s["ctx"]}]})

    def do_POST(self):
        s = Fake.state
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        ctx = body["options"]["num_ctx"]
        s["calls"].append(ctx)
        if s["fail_at"] and ctx >= s["fail_at"]:
            self.send_response(500)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        s["ctx"] = ctx
        prompt = body["prompt"]
        # a fake model that only "sees" the first max_seen tokens (3 chars each)
        visible = prompt[: s["max_seen"] * 3]
        answer = M.SECRET if M.SECRET in visible and "vault door" in prompt else "OK"
        self._send({"response": answer, "load_duration": int(2e9), "eval_count": 200,
                    "eval_duration": int(4e9), "prompt_eval_count": len(prompt) // 3,
                    "prompt_eval_duration": int(3e9)})


class Multi(BaseHTTPRequestHandler):
    """A pretend server holding several models; records loads and unloads in order."""
    state = {"resident": {}, "events": [], "bad": set()}

    def log_message(self, *a):
        pass

    def _send(self, obj, code=200):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        r = Multi.state["resident"]
        self._send({"models": [{"name": n, "size": 10 * M.GIB, "size_vram": 10 * M.GIB,
                                "context_length": c} for n, c in r.items()]})

    def do_POST(self):
        s = Multi.state
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        name = body["model"]
        if body.get("keep_alive") == 0:
            s["resident"].pop(name, None)
            s["events"].append(("unload", name))
            return self._send({})
        ctx = body["options"]["num_ctx"]
        if name in s["bad"]:
            return self._send({"error": "model not found"}, 404)
        s["resident"][name] = ctx
        s["events"].append(("load", name, ctx))
        prompt = body["prompt"]
        answer = M.SECRET if "vault door" in prompt else "OK"
        self._send({"response": answer, "load_duration": int(1e9), "eval_count": 100,
                    "eval_duration": int(2e9), "prompt_eval_count": len(prompt) // 3,
                    "prompt_eval_duration": int(1e9)})


def serve():
    srv = HTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


def main() -> int:
    srv, port = serve()
    lines = []
    Fake.state.update(ctx=32768, calls=[], max_seen=10 ** 9, fail_at=None)
    res = M.run("127.0.0.1", port, "m:1", (16384, 65536), out=lines.append)
    rows = res["rows"]
    check("one row per size, in order", [r["num_ctx"] for r in rows] == [16384, 65536])
    check("speed comes from the server's own counters (200 tokens in 4 s = 50)",
          rows[0]["tokens_per_second"] == 50.0, repr(rows[0]))
    check("spill is size minus size_vram from /api/ps (5 GiB at the big size)",
          rows[1]["spill_gib"] == 5.0 and rows[0]["spill_gib"] == 0.0, repr([r["spill_gib"] for r in rows]))
    check("a model that sees the whole text passes recall", all(r["recall_ok"] for r in rows))
    check("the model is put back last, at the size it was found at (32,768)",
          Fake.state["calls"][-1] == 32768, repr(Fake.state["calls"]))

    Fake.state.update(ctx=32768, calls=[], max_seen=4000, fail_at=None)
    res = M.run("127.0.0.1", port, "m:1", (65536,), out=lines.append)
    r = res["rows"][0]
    check("a model that cannot see the whole text is reported MISSED, not PASS",
          r["recall_ok"] is False and "MISSED" in M.table(res), M.table(res))

    Fake.state.update(ctx=32768, calls=[], max_seen=10 ** 9, fail_at=60000)
    res = M.run("127.0.0.1", port, "m:1", (16384, 65536, 131072), out=lines.append)
    st = [r["status"] for r in res["rows"]]
    check("a failing size is FAILED and larger sizes are skipped", st == ["ok", "FAILED"], repr(st))
    check("a FAILED row carries a reason and no invented speed",
          "reason" in res["rows"][1] and "tokens_per_second" not in res["rows"][1])
    check("the model is still put back after a failure", Fake.state["calls"][-1] == 32768,
          repr(Fake.state["calls"]))
    check("FAILED shows in the printed table", "FAILED" in M.table(res))

    try:
        M._call("example.com", 80, "/api/ps")
        refused = False
    except ValueError:
        refused = True
    check("a host that is not this PC is refused", refused)
    check("main() refuses a remote host too", _refuses_remote())

    text = M.filler_with_needle(1000, 0.5)
    check("the hidden fact is inside the filler, not at the very end",
          M.SECRET in text and text.index(M.SECRET) < len(text) - 200)
    srv.shutdown()
    sweep_tests()
    bigger_tests()
    print("\n%d failure(s)" % len(FAILS))
    return 1 if FAILS else 0


def sweep_tests() -> None:
    srv = HTTPServer(("127.0.0.1", 0), Multi)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    real = dict(M.TARGETS)
    M.TARGETS.clear()
    M.TARGETS.update({"a": (port, "a:1", (1000, 2000)), "b": (port, "b:1", (1000, 2000)),
                      "c": (port, "c:1", (1000,)), "dead": (port + 1, "d:1", (1000,))})
    try:
        Multi.state.update(resident={"orig:1": 4096}, events=[], bad={"b:1"})
        lines = []
        res = M.run_sweep("127.0.0.1", M.select_targets(None), out=lines.append)
        by = {r["name"]: r for r in res}
        check("every target is measured in turn", [r["name"] for r in res] == ["a", "b", "c", "dead"])
        check("a good model gets a row per size", [x["num_ctx"] for x in by["a"]["rows"]] == [1000, 2000])
        check("a missing model is FAILED and the next model still runs",
              by["b"]["rows"][0]["status"] == "FAILED" and by["c"]["rows"][0]["status"] == "ok",
              repr(by["b"]["rows"]))
        check("a port nothing answers on is skipped with a reason, not a number",
              "error" in by["dead"] and "SKIPPED" in M.sweep_table(res), repr(by["dead"]))
        ev = Multi.state["events"]
        check("what was loaded before is unloaded before the first measurement",
              ev[0] == ("unload", "orig:1"), repr(ev[:2]))
        check("a model is unloaded after it is measured, before the next loads",
              ("unload", "a:1") in ev and ev.index(("unload", "a:1")) < ev.index(("load", "c:1", 1000)))
        check("the original model is put back last at its original size",
              ev[-1] == ("load", "orig:1", 4096), repr(ev[-3:]))
        check("only the original is left resident at the end",
              Multi.state["resident"] == {"orig:1": 4096}, repr(Multi.state["resident"]))
        Multi.state.update(resident={"orig:1": 4096}, events=[], bad=set())
        res = M.run_sweep("127.0.0.1", M.select_targets("c"), out=lines.append)
        check("--only runs just the named model", [r["name"] for r in res] == ["c"])
        try:
            M.select_targets("nope")
            bad = False
        except ValueError:
            bad = True
        check("an unknown --only name is refused", bad)
        check("main(--all-remaining) refuses a remote host", _refuses_remote(["--all-remaining", "--host", "example.com"]))
    finally:
        M.TARGETS.clear()
        M.TARGETS.update(real)
        srv.shutdown()
    check("the real list covers the five unmeasured presets",
          sorted(real) == ["coding", "fast", "medical", "pictures", "uncensored"])


def bigger_tests() -> None:
    real_call = M._call
    M._call = lambda host, port, path, payload=None, timeout=120.0: {
        "models": [{"name": "x:latest", "size": 1, "size_vram": 1, "context_length": 5}]}
    try:
        check("a model Ollama lists as 'x:latest' is found by the name 'x'",
              M._resident("127.0.0.1", 1, "x") is not None)
        check("... and 'x:latest' finds a model listed as 'x'",
              M._resident("127.0.0.1", 1, "x:latest") is not None)
    finally:
        M._call = real_call
    prev = {"pictures": 131072, "coding": 98304, "uncensored": 65536, "fast": 65536}
    check("every --push-bigger size is above what was already measured",
          all(min(M.BIGGER[k][2]) > v for k, v in prev.items()))
    check("--push-bigger leaves MedGemma out and adds the 9B at 262,144",
          "medical" not in M.BIGGER and M.BIGGER["everyday9b"][2] == (262144,))
    check("--only works on the bigger table too",
          list(M.select_targets("fast", M.BIGGER)) == ["fast"])
    check("main(--push-bigger) refuses a remote host",
          _refuses_remote(["--push-bigger", "--host", "example.com"]))


def _refuses_remote(argv=None) -> bool:
    try:
        M.main(argv or ["--preset", "general", "--host", "example.com"])
    except SystemExit as e:
        return e.code == 2
    return False


if __name__ == "__main__":
    sys.exit(main())
