#!/usr/bin/env python3
"""Drive the Story desk with no person: what Atlas answers in chat, then one story
project from an empty folder to a finished family copy.

    python -B tools/story_desk_probe.py

Everything is made up and lives in a temporary folder. The model and the approval
card are stand-ins, so this proves the plumbing, never the quality of an answer.
Used by docs/FIELD-TEST-STORY-DESK-AUTOMATED.md.
"""
import base64
import io
import os
import sys
import tempfile
import wave
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp(prefix="story-probe-"))
os.environ["JARVIS_CONFIG_DIR"] = os.environ["OPENJARVIS_CONFIG_DIR"] = str(TMP / "config")
sys.path.insert(0, str(REPO / "backend"))
from _where import BACKEND  # noqa: E402

sys.path.insert(0, str(BACKEND))
import jarvis_quick as Q  # noqa: E402
import jarvis_story_desk as D  # noqa: E402
import jarvis_transcripts as T  # noqa: E402

BOX = TMP / "Documents"
BOX.mkdir()
FAILS = []


class Yes:
    def __init__(self):
        self.allowed = True


def in_box(path):
    real = os.path.realpath(path)
    return (real, str(BOX)) if real == str(BOX) or real.startswith(str(BOX) + os.sep) else None


D.configure(ask=lambda *a: {}, allowed=in_box, folders=lambda: [str(BOX)],
            snapshot=lambda p, why: {"ok": True}, tier=lambda a: "ask", spawn=lambda fn: fn(),
            gate=lambda a, d, p: Yes())
T._ensure_worker = lambda *a, **k: None


def step(label, verb, **body):
    code, out = D.handle_post({"do": verb, **body})
    print(f"  {'ok  ' if code == 200 else 'FAIL'} {label}: {code} {str(out.get('said', ''))[:90]}")
    if code != 200:
        FAILS.append(label)
    return out


def ask(text):
    try:
        res = Q.answer(text)
    except Exception as exc:  # noqa: BLE001 - a crash is exactly what we are looking for
        print(f"  FAIL {text!r} crashed: {type(exc).__name__}: {exc}")
        FAILS.append(text)
        return
    if res is None:
        print(f"  ->model  {text!r}")
    else:
        print(f"  ->code   {text!r} [{res.intent}] {res.reply.splitlines()[0][:100]}")


print("A project from start to finish")
step("choose the folder", "setup", folder=0)
pid = step("add a person", "person_add", name="Nana Rose").get("person")
out = io.BytesIO()
with wave.open(out, "wb") as h:
    h.setnchannels(1)
    h.setsampwidth(2)
    h.setframerate(16000)
    h.writeframes(b"\x10\x00" * 16000 * 3)
raw = out.getvalue()
_c, early = D.handle_post({"do": "upload_start", "person": pid, "name": "x.wav", "bytes": len(raw), "recorded": True})
print(f"  {'ok  ' if _c == 409 else 'FAIL'} no recording before their yes: {_c}")
if _c != 409:
    FAILS.append("recording without a yes was allowed")
step("record their yes", "person_set", person=pid, consent="yes")
up = step("start a recording upload", "upload_start", person=pid, name="Kitchen talk.wav",
          bytes=len(raw), recorded=True).get("upload")
step("send the audio", "upload_chunk", upload=up, seq=1, data=base64.b64encode(raw).decode("ascii"))
step("finish the upload", "upload_finish", upload=up)
page = step("new page", "page_new", person=pid, title="The orchard").get("page")
_c, got = D.view({"what": "page", "person": pid, "page": page})
step("type and save the page", "page_save", person=pid, page=page, was=got.get("sha"),
     text="We picked apples in 1958. Grandpa sang.\n")
step("check the writing", "feedback", person=pid, page=page, kind="check")
_c, view = D.view({"what": "person", "person": pid})
print(f"  tree: {view.get('tree')}")
print(f"  next step offered: {view.get('next')}")
print(f"  files on disk: {sorted(p.relative_to(BOX).as_posix() for p in BOX.rglob('*') if p.is_file())}")

print("\nWhat Atlas does with each sentence ('->model' means the chat model answers freely)")
for text in (
        "what is the story desk", "how do I use the story desk", "open the story desk",
        "what can you do with stories", "can the story desk record audio",
        "help me write my family stories", "how is Nana Rose's story coming along",
        "check in with me every week about Nana Rose's story",
        "stop checking in about Nana Rose's story", "record my grandpa", "make a book cover for my story",
        "publish my book", "where are my story files", "can I share a story with my sister",
        "start a new story project", "write my story for me"):
    ask(text)

print(f"\n{len(FAILS)} failed: {FAILS}" if FAILS else "\nno crashes or refused steps")
sys.exit(1 if FAILS else 0)
