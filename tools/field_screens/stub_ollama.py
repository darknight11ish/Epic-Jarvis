"""A scripted stand-in for Ollama. No model. Logs every request.

If the last user message contains  TOOL:<name> <json>  and no tool result
follows it yet, the reply is that tool call. Otherwise a fixed sentence.
"""
import json
import re
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MODEL = "stand-in:8b"
LOG = open(sys.argv[1], "a", buffering=1)


def decide(body):
    msgs = body.get("messages") or []
    last_user, after = "", []
    for i, m in enumerate(msgs):
        if m.get("role") == "user":
            last_user, after = str(m.get("content") or ""), msgs[i + 1:]
    hit = re.search(r"TOOL:(\w+)\s+(\{.*\})", last_user, re.S)
    if hit and not any(m.get("role") == "tool" for m in after):
        return "", [(hit.group(1), json.loads(hit.group(2)))]
    delay = re.search(r"SLOW:(\d+)", last_user)
    if delay:
        time.sleep(int(delay.group(1)))
    results = [str(m.get("content"))[:300] for m in after if m.get("role") == "tool"]
    return ("Stand-in answer. Tool said: " + " | ".join(results)) if results else "Stand-in answer.", []


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, obj, code=200):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        info = {"name": MODEL, "model": MODEL, "size": 1, "digest": "0" * 12,
                "details": {"parameter_size": "8B", "family": "llama"}}
        if self.path.startswith("/api/tags"):
            return self._json({"models": [info]})
        if self.path.startswith("/api/ps"):
            return self._json({"models": [dict(info, context_length=8192, size_vram=1)]})
        if self.path.startswith("/api/version"):
            return self._json({"version": "0.12.0"})
        if self.path.startswith("/v1/models"):
            return self._json({"data": [{"id": MODEL}]})
        return self._json({"status": "ok"})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        LOG.write(json.dumps({"path": self.path, "body": body}) + "\n")
        if self.path.startswith("/api/show"):
            return self._json({"details": {"parameter_size": "8B"}, "capabilities": ["completion", "tools"],
                               "model_info": {"llama.context_length": 8192}, "parameters": "num_ctx 8192"})
        if self.path.startswith("/api/generate"):
            return self._json({"model": MODEL, "response": "Stand-in.", "done": True})
        text, calls = decide(body)
        stream = body.get("stream", self.path.startswith("/api/chat"))
        if self.path.startswith("/api/chat"):
            msg = {"role": "assistant", "content": text}
            if calls:
                msg["tool_calls"] = [{"function": {"name": n, "arguments": a}} for n, a in calls]
            done = {"model": MODEL, "done": True, "done_reason": "stop", "prompt_eval_count": 10, "eval_count": 5}
            if not stream:
                return self._json(dict(done, message=msg))
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson")
            self.end_headers()
            self.wfile.write((json.dumps({"model": MODEL, "message": msg, "done": False}) + "\n").encode())
            self.wfile.write((json.dumps(dict(done, message={"role": "assistant", "content": ""})) + "\n").encode())
            return
        msg = {"role": "assistant", "content": text}
        if calls:
            msg["tool_calls"] = [{"index": i, "id": f"call_{i}", "type": "function",
                                  "function": {"name": n, "arguments": json.dumps(a)}}
                                 for i, (n, a) in enumerate(calls)]
        fin = "tool_calls" if calls else "stop"
        if not stream:
            return self._json({"model": MODEL, "choices": [{"index": 0, "message": msg, "finish_reason": fin}]})
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for chunk in ({"choices": [{"index": 0, "delta": msg}]},
                      {"choices": [{"index": 0, "delta": {}, "finish_reason": fin}]}):
            self.wfile.write(f"data: {json.dumps(dict(chunk, model=MODEL))}\n\n".encode())
        self.wfile.write(b"data: [DONE]\n\n")


ThreadingHTTPServer(("127.0.0.1", 11434), H).serve_forever()
