"""Turning a feature OFF raises no card (the owner's choice of 2026-12-23).

Every on/off switch chat can reach (jarvis_settings_registry.BOOL_SETTINGS) is
turned off with a stand-in gate that records any card it is asked for. The
settings folder is a new one holding a COPY of the framework file, so nothing in
this repository or on this PC is written, and no network connection can be made.

    python backend/test_off_raises_no_card.py
"""
import os
import shutil
import socket
import sys
import tempfile
import threading
import types

_HOME = tempfile.mkdtemp(prefix="jarvis-off-")
for _name in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR", "OPENJARVIS_HOME",
              "JARVIS_HOME"):
    os.environ[_name] = _HOME

from _where import BACKEND  # noqa: E402

sys.path.insert(0, str(BACKEND))
# A module with no settings folder of its own writes beside the caller.
os.chdir(_HOME)

# Some switches are lines in jarvis-framework.toml: give the writers a copy.
_HERE = os.path.dirname(os.path.abspath(__file__))
for _toml in (os.path.join(str(BACKEND), "jarvis-framework.toml"),
              os.path.join(_HERE, "rebuilt", "jarvis-framework.toml")):
    if os.path.isfile(_toml):
        _copy = os.path.join(_HOME, "jarvis-framework.toml")
        shutil.copyfile(_toml, _copy)
        os.environ["JARVIS_FRAMEWORK_TOML"] = _copy
        break


def _no_network(*a, **k):
    raise OSError("no network in this suite")


socket.socket.connect = _no_network

CARDS: list = []
GATE = types.ModuleType("jarvis_gate")


class _No:
    allowed = False
    tier = "ask"
    reason = "no"
    outcome = "denied"


def _check(action, *a, **k):
    CARDS.append(action)
    return _No()


GATE.check = _check
GATE._push = lambda *a, **k: None
sys.modules["jarvis_gate"] = GATE

import jarvis_settings_registry as R  # noqa: E402

bad = []
for setting in R.BOOL_SETTINGS:
    CARDS.clear()
    done: list = []

    def run(s=setting):
        try:
            done.append(s.set(False, peer="127.0.0.1", local=None))
        except Exception as exc:                        # noqa: BLE001
            done.append(exc)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(10)
    if not done or CARDS:
        bad.append(f"{setting.key}: {CARDS or 'did not finish'}")

ok = not bad and len(R.BOOL_SETTINGS) > 20
print(("ok    " if ok else "FAIL  ")
      + f"turning each of {len(R.BOOL_SETTINGS)} switches off raises no card")
for line in bad:
    print("      " + line)
print(f"{int(ok)} passed, {int(not ok)} failed")
sys.exit(0 if ok else 1)
