"""The send record (jarvis_send_record): what one entry holds, what it never
holds, and that the places that send write one.

    python3 backend/test_send_record.py
"""
import json
import os
import sys
import tempfile
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_send_record.py", "jarvis_chatbot_api.py", "jarvis_egress_gate.py",
                "jarvis_search.py", "jarvis_outside_log.py")
os.environ["JARVIS_CONFIG_DIR"] = tempfile.mkdtemp(prefix="jarvis-sendrec-")
import jarvis_send_record as R  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def rows():
    return [json.loads(x) for x in R.path().read_text().splitlines()] if R.path().exists() else []


def clear():
    R.path().unlink(missing_ok=True)
    R._LAST_STOP.clear()


# -- one entry ----------------------------------------------------------------
R.record("Web search", "https://api.example.com/find?q=my+secret+words", "search", 12,
         "search_rules", R.SENT)
got = rows()
check("an entry holds the host, never the address", got[0]["host"] == "api.example.com"
      and "secret" not in R.path().read_text(), got)
check("an entry holds only these fields",
      set(got[0]) == {"t", "feature", "host", "kind", "bytes", "allowed", "result", "reason"})
clear()
R.record("Chat", "http://127.0.0.1:11434/v1", "question", 5, "", R.SENT)
R.record("Chat", "http://localhost/v1", "question", 5, "", R.SENT)
R.record("Chat", "nonsense", "question", 5, "", R.SENT)
check("a send to this PC, or to no address, is not an entry", not rows())
R.record("Cloud AI chat", "https://api.openai.com/v1", "question", 0, "", R.STOPPED, "lockdown", now=1000)
R.record("Cloud AI chat", "https://api.openai.com/v1", "question", 0, "", R.STOPPED, "lockdown", now=1030)
R.record("Cloud AI chat", "https://api.openai.com/v1", "question", 0, "", R.STOPPED, "lockdown", now=1100)
check("the same refusal is one entry a minute", len(rows()) == 2, rows())
v = R.view(days=30, now=1200)
check("the view says it in words", v["items"][0]["status"] == "Stopped before sending: Lockdown was on"
      and v["items"][0]["kind"] == "your question" and v["items"][0]["allowed"] == "", v["items"][0])
check("old entries age out", R.prune(now=1000 + 40 * 86400) == 0)
clear()
os.environ["JARVIS_CONFIG_DIR"] = os.path.join(os.environ["JARVIS_CONFIG_DIR"], "a-file")
Path(os.environ["JARVIS_CONFIG_DIR"]).write_text("x")
R.record("Chat", "https://api.openai.com/v1", "question", 1, "", R.SENT)
check("a record that cannot be written never raises", True)
os.environ["JARVIS_CONFIG_DIR"] = tempfile.mkdtemp(prefix="jarvis-sendrec-")

# -- the places that send -------------------------------------------------------
import jarvis_egress_gate as G  # noqa: E402
clear()
d = G.check_egress("jarvis_search", "https://api.example.com/x?q=hidden", "hidden words",
                   "web_search", local_only=True)
got = rows()
check("a refusal at the gate is on the record", not d.allowed and len(got) == 1
      and got[0]["result"] == "stopped" and got[0]["reason"] == "local_only"
      and got[0]["feature"] == "Web search" and "hidden" not in R.path().read_text(), got)

import jarvis_chatbot_api as API  # noqa: E402
clear()
real = API._http
bot = API.ApiChatbot.__new__(API.ApiChatbot)
bot.http_timeout = 1
req = urllib.request.Request("https://api.deepseek.com/v1/chat", data=b"{\"q\":1}")
API._http = lambda r, t: (200, {}, b"")
bot._recorded_http(req)
API._http = lambda r, t: (500, {}, b"")
bot._recorded_http(req)


def boom(r, t):
    raise OSError("no")


API._http = boom
try:
    bot._recorded_http(req)
    raised = False
except OSError:
    raised = True
API._http = real
check("each attempt is one entry, sent or failed, and errors still reach the caller",
      [r["result"] for r in rows()] == ["sent", "failed", "failed"] and raised
      and rows()[0]["bytes"] == 7, rows())

clear()
out = API.cloud_request_body({"messages": [{"role": "user", "content": "SECRETWORD"}]},
                             {"url": "https://api.deepseek.com/v1", "key": "k", "pid": "deepseek_api",
                              "model": "m"})
got = rows()
check("the main chat's request is noted as it is composed, without its words",
      len(got) == 1 and got[0]["feature"] == "Chat" and got[0]["bytes"] > 0
      and "SECRETWORD" not in R.path().read_text(), got)

import jarvis_search as S  # noqa: E402
clear()
S._HTTP = lambda r, local: (200, b"{}")
S._record_search("https://api.tavily.com/search?q=HIDDENQ", 5, True)
S._HTTP = None
check("a search entry holds the host only", rows()[0]["host"] == "api.tavily.com"
      and "HIDDENQ" not in R.path().read_text())

import jarvis_outside_log as L  # noqa: E402
check("both apps read it on the same route as What left this PC",
      L.view()["sends"]["title"] == R.TITLE and L.view()["sends"]["items"])

for name in ("jarvis_send_record.py",):
    check("the base copy is the same file",
          (HERE / name).read_bytes() == (HERE.parent / "jarvis-backend" / name).read_bytes())

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
