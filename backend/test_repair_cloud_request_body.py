"""test_repair_cloud_request_body.py - an older PC's cloud question keeps nothing.

The owner's jarvis_hud.py has the older `_completions_url`, which never called
`jarvis_chatbot_api.cloud_request_body()`: an OpenRouter question left without
`provider.zdr`, and a lane with no key was still sent (with the pairing token).
The repair tool puts both right. No socket: the function only returns an
address and fills in the body it is given.

Run: python -B backend/test_repair_cloud_request_body.py
"""
import ast
import sys
import tempfile
import textwrap
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "backend"))
import _where  # noqa: E402,F401
import jarvis_chatbot_api as API  # noqa: E402
import repair_live_backend_gaps as GAPS  # noqa: E402

FAILED = []

#: The function as the owner's PC has it (measured 2026-12-30), comments cut.
OLDER = '''def _relay(local_model, decision, _api_unused=None):
        def _completions_url(lane: str, body: dict) -> str:
            try:
                import jarvis_chatbot_api as _api
                _state = _api.lane_state(lane if lane != local_model else "")
            except Exception:
                _state = {}
            if _state.get("url"):
                body["model"] = _state["model"]
                try:
                    body["max_tokens"] = _api.cloud_request_cap(
                        _state, int(body.get("max_tokens") or 0))
                except Exception:
                    pass
                return _state["url"]
            return "http://127.0.0.1:11434/v1/chat/completions"
        return _completions_url
'''


def check(name, ok, detail=""):
    if not ok:
        FAILED.append(name)
    print(("ok    " if ok else "FAIL  ") + name + (f"\n        {detail}" if detail and not ok else ""))


def relay(text, lane_state):
    fake = types.SimpleNamespace(lane_state=lambda lane: dict(lane_state),
                                 cloud_request_body=API.cloud_request_body,
                                 cloud_request_cap=API.cloud_request_cap)
    saved = sys.modules.get("jarvis_chatbot_api")
    sys.modules["jarvis_chatbot_api"] = fake
    try:
        ns = {}
        exec(textwrap.dedent(text), ns)
        url_of = ns["_relay"]("local", types.SimpleNamespace(complexity=0.45))
        body = {"model": "lane", "max_tokens": 2048, "messages": [
            {"role": "system", "content": API.CLOUD_IDENTITY},
            {"role": "user", "content": "why is the sky blue"}]}
        return url_of("lane", body), body
    finally:
        sys.modules["jarvis_chatbot_api"] = saved


def main():
    lane = {"pid": "openrouter_api", "model": "openai/gpt-5-mini", "host": "example.invalid",
            "url": "https://example.invalid/v1/chat/completions", "key": "k", "cap": 0}
    with tempfile.TemporaryDirectory() as tmp:
        hud = Path(tmp) / "jarvis_hud.py"
        hud.write_text(OLDER, encoding="utf-8", newline="\n")
        repair = GAPS.REPAIRS.get("cloud-request-body")
        check("there is a repair for it", repair is not None)
        if repair is not None:
            check("the older relay is reported missing it",
                  GAPS.check_one(Path(tmp), repair) == "missing")
            GAPS.apply_one(Path(tmp), repair, stamp="t")
            check("a second run changes nothing",
                  GAPS.apply_one(Path(tmp), repair, stamp="t") == "already")
        text = hud.read_text(encoding="utf-8")
    url, body = relay(text, lane)
    check("an OpenRouter question asks to keep nothing",
          body.get("provider") == {"zdr": True}, body)
    said = body["messages"]
    check("Atlas's identity and short-answer sentences are one system message",
          [m["role"] for m in said] == ["system", "user"]
          and said[0]["content"] == API.CLOUD_IDENTITY + " " + API.CLOUD_CONCISE_INSTRUCTION, said)
    url, body = relay(text, dict(lane, key=""))
    check("a lane with no key is answered on this PC", url.startswith("http://127.0.0.1"), url)
    base = (ROOT / "jarvis-backend" / "jarvis_hud.py").read_text(encoding="utf-8")
    check("the identity sentence is the relay's own, word for word",
          any(isinstance(n, ast.Constant) and n.value == API.CLOUD_IDENTITY
              for n in ast.walk(ast.parse(base))))
    print(f"\n{len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
