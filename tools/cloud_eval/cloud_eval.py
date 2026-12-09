#!/usr/bin/env python3
"""Cloud model eval and leak check (design: docs in research/cloud-routing-design).

Two jobs, both stdlib only, neither touches the backend:

  1. Score a cloud model on cases.json: pass or fail, seconds, tokens, cost.
     Works with any OpenAI-style chat endpoint, so a direct provider and
     OpenRouter are scored the same way. Add the owner's own reported failures
     to cases.json (question + expect regex); do not put private text there.
  2. --selftest: prove that what leaves is ONLY the question. It plants canary
     strings in fake "local state" (memory, email, file, key), runs the same
     send code against a local capture server, and fails if any canary is in
     any request body, if the key is anywhere but the Authorization header, or
     if the key appears in the results file.

Usage:
  python tools/cloud_eval/cloud_eval.py --base-url https://api.example/v1 \
      --model NAME --key-env MY_KEY_VAR [--price-in 0.0 --price-out 0.0] [--out results.json]
  python tools/cloud_eval/cloud_eval.py --selftest
"""
import argparse, json, os, re, sys, threading, time, urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SYSTEM_LINE = "Answer the question briefly and directly."


def build_payload(model, question):
    """The exact body that leaves. Raw question and one fixed line, nothing else."""
    return {"model": model, "messages": [
        {"role": "system", "content": SYSTEM_LINE},
        {"role": "user", "content": question}]}


def send(base_url, key, payload, timeout=120):
    req = urllib.request.Request(
        base_url.rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body = json.load(r)
    return body, time.time() - t0


def run(base_url, model, key, cases, price_in=0.0, price_out=0.0):
    rows = []
    for c in cases:
        try:
            body, secs = send(base_url, key, build_payload(model, c["question"]))
            text = body["choices"][0]["message"]["content"] or ""
            u = body.get("usage", {})
            tin, tout = u.get("prompt_tokens", 0), u.get("completion_tokens", 0)
            rows.append({"id": c["id"], "class": c["class"],
                         "pass": bool(re.search(c["expect"], text, re.I)),
                         "seconds": round(secs, 3), "tokens_in": tin, "tokens_out": tout,
                         "cost": round((tin * price_in + tout * price_out) / 1e6, 6)})
        except Exception as e:  # a failure is a result, never silently skipped
            rows.append({"id": c["id"], "class": c["class"], "pass": False, "error": type(e).__name__})
    return rows


def summarise(rows):
    n = len(rows) or 1
    ok = [r for r in rows if r["pass"]]
    secs = sorted(r["seconds"] for r in rows if "seconds" in r)
    p95 = secs[min(len(secs) - 1, int(0.95 * len(secs)))] if secs else None
    cost = sum(r.get("cost", 0) for r in rows)
    return {"passed": len(ok), "total": len(rows), "pass_rate": round(len(ok) / n, 3),
            "p50_seconds": secs[len(secs) // 2] if secs else None, "p95_seconds": p95,
            "total_cost": round(cost, 6),
            "cost_per_correct": round(cost / len(ok), 6) if ok else None}


def leaks(captured, canaries, key):
    """Return every way the captured requests broke the privacy rule."""
    bad = []
    for headers, body in captured:
        for name, val in canaries.items():
            if val in body:
                bad.append("canary %s in request body" % name)
        if key in body:
            bad.append("key in request body")
        if headers.get("Authorization") != "Bearer " + key:
            bad.append("key missing from Authorization header")
        extra = [h for h in headers if h.lower() in ("cookie", "x-memory", "x-user-email")]
        if extra:
            bad.append("unexpected headers %s" % extra)
    return bad


def selftest():
    key = "sk-test-CANARYKEY-0000000000000000"
    canaries = {"memory": "my-dog-is-named-Zorblax", "email": "alice.canary@example.test",
                "file": "C:\\Users\\canary\\tax-return-2026.pdf", "key": key}
    local_state = {"memory": [canaries["memory"]], "inbox": [canaries["email"]],
                   "files": [canaries["file"]]}  # exists locally; must never be read by the sender
    captured = []

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0))
            captured.append((dict(self.headers), self.rfile.read(n).decode()))
            out = json.dumps({"choices": [{"message": {"content": "6:15 Na sum(x for x in xs if x % 2 == 0) 3"}}],
                              "usage": {"prompt_tokens": 20, "completion_tokens": 10}}).encode()
            self.send_response(200); self.send_header("Content-Length", str(len(out))); self.end_headers()
            self.wfile.write(out)
        def log_message(self, *a): pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d/v1" % srv.server_port
    cases = json.load(open(os.path.join(HERE, "cases.json")))
    rows = run(base, "fake-model", key, cases)
    out = json.dumps({"rows": rows, "summary": summarise(rows)})
    srv.shutdown()
    problems = leaks(captured, canaries, key)
    if key in out:
        problems.append("key in results file")
    # The checker itself must catch a leak, or it proves nothing.
    planted = [({"Authorization": "Bearer " + key}, "tell me about " + canaries["memory"])]
    caught = leaks(planted, canaries, key)
    if not caught:
        problems.append("checker failed to catch a planted leak")
    ok = len(captured) == len(cases) and not problems and all(r["pass"] for r in rows)
    print("requests captured:", len(captured), "of", len(cases))
    print("leak problems:", problems or "none")
    print("checker catches a planted leak:", bool(caught))
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--selftest", action="store_true")
    a.add_argument("--base-url"); a.add_argument("--model"); a.add_argument("--key-env")
    a.add_argument("--price-in", type=float, default=0.0, help="USD per million input tokens")
    a.add_argument("--price-out", type=float, default=0.0, help="USD per million output tokens")
    a.add_argument("--cases", default=os.path.join(HERE, "cases.json"))
    a.add_argument("--out")
    a = a.parse_args()
    if a.selftest:
        return selftest()
    if not (a.base_url and a.model and a.key_env):
        print("need --base-url, --model, --key-env (the NAME of the variable holding the key)")
        return 2
    key = os.environ.get(a.key_env, "")
    if not key:
        print("environment variable %s is empty" % a.key_env)
        return 2
    rows = run(a.base_url, a.model, key, json.load(open(a.cases)), a.price_in, a.price_out)
    res = {"model": a.model, "base_url": a.base_url, "rows": rows, "summary": summarise(rows)}
    print(json.dumps(res["summary"], indent=1))
    if a.out:
        json.dump(res, open(a.out, "w"), indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
