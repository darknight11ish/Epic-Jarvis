"""The second graphics card: detection, the switches, the second Ollama, the
hooks, and the patch.

    python3 test_second_card.py

What this proves (all without a graphics card, a real Ollama or the
owner's PC - nvidia-smi's output is replayed in its real CSV format, Ollama
answers from a stand-in on 127.0.0.1, and starting a process is recorded,
never done):

  - nvidia-smi parsing: one card; 2080 Super + 2060; 2080 Super + 2080 Ti;
    + a P100; an old driver with no compute_cap (retried, then looked up by
    name); garbage. The everyday ("primary") card by its rule.
  - every capable / not-capable reason, in words.
  - a switch: ON raises exactly one card, action second_card_enable; a
    second ON while it waits is refused (409); OFF is at once; ON is refused
    when not capable, when the main switch or a dependency is off, or when
    the tier is not "ask". Only "ask" + "approved" turns it on.
  - the second Ollama's command line and environment: 127.0.0.1 only, the
    card pinned by its id; a port someone else holds is left alone; it is
    stopped when everything is off, and only it.
  - lane_for() is None in every not-ready state.
  - the hooks do nothing when off: history trimming, a picture turn, the
    learner, browser_control; and what they do when on.
  - jarvis_compute's ranking fix.
  - second-card.patch applies to what the earlier patches wrote, and
    reverses; the install lists have it.
  - the committed jarvis-desktop fixture equals a fresh run.
"""
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import traceback
import types
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
# THE QUIZ IS FINISHED HERE (2026-11-04). Wave B's `dress_messages` adds one
# "Personalize Jarvis: the setup quiz is unfinished" system line while the quiz
# is unfinished, and an ABSENT setup.json reads as unfinished (0 of 25 answered)
# - so in a fresh config folder, as in CI, one more system line lands in every
# prompt this file pins word for word. This suite is about the SECOND CARD and
# nothing else, so it gives itself a finished quiz in its own throwaway config
# folder (never the owner's real one): every check below stays the exact byte
# comparison it was, and the line's own behaviour is proved in
# test_setup_quiz.py. The folder is created BEFORE any backend module (and so
# jarvis_framework, whose CONFIG_DIR is read once, at import) is imported.
_QUIZ_CFG = tempfile.mkdtemp(prefix="jarvis-second-card-")
os.environ["OPENJARVIS_CONFIG_DIR"] = _QUIZ_CFG
os.environ["JARVIS_CONFIG_DIR"] = _QUIZ_CFG
from _where import BACKEND, REPO, missing  # noqa: E402

for p in (REPO / "tools", HERE / "rebuilt"):
    if str(p) not in sys.path:
        sys.path.append(str(p))

import jarvis_compute as CP  # noqa: E402
import jarvis_second_card as SC  # noqa: E402
import jarvis_setup as _setup  # noqa: E402
Path(_QUIZ_CFG, "setup.json").write_text(json.dumps({
    "version": 2, "completed_version": _setup.QUIZ_VERSION, "runs": 1,
    "dismissed_at": None, "in_progress": {}, "answers": {},
    "completed_at": 1.0, "outcomes": []}), encoding="utf-8")
import jarvis_agent as AG  # noqa: E402
# The owner's manner line (jarvis_manner.py) has its own suite, test_manner.py;
# this one checks the rest of the request word for word, so it is left out here.
AG._manner_now = lambda *a, **k: None
# The typed answer's layout (jarvis_answer_style.py, 2026-11-25) has its own
# suite, test_answer_style.py; this one pins the request word for word, so the
# note is left out here.
AG.answer_style_message = lambda: None
# The Personalize Jarvis line (jarvis_agent.with_setup_state_note, Wave B
# 2026-11-03) is ONE system line added to every local turn while the quiz is
# unfinished - correct to send, but not inside a test that pins the request
# word for word. test_setup_quiz.py proves that line and its placing.
AG.setup_state_note = lambda: None
import jarvis_intake as IN  # noqa: E402
import gen_second_card_cases as G  # noqa: E402
import _ollama_wire as W  # noqa: E402

def _block(src, marker):
    """The block `marker` opens, delimited by INDENTATION, not by a count.

    `after[i:i + 900]` counted characters from the route header and hoped
    everything the check names was inside the next 900 of them - a promise
    about how long the route stays, which had to be re-tuned by hand when it
    grew (2026-10-03). The block ends where the indentation returns to the
    level of the line the marker sits on, however long it grew to.

    The text here is a fragment of jarvis_hud.py assembled by the patch stack,
    so it is not a parseable module and ast cannot be used on it; indentation
    is the structure that is available, and unlike a character count it is the
    same structure the Python parser reads.
    """
    at = src.find(marker)
    if at < 0:
        return ""
    start = src.rfind("\n", 0, at) + 1
    head = src[start:at]
    indent = len(head) - len(head.lstrip())
    lines = src[start:].split("\n")
    out = [lines[0]]
    for line in lines[1:]:
        if line.strip() and (len(line) - len(line.lstrip())) <= indent:
            break
        out.append(line)
    return "\n".join(out)


FAILED, PASSED = [], []
SKIPPED = []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def skip(why):
    """A check this machine cannot run: printed as `skip`, counted on its own,
    never as a pass. (It used to be check("SKIP - ...", True) - a condition of
    the constant True, so it printed as a pass and was counted as one.)"""
    SKIPPED.append(why)
    print(f"skip  {why}")


class Verdict:
    def __init__(self, allowed, tier="ask", outcome=None, request_id="r1", reason=""):
        self.allowed, self.tier, self.outcome = allowed, tier, outcome
        self.request_id, self.reason = request_id, reason


def check_tier_refusal(out, action, tier, label):
    """A route that refuses because the action's OWN tier is not "ask": the
    owner must read plain words with the next step in them, never the tier, and
    the technical half (the action, the tier, why that cannot be allowed) must
    still be there in `detail` for a bug report (2026-10-10).

    The old words were `"<action> is tier 'auto' in jarvis-framework.toml; ...
    it must be 'ask'"` - accurate and no use to the owner, who has just been
    told nothing happened and cannot tell what to do about it. This fails on
    that wording: it names the tier in the sentence a person reads."""
    error = str(out.get("error") or "")
    detail = str(out.get("detail") or "")
    check(f"{label}: the words the owner reads name no tier",
          "tier" not in error, error)
    check(f"{label}: ... and say where to put it back",
          "jarvis-framework.toml" in error and "ask" in error, error)
    check(f"{label}: ... and nothing was done, in those words",
          "nothing was" in error, error)
    check(f"{label}: the action and the tier are kept in `detail`, for a bug report",
          action in detail and repr(tier) in detail, detail)


# ------------------------------------------------------------ parsing --


#: A parent environment with the owner's secrets in it, beside what a program
#: really needs (bug audit 3, CONN-2). Windows spellings as Python on Windows
#: stores them (upper-case) and as written (mixed case) - both must work.
_CHILD_BASE = {
    "HUD_TOKEN": "pair-1", "JARVIS_TOKEN": "pair-2", "JARVIS_JOPLIN_TOKEN": "jt",
    "JARVIS_OBSIDIAN_API_KEY": "ok", "GITHUB_TOKEN": "gh", "OPENAI_API_KEY": "sk",
    "SMTP_PASSWORD": "pw", "CLIENT_SECRET": "cs", "OLLAMA_API_KEY": "ol",
    "CUDA_SNEAKY_TOKEN": "ct", "AWS_SECRET_ACCESS_KEY": "aws", "RANDOM_SETTING": "x",
    "SYSTEMROOT": "C:\\Windows", "WINDIR": "C:\\Windows", "PATH": "/bin", "PATHEXT": ".EXE",
    "TEMP": "t", "TMP": "t", "USERPROFILE": "u", "LOCALAPPDATA": "l", "APPDATA": "a",
    "HOMEDRIVE": "C:", "HOMEPATH": "\\u", "COMPUTERNAME": "pc", "USERNAME": "me",
    "PROCESSOR_ARCHITECTURE": "AMD64", "NUMBER_OF_PROCESSORS": "8", "OS": "Windows_NT",
    "PROGRAMFILES": "p", "ProgramFiles(x86)": "p86", "ProgramData": "pd",
    "SystemDrive": "C:", "COMSPEC": "cmd", "HOME": "/h", "LANG": "C", "LC_ALL": "C",
    "OLLAMA_MODELS": "D:\\models", "CUDA_PATH": "C:\\cuda",
}
_CHILD_SECRETS = ("HUD_TOKEN", "JARVIS_TOKEN", "JARVIS_JOPLIN_TOKEN", "JARVIS_OBSIDIAN_API_KEY",
                  "GITHUB_TOKEN", "OPENAI_API_KEY", "SMTP_PASSWORD", "CLIENT_SECRET",
                  "OLLAMA_API_KEY", "CUDA_SNEAKY_TOKEN", "AWS_SECRET_ACCESS_KEY")
_CHILD_ESSENTIALS = ("SYSTEMROOT", "WINDIR", "PATH", "PATHEXT", "TEMP", "TMP", "USERPROFILE",
                     "LOCALAPPDATA", "APPDATA", "HOMEDRIVE", "HOMEPATH", "COMPUTERNAME",
                     "USERNAME", "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS", "OS",
                     "PROGRAMFILES", "ProgramFiles(x86)", "ProgramData", "SystemDrive",
                     "COMSPEC", "HOME", "LANG", "LC_ALL")


def _leaked(env):
    """Names in `env` that are one of _CHILD_BASE's secrets, or carry one's value."""
    vals = {_CHILD_BASE[s] for s in _CHILD_SECRETS}
    return sorted(k for k in env if k in _CHILD_SECRETS or env[k] in vals)

def t_parsing():
    one = CP.parse_smi(G.SMI["one_card"])
    check("one card: parsed", len(one) == 1 and one[0].name == "NVIDIA GeForce RTX 2080 SUPER"
          and one[0].total_mb == 8192 and one[0].compute_cap == 7.5
          and one[0].display_active is True and one[0].uuid == G.U_2080S, repr(one))
    two = CP.parse_smi(G.SMI["2080s_2060"])
    check("2080 Super + 2060: both, in nvidia-smi order",
          [d.name for d in two] == ["NVIDIA GeForce RTX 2080 SUPER", "NVIDIA GeForce RTX 2060"]
          and two[1].total_mb == 12288 and two[1].display_active is False)
    ti = CP.parse_smi(G.SMI["2080s_2080ti"])
    check("2080 Super + 2080 Ti: 11,264 MiB", ti[1].total_mb == 11264 and ti[1].compute_cap == 7.5)
    p100 = CP.parse_smi(G.SMI["2080s_p100"])
    check("+ a P100: compute 6.0", p100[1].compute_cap == 6.0 and p100[1].total_mb == 16384)
    old = CP.parse_smi(G.SMI_OLD_DRIVER, CP.FIELDS_OLD)
    check("old driver, no compute_cap column: generation looked up by name",
          [d.compute_cap for d in old] == [7.5, 7.5], repr(old))
    check("a name nobody listed: unknown, not guessed",
          CP.compute_from_name("NVIDIA Quadro P6000 Special") is None)
    check("garbage parses to nothing",
          CP.parse_smi("Failed to initialize NVML: Driver/library version mismatch\n") == []
          and CP.parse_smi("0, x, y\n,,,,,,\n") == []
          and CP.parse_smi("0, GPU-1, A, [N/A], 1, 7.5, Enabled, 00000000:0a:00.0") == [])
    check("[N/A] free memory reads as 0, not a crash",
          CP.parse_smi("0, GPU-ab, X, 8192, [N/A], 7.5, [N/A], 00000000:0a:00.0")[0].free_mb == 0)
    # The query ladder: an old driver refuses the full query; the one without
    # compute_cap is used, and the result says capable.
    with G.World(G.SMI["2080s_2060"], old_driver=G.SMI_OLD_DRIVER):
        det = SC.detect(fresh=True)
    check("old driver: the full query refused, the next one used, still capable",
          det["capable"] is True and det["second"]["name"] == "NVIDIA GeForce RTX 2060", det["why"])
    with G.World("garbage\nmore garbage\n"):
        det = SC.detect(fresh=True)
    check("garbage from nvidia-smi: not capable, and says so",
          det["capable"] is False and "no NVIDIA graphics card" in det["why"], det["why"])


def t_primary_rule():
    devs = CP.parse_smi(G.SMI["2060_first"])
    p, why = CP.primary(devs, configured="")
    check("the monitor decides, whatever the numbering",
          p.name == "NVIDIA GeForce RTX 2080 SUPER" and "monitor" in why, why)
    p, why = CP.primary(devs, configured=G.U_2060)
    check("[compute] primary_gpu by id wins", p.uuid == G.U_2060 and "id" in why, why)
    p, why = CP.primary(devs, configured="1")
    check("[compute] primary_gpu by number works, and says an id is safer",
          p.index == 1 and "safer" in why, why)
    p, why = CP.primary(devs, configured="GPU-deadbeef-0000")
    check("a primary_gpu that is not here is ignored, and said to be",
          p.name == "NVIDIA GeForce RTX 2080 SUPER" and "ignored" in why, why)
    nodisp = [CP.Device(0, "A", 8192, 1), CP.Device(1, "B", 12288, 12000)]
    p, why = CP.primary(nodisp, configured="")
    check("no monitor seen: nvidia-smi's first card", p.index == 0 and "first" in why, why)
    check("no cards: None", CP.primary([], configured="")[0] is None)


def t_capable_and_not():
    cases = [
        ("one_card", False, "only one graphics card found"),
        ("2080s_2060", True, "Spare card (RTX 2060 12 GB) can take"),
        ("2060_first", True, "Spare card (RTX 2060 12 GB) can take"),
        ("2080s_2080ti", True, "Spare card (RTX 2080 Ti 11 GB) can take"),
        ("2080s_p100", False, "P100-PCIE-16GB is older than Turing"),
        ("2080s_1080", False, "GTX 1080 is older than Turing"),
        ("2080s_2060_6gb", False, "6 GB, which is not enough"),
    ]
    for name, capable, words in cases:
        with G.World(G.SMI[name]):
            det = SC.detect(fresh=True)
        check(f"{name}: capable={capable}, because '{words}'",
              det["capable"] is capable and words in det["why"], det["why"])
    with G.World(G.SMI["2080s_p100"]):
        det = SC.detect(fresh=True)
    check("the P100's reason points at MODEL-TOPOLOGY", "MODEL-TOPOLOGY" in det["why"])
    roles = {c["name"]: c["role"] for c in det["cards"]}
    check("cards[] names the P100 unused and the 2080 Super primary",
          roles == {"NVIDIA GeForce RTX 2080 SUPER": "primary", "Tesla P100-PCIE-16GB": "unused"})
    unknown = "0, GPU-aa11bb22-0000, NVIDIA GeForce RTX 2080 SUPER, 8192, 6000, 7.5, Enabled, 00000000:0a:00.0\n" \
              "1, GPU-cc33dd44-0000, Mystery Card 9000, 16384, 16000, [N/A], Disabled, 00000000:0b:00.0\n"
    with G.World(unknown):
        det = SC.detect(fresh=True)
    check("an unknown generation is 'not capable', in words",
          det["capable"] is False and "could not tell which generation" in det["why"], det["why"])
    noid = "0, , NVIDIA GeForce RTX 2080 SUPER, 8192, 6000, 7.5, Enabled, 00000000:0a:00.0\n" \
           "1, , NVIDIA GeForce RTX 2060, 12288, 12000, 7.5, Disabled, 00000000:0b:00.0\n"
    with G.World(noid):
        det = SC.detect(fresh=True)
    check("no card id: not capable (work is only ever pointed at a card by id)",
          det["capable"] is False and "id" in det["why"], det["why"])
    with G.World(G.SMI["2080s_2060"]):
        det = SC.detect(fresh=True)
    check("the 12 GB card gets qwen3:8b at 32K (7.69 GiB): HARDWARE-PROFILES 4.4, and more "
          "room than the main card's 16K (T3)",
          SC._feature_model("long_context", det) == ("qwen3:8b", 32768, 7.69))
    with G.World(G.SMI["2080s_2080ti"]):
        det = SC.detect(fresh=True)
    check("the 11 GB 2080 Ti gets qwen3:8b at 32K (7.69 GiB)",
          SC._feature_model("long_context", det) == ("qwen3:8b", 32768, 7.69))
    check("the arithmetic in the comment holds: 8B cache at 32K is 2.39 GiB; 7.36 needed "
          "(HARDWARE-PROFILES 8.2) + 0.33 start-up = 7.69; it fits a 12 GB card's 10.32",
          round(2 * 36 * 8 * 128 * 1.0625 * 32768 / 2 ** 30, 2) == 2.39
          and round(4.67 + 2.39 + 0.30, 2) == 7.36 and round(7.36 + 0.33, 2) == 7.69
          and round(12 - 0.60 - 0.33 - 0.75, 2) == 10.32)


# ------------------------------------------------------- a third card --
#
# docs/GPU-SUPPORT-RESEARCH-2026-09-27.md's recommendation #1: reshape
# detection to keep every capable extra card, not just the biggest, with
# NO behaviour change on a 1- or 2-card PC. What is checked here:
#
#   - 0 cards (t_capable_and_not's "garbage" case already covers this: no
#     card at all), 1, 2 and 3 detected, each with the right det["_lanes"].
#   - a third card that is too old (below Turing) is correctly EXCLUDED
#     from _lanes and still explained in cards[]'s own "why", by the exact
#     same words a not-capable second card already gets.
#   - det["second"] / det["_second"] / det["cards"] (the public contract)
#     are BYTE-FOR-BYTE the same with 3 cards present as they would be if
#     the third card were not read at all - proving the reshape changed
#     nothing a PC with fewer cards, or today's 2-card owner, can see.
#   - extra_lanes() surfaces the third (and beyond) card, in the same
#     plain-dict shape det["second"] already uses.

#: A third capable card (a second 2080 Ti, distinct id) for the tests below.
U_2080TI_2 = "GPU-51c0e8aa-6d2f-4b19-8e37-2a4c9f0b6d59"
#: Three capable cards: the primary, the second (the 2060, more memory) and
#: a third (the second 2080 Ti) - shared by t_third_card_reshape and the
#: third-card-lane tests below.
SMI_THREE = (f"0, {G.U_2080S}, NVIDIA GeForce RTX 2080 SUPER, 8192, 6120, 7.5, Enabled, 00000000:0a:00.0\n"
            f"1, {G.U_2060}, NVIDIA GeForce RTX 2060, 12288, 12030, 7.5, Disabled, 00000000:0b:00.0\n"
            f"2, {U_2080TI_2}, NVIDIA GeForce RTX 2080 Ti, 11264, 11010, 7.5, Disabled, 00000000:0c:00.0\n")


def t_third_card_reshape():
    # Two capable extra cards: the 2060 (12,288 MB) and a 2080 Ti (11,264 MB).
    # "second" must still be the 2060 (more memory) - completely unchanged
    # from today's single-candidate rule.
    three = (f"0, {G.U_2080S}, NVIDIA GeForce RTX 2080 SUPER, 8192, 6120, 7.5, Enabled, 00000000:0a:00.0\n"
             f"1, {G.U_2060}, NVIDIA GeForce RTX 2060, 12288, 12030, 7.5, Disabled, 00000000:0b:00.0\n"
             f"2, {U_2080TI_2}, NVIDIA GeForce RTX 2080 Ti, 11264, 11010, 7.5, Disabled, 00000000:0c:00.0\n")
    with G.World(three):
        det3 = SC.detect(fresh=True)
    with G.World(G.SMI["2080s_2060"]):
        det2 = SC.detect(fresh=True)
    check("3 capable-extra cards: still capable, 'second' is unchanged (the 2060)",
          det3["capable"] is True and det3["second"]["name"] == "NVIDIA GeForce RTX 2060")
    check("the public contract (second/cards/why) is untouched by a 3rd capable card: "
          "same second, same why, same primary as the 2-card case",
          det3["second"] == det2["second"] and det3["why"] == det2["why"]
          and det3["primary"] == det2["primary"])
    check("cards[] still says the SAME thing about the 2080 Ti it always would have: "
          "'unused', 'capable, but the RTX 2060 has more memory'",
          next(c for c in det3["cards"] if "2080 Ti" in c["name"])
          == {"index": 2, "uuid": U_2080TI_2, "name": "NVIDIA GeForce RTX 2080 Ti",
              "total_mb": 11264, "free_mb": 11010, "compute_cap": 7.5,
              "display_active": False, "role": "unused",
              "why": "capable, but the NVIDIA GeForce RTX 2060 has more memory"})
    check("det['_lanes'] (internal) now keeps BOTH capable extra cards, best memory first",
          [c.name for c in det3["_lanes"]]
          == ["NVIDIA GeForce RTX 2060", "NVIDIA GeForce RTX 2080 Ti"])
    check("det['_lanes'][0] IS the same object as det['_second'] - 'second' really is lanes[0]",
          det3["_lanes"][0] is det3["_second"])
    extra = SC.extra_lanes(det3)
    check("extra_lanes() surfaces exactly the third card, in second's own plain-dict shape",
          extra == [{"uuid": U_2080TI_2, "index": 2, "name": "NVIDIA GeForce RTX 2080 Ti",
                    "total_mb": 11264, "compute_cap": 7.5}])
    check("a 2-card PC has no extra lanes at all", SC.extra_lanes(det2) == [])


#: A second RTX 2060, tying the first one's memory exactly (12,288 MB each) -
#: for t_third_card_memory_tie below (2026-09-28 hardware-detection audit,
#: finding #2).
U_2060_TIE = "GPU-7d2c1e04-9a3b-4f6e-8c15-b0e2a41d7f93"


def t_third_card_memory_tie():
    # Two capable extra cards with the SAME memory (12,288 MB): the 2060 at
    # index 1 and a second 2060 at index 2. The tie-break (index) still
    # picks index 1 as "second" - unchanged - but the OTHER one's "why"
    # must say they tied, never claim the picked card "has more memory"
    # when it does not.
    tie = (f"0, {G.U_2080S}, NVIDIA GeForce RTX 2080 SUPER, 8192, 6120, 7.5, Enabled, 00000000:0a:00.0\n"
           f"1, {G.U_2060}, NVIDIA GeForce RTX 2060, 12288, 12030, 7.5, Disabled, 00000000:0b:00.0\n"
           f"2, {U_2060_TIE}, NVIDIA GeForce RTX 2060, 12288, 12010, 7.5, Disabled, 00000000:0c:00.0\n")
    with G.World(tie):
        det = SC.detect(fresh=True)
    check("tied memory: 'second' is still the lower-index card, unchanged",
          det["second"]["uuid"] == G.U_2060)
    check("the tied card's 'why' says they tied, never the false 'has more memory'",
          next(c for c in det["cards"] if c["uuid"] == U_2060_TIE)["why"]
          == "capable, but the NVIDIA GeForce RTX 2060 has the same amount of "
             "memory and was already picked")

    # A third card that is genuinely NOT capable (below Turing): excluded
    # from _lanes, and cards[] gives its REAL reason, never the generic
    # "more memory" line a merely-smaller capable card would get.
    old_third = (f"0, {G.U_2080S}, NVIDIA GeForce RTX 2080 SUPER, 8192, 6120, 7.5, Enabled, 00000000:0a:00.0\n"
                 f"1, {G.U_2060}, NVIDIA GeForce RTX 2060, 12288, 12030, 7.5, Disabled, 00000000:0b:00.0\n"
                 f"2, {G.U_P100}, Tesla P100-PCIE-16GB, 16384, 16270, 6.0, Disabled, 00000000:0c:00.0\n")
    with G.World(old_third):
        det_old = SC.detect(fresh=True)
    check("an incapable 3rd card does not change 'second' or capability",
          det_old["capable"] is True and det_old["second"]["name"] == "NVIDIA GeForce RTX 2060")
    check("the incapable 3rd card is excluded from _lanes",
          [c.name for c in det_old["_lanes"]] == ["NVIDIA GeForce RTX 2060"])
    check("extra_lanes() leaves the incapable 3rd card out entirely",
          SC.extra_lanes(det_old) == [])
    p100_row = next(c for c in det_old["cards"] if "P100" in c["name"])
    check("cards[] gives the P100's REAL reason (older than Turing), not 'more memory'",
          p100_row["role"] == "unused" and "older than Turing" in p100_row["why"]
          and "more memory" not in p100_row["why"], p100_row["why"])

    # 0 and 1 card: _lanes is always [], never missing or None.
    with G.World("garbage only\n"):
        det0 = SC.detect(fresh=True)
    check("no card at all: _lanes is [], not missing", det0.get("_lanes") == [])
    with G.World(G.SMI["one_card"]):
        det1 = SC.detect(fresh=True)
    check("one card: _lanes is [] (nothing else to be a lane)", det1["_lanes"] == [])
    check("one card: extra_lanes() is []", SC.extra_lanes(det1) == [])

    # extra_lanes() never raises on a bad/missing det.
    check("extra_lanes({}) is [] (no '_lanes' key at all)", SC.extra_lanes({}) == [])
    check("extra_lanes(None-ish) never raises", SC.extra_lanes({"_lanes": None}) == [])


def t_third_card_under_a_preset():
    """_detect_preset's own mirror of _lanes - a preset has exactly one lane
    slot (jarvis_hardware.py's own two-slot design, left unchanged - see the
    module docstring), so this only proves _lanes is always present and
    always matches the one lane card a preset can have (or [] when the
    lanes run inside the everyday Ollama, or there is no lane at all)."""
    import types
    chat_dev = CP.Device(index=0, name="NVIDIA GeForce RTX 2080 SUPER", total_mb=8192,
                         free_mb=6000, uuid=G.U_2080S, compute_cap=7.5, display_active=True)
    lane_dev = CP.Device(index=1, name="NVIDIA GeForce RTX 2060", total_mb=12288,
                         free_mb=12000, uuid=G.U_2060, compute_cap=7.5, display_active=False)
    chat_card = types.SimpleNamespace(uuid=G.U_2080S, name=chat_dev.name, total_gib=8.0)
    lane_card = types.SimpleNamespace(uuid=G.U_2060, name=lane_dev.name, total_gib=12.0)
    base = {"preset": "features", "long": ("qwen3:8b", 32768, 7.69), "pictures": None,
            "pictures_mode": None, "fit_target": None, "why_none": {}}
    with mock.patch.object(SC, "_cards", return_value=[chat_dev, lane_dev]):
        plan_with_lane = dict(base, chat_card=chat_card, lane_card=lane_card)
        det = SC._detect_preset(plan_with_lane, fresh=True)
        check("a preset with a real lane card: _lanes is exactly that one card",
              [c.name for c in det["_lanes"]] == ["NVIDIA GeForce RTX 2060"]
              and det["_lanes"][0] is lane_dev)
        check("extra_lanes() is [] under a preset (only one lane slot exists)",
              SC.extra_lanes(det) == [])
        plan_main = dict(base, chat_card=chat_card, lane_card=None)
        det_main = SC._detect_preset(plan_main, fresh=True)
        check("a preset with no separate lane card (main=True): _lanes is []",
              det_main["_lanes"] == [] and det_main["_main"] is True)


# ------------------------------------------------ a third card's own lane --
#
# The follow-up pass the reshape above deliberately left for later
# (jarvis_second_card.py's module docstring, "A THIRD CARD'S OWN LANE"):
# assigning one of the five features to a genuinely capable third card,
# its own approval card (THIRD_ACTION), and its own lane process
# (_THIRD_LANE), running alongside the second card's own lane - never
# instead of it, and never a default winner.

def t_third_port_never_shares_the_second_lanes_port():
    """Bug audit 2026-09-29: a [second_card] port of 11436 (the third lane's
    own default) made _third_port() fall back to that same 11436, so the two
    Ollama copies, which run at the same time, would fight over one port."""
    def with_cfg(cfg):
        return mock.patch.object(SC, "_cfg", lambda k, d=None: cfg.get(k, d))
    for cfg, label in (({}, "no config"),
                       ({"port": SC.DEFAULT_THIRD_PORT}, "second port = the third's default"),
                       ({"third_port": SC.DEFAULT_PORT}, "third port = the second's default"),
                       ({"third_port": SC.MAIN_OLLAMA_PORT}, "third port = the main Ollama's"),
                       ({"port": SC.EVERYDAY_LANE_PORT, "third_port": SC.EVERYDAY_LANE_PORT},
                        "both set to the everyday lane's port")):
        with with_cfg(cfg):
            t, sec = SC._third_port(), SC._port()
            check(f"{label}: the third lane's port is its own",
                  t not in (sec, SC.MAIN_OLLAMA_PORT) and 1024 <= t <= 65535, (t, sec))


def t_third_port_is_disjoint_from_every_lane_port():
    """Defect A, measured 2026-11-04 and fixed the same day.

    DEFAULT_THIRD_PORT was 11436 from 2026-09-28 (5cc47a9c4). On 2026-10-16 the
    owner's EVERYDAY lane moved onto 11436 (2f85d772d, PR #440) - so the third
    card's lane and the assistant's everyday lane both claimed one port, and
    _third_port()'s guard only ever checked 11434 and 11435, so it could not
    see it. Turning the third-card feature on would either fail to bind or
    steal the everyday port.

    This test is deliberately broader than the one above it: it reads each
    lane module's OWN constant rather than SC's copies, so it still catches the
    collision if a lane moves again, and it asserts the SHIPPED default (not
    just whatever _third_port() computes from the current config) - the check
    that was missing. It also proves the loud guard exists and fires.

    It carries one port that has no owning module: 11439, which the 2026-11-04
    Q6 ruling RESERVES for the VoiceStudio sidecar (not a Jarvis module yet) and
    names in the guard set. That one is asserted as the literal the ruling
    gives, so the test cannot quietly follow a constant invented for a
    component this repo does not ship.

    Fails on the base commit (11436 IS the everyday lane's port) and passes
    after the fix (11438 is on no lane in this repo).
    """
    import jarvis_model_lanes as L
    import jarvis_screen_picture as SP
    import jarvis_big_coder as BC

    #: The VoiceStudio sidecar's reserved port, from the 2026-11-04 Q6 ruling.
    #: A literal on purpose: there is no `jarvis_voicestudio` module to read.
    VOICE_STUDIO_SIDECAR_PORT = 11439

    # Every port an Ollama copy in this repo can listen on, read from the
    # module that owns it - never from a copy pasted into this test.
    lanes = {
        "Ollama itself (jarvis_second_card.MAIN_OLLAMA_PORT)": SC.MAIN_OLLAMA_PORT,
        "the second card's lane (jarvis_second_card.DEFAULT_PORT)": SC.DEFAULT_PORT,
        "the everyday lane (jarvis_model_lanes)": L.lane_by_key("everyday").port,
        "the coding lane (jarvis_model_lanes)": L.lane_by_key("coding").port,
        "the pooled lane (jarvis_model_lanes.POOLED_PORT)": L.POOLED_PORT,
        "the pooled lane (jarvis_big_coder.BIG_PORT)": BC.BIG_PORT,
        "the screen-picture lane (jarvis_screen_picture.DEFAULT_PORT)": SP.DEFAULT_PORT,
        # Reserved, not in use: no module owns it yet, so it is the literal.
        "the VoiceStudio sidecar's reserved port (Q6 ruling)": VOICE_STUDIO_SIDECAR_PORT,
    }
    for lane in BC.LANES:
        port = lane.get("port") if isinstance(lane, dict) else getattr(lane, "port", None)
        if port:
            lanes[f"jarvis_big_coder lane {lane}"] = int(port)

    check("DEFECT A: the shipped third-lane default is on NO other lane's port",
          SC.DEFAULT_THIRD_PORT not in lanes.values(),
          (SC.DEFAULT_THIRD_PORT,
           {n: p for n, p in lanes.items() if p == SC.DEFAULT_THIRD_PORT}))
    check("... and SC.LANE_PORTS is that same table, so the guard cannot drift from it",
          set(SC.LANE_PORTS) == set(lanes.values()),
          (sorted(SC.LANE_PORTS), sorted(set(lanes.values()))))
    check("the VoiceStudio sidecar's 11439 is guarded as the ruling's LITERAL, "
          "not read from a module this repo does not have",
          VOICE_STUDIO_SIDECAR_PORT in SC.LANE_PORTS,
          (sorted(SC.LANE_PORTS), VOICE_STUDIO_SIDECAR_PORT))

    # _third_port() must miss every lane under every plausible configuration,
    # not only under the empty one the test above tries.
    def with_cfg(cfg):
        return mock.patch.object(SC, "_cfg", lambda k, d=None: cfg.get(k, d))
    for cfg, label in (({}, "no config"),
                       ({"port": SC.DEFAULT_THIRD_PORT}, "second port = the third's default"),
                       ({"third_port": 11436}, "third port = the everyday lane's"),
                       ({"third_port": 11437}, "third port = the screen-picture lane's"),
                       ({"third_port": 11439},
                        "third port = the VoiceStudio sidecar's reserved one"),
                       ({"third_port": 11450}, "third port = the pooled lane's"),
                       ({"third_port": 11434}, "third port = Ollama's own")):
        with with_cfg(cfg):
            t, sec = SC._third_port(), SC._port()
        clash = [n for n, p in lanes.items() if p == t]
        check(f"{label}: _third_port() = {t} is on no other lane's port",
              t not in lanes.values(), (t, sec, clash))
        check(f"{label}: ... and it is still never the second card's own port",
              t != sec, (t, sec))

    # THE LOUD GUARD: a default that collides must raise at import, not be
    # silently stepped over. Simulated by calling the guard with a bad value.
    real = SC.DEFAULT_THIRD_PORT
    try:
        SC.DEFAULT_THIRD_PORT = 11436
        raised = None
        try:
            SC._refuse_a_colliding_third_port_default()
        except RuntimeError as exc:
            raised = str(exc)
        check("a future default that collides raises RuntimeError, in words",
              raised is not None and "11436" in raised and "already a lane port" in raised,
              raised)
    finally:
        SC.DEFAULT_THIRD_PORT = real
    SC._refuse_a_colliding_third_port_default()   # the shipped one is fine


def t_third_card_no_default_winner():
    with G.World(SMI_THREE) as w:
        w.switches(master=True, long_context=True)
        st = SC.status()
        check("a capable third card sits there, unassigned, and does nothing",
              st["third"]["capable"] is True and st["third"]["assigned"] is None
              and st["third"]["lane"]["state"] == "off"
              and "Assign one of the switches above" in st["third"]["why"], st["third"])
        check("only ONE process was started (the second lane, for long_context)",
              len(w.started) == 1)
        check("assignable lists only the switches that are actually on",
              st["third"]["assignable"] == ["long_context"])
        card = st["third"]["card"]
        check("the third card is the 2080 Ti, not the 2060 (still 'second')",
              card is not None and card["uuid"] == U_2080TI_2
              and st["detected"]["second"]["uuid"] == G.U_2060)
    with G.World(G.SMI["2080s_2060"]) as w:
        w.switches(master=True, long_context=True)
        st = SC.status()
        check("only two cards: no capable third card, in words",
              st["third"]["capable"] is False and st["third"]["card"] is None
              and "No capable third graphics card" in st["third"]["why"])


def t_third_card_assign_needs_feature_on_first():
    with G.World(SMI_THREE) as w:
        code, out = SC.request_change("third", assign="vision")
        check("assigning a feature that is not on yet: 400, in words, no card",
              code == 400 and "Turn" in out["error"] and "Pictures" in out["error"], out)
        code, out = SC.request_change("third", assign="nope")
        check("an unknown feature id: 400", code == 400 and "second-card feature" in out["error"])
        code, out = SC.request_change("third", assign=123)
        check("assign must be a string or null", code == 400 and "assign" in out["error"])
    with G.World(G.SMI["2080s_2060"]) as w:
        w.switches(master=True, long_context=True)
        code, out = SC.request_change("third", assign="long_context")
        check("no capable third card: 503, in words",
              code == 503 and "no capable third graphics card" in out["error"], out)


def t_third_card_approval_card():
    with G.World(SMI_THREE) as w:
        w.switches(master=True, long_context=True)
        seen = []
        gate = lambda a, d, p: seen.append((a, d, p)) or Verdict(True, "ask", "approved")
        code, out = SC.request_change("third", assign="long_context", gate=gate,
                                      spawn=lambda fn: None)
        check("assigning: a card is raised, nothing moved yet",
              code == 200 and out["pending"] is True and out["assigned"] is None
              and SC._read_switches()["third_feature"] is None, out)
        check("status lists 'third' as pending",
              "third" in SC.status()["pending"])
        code2, out2 = SC.request_change("third", assign="long_context", gate=gate,
                                        spawn=lambda fn: None)
        check("a second ask while the card waits: 409",
              code2 == 409 and "already waiting" in out2["error"])
        code, out = SC.request_change("third", assign=None)
        check("unassigning while waiting withdrew the card, at once, no card",
              code == 200 and out["assigned"] is None and not seen)
        check("status no longer lists it as pending", "third" not in SC.status()["pending"])
        # The real thing: the card is answered yes.
        code, out = SC.request_change("third", assign="long_context", gate=gate)
        check("approved: exactly one card, action second_card_third_assign",
              len(seen) == 1 and seen[0][0] == SC.THIRD_ACTION, seen)
        action, detail, text = seen[0]
        check("the card names BOTH cards, says instead-of, says at the same time, "
              "says 127.0.0.1 only, and that nothing leaves",
              "Longer conversations" in text and "2080 Ti" in text and "2060" in text
              and "instead of" in text and "AT THE SAME TIME" in text
              and f"127.0.0.1:{SC.DEFAULT_THIRD_PORT}" in text and "Nothing leaves this PC" in text
              and "If you say no" in text and detail["leaves_this_pc"] is False, text)
        check("and the assignment is set", SC._read_switches()["third_feature"] == "long_context")
        code, out = SC.request_change("third", assign="long_context")
        check("asking again for the SAME assignment: already on, no card",
              code == 200 and out["pending"] is False and out["assigned"] == "long_context", out)
        seen.clear()
        # Denied: stays unassigned.
        SC.request_change("third", assign=None)
        code, out = SC.request_change("third", assign="vision", gate=gate)
        check("vision is not on yet: refused before any card",
              code == 400 and not seen, out)
        w.switches(master=True, long_context=True, vision=True)
        deny = lambda a, dd, p: Verdict(False, "ask", "denied")
        SC.request_change("third", assign="vision", gate=deny)
        check("denied: stays unassigned", SC._read_switches()["third_feature"] is None)
        # Withdrawn mid-flight: answered yes, but changed while it waited.
        held = []
        SC.request_change("third", assign="vision",
                          gate=lambda a, dd, p: Verdict(True, "ask", "approved"),
                          spawn=held.append)
        SC.request_change("third", assign=None)
        held[0]()
        check("approved after being changed while it waited: stays unassigned",
              SC._read_switches()["third_feature"] is None
              and SC._LAST["third"]["outcome"] == "withdrawn")
        # The feature is turned off while its own third-card card waits.
        held2 = []
        SC.request_change("third", assign="vision",
                          gate=lambda a, dd, p: Verdict(True, "ask", "approved"),
                          spawn=held2.append)
        SC.request_change("vision", False)
        held2[0]()
        check("the feature went off while the card waited: refused, stays unassigned",
              SC._read_switches()["third_feature"] is None
              and SC._LAST["third"]["outcome"] == "refused"
              and "Pictures" in SC._LAST["third"]["reason"], SC._LAST.get("third"))
        code, out = SC.request_change("third", assign="long_context", gate=gate,
                                      tier_of=lambda a: "auto")
        check("tier not 'ask': refused before any card", code == 503)
        check_tier_refusal(out, "second_card_third_assign", "auto", "the third card's assignment")


def t_third_card_lane_independent():
    with G.World(SMI_THREE, installed=("qwen3:8b", "qwen3:14b", "qwen2.5vl:7b")) as w:
        w.switches(master=True, long_context=True, vision=True, third_feature="vision",
                   third_card=U_2080TI_2)
        st = SC.status()
        check("both lanes are running: the second (long_context) and the third (vision)",
              st["lane"]["state"] == "running" and st["third"]["lane"]["state"] == "running",
              (st["lane"], st["third"]))
        check("two SEPARATE processes were started, on two different ports",
              len(w.started) == 2)
        ports = sorted(p.kwargs["env"]["OLLAMA_HOST"] for p in w.started)
        check(f"11435 (the second lane) and {SC.DEFAULT_THIRD_PORT} (the third lane), "
              f"never the same port",
              ports == ["127.0.0.1:11435", f"127.0.0.1:{SC.DEFAULT_THIRD_PORT}"], ports)
        third_env = next(p.kwargs["env"] for p in w.started
                         if p.kwargs["env"]["OLLAMA_HOST"]
                         == f"127.0.0.1:{SC.DEFAULT_THIRD_PORT}")
        check("the third lane is pinned to the THIRD card's id, not the second's",
              third_env["CUDA_VISIBLE_DEVICES"] == U_2080TI_2
              and G.U_2060 not in third_env["CUDA_VISIBLE_DEVICES"])
        lc = SC.lane_for("long_context")
        vi = SC.lane_for("vision")
        check("long_context still answers from the second card's own lane",
              lc is not None and lc.url == "http://127.0.0.1:11435")
        check("vision answers from the THIRD card's lane, at the same time",
              vi is not None and vi.url == f"http://127.0.0.1:{SC.DEFAULT_THIRD_PORT}"
              and "third graphics card" in vi.why, vi)
        # Turning vision off stops ONLY the third lane; long_context (still on
        # the second) keeps running - the two lanes are independent.
        SC.request_change("vision", False)
        st = SC.status()
        check("vision off: only the third lane stops; the second keeps running",
              st["third"]["lane"]["state"] == "off" and st["lane"]["state"] == "running")
        check("the assignment itself is kept (vision could be turned back on)",
              SC._read_switches()["third_feature"] == "vision")
        check("status says the assignment is kept but the feature is off",
              "is off" in st["third"]["why"], st["third"]["why"])
    # Everything on the second card moved to the third: the second lane does
    # not start at all - starting it would hold the second card open for
    # nothing (2026-09-28's fix to _wanted()).
    with G.World(SMI_THREE) as w:
        w.switches(master=True, long_context=True, third_feature="long_context",
                   third_card=U_2080TI_2)
        st = SC.status()
        check("moved entirely to the third card: the second lane stays off, in words",
              st["lane"]["state"] == "off" and "moved to the third card" in st["lane"]["why"],
              st["lane"])
        check("only ONE process was started (the third lane)", len(w.started) == 1)
        check("the third lane is running, and lane_for('long_context') uses it",
              st["third"]["lane"]["state"] == "running"
              and SC.lane_for("long_context").url
              == f"http://127.0.0.1:{SC.DEFAULT_THIRD_PORT}")


def t_switches():
    with G.World(G.SMI["2080s_2060"]) as w:
        seen = []
        gate = lambda a, d, p: seen.append((a, d, p)) or Verdict(True, "ask", "approved")
        code, out = SC.request_change("long_context", True, gate=gate)
        check("a feature before the main switch: refused, in words",
              code == 400 and "main switch" in out["error"] and not seen, out)
        code, out = SC.request_change("master", True, gate=gate, spawn=lambda fn: None)
        check("master ON: a card is raised, nothing is on yet",
              code == 200 and out == {"ok": True, "enabled": False, "pending": True,
                                      "message": out["message"]}
              and SC._read_switches()["master"] is False)
        code2, out2 = SC.request_change("master", True, gate=gate, spawn=lambda fn: None)
        check("a second ON while the card waits: 409", code2 == 409 and "already waiting" in out2["error"])
        check("status lists it as pending", SC.status()["pending"] == ["master"])
        code, out = SC.request_change("master", False)
        check("OFF is at once and needs no card", code == 200 and out["enabled"] is False and not seen)
        check("OFF withdrew the waiting card", SC.status()["pending"] == [])
        # Now the real thing: the card is answered yes.
        code, out = SC.request_change("master", True, gate=gate)
        check("approved: exactly one card, action second_card_enable",
              len(seen) == 1 and seen[0][0] == "second_card_enable", seen)
        d, text = seen[0][1], seen[0][2]
        check("the card names the card, says 127.0.0.1 only, and that nothing leaves",
              "RTX 2060" in text and "127.0.0.1:11435" in text and "Nothing leaves this PC" in text
              and "If you say no" in text and d["leaves_this_pc"] is False, text)
        check("and the main switch is on", SC._read_switches()["master"] is True)
        seen.clear()
        code, out = SC.request_change("browser_control", True, gate=gate)
        check("browser_control without long_context: refused, no card",
              code == 400 and "Longer conversations" in out["error"] and not seen, out)
        code, out = SC.request_change("long_context", True, gate=gate)
        check("long_context: one card, with the model and memory on it",
              code == 200 and len(seen) == 1 and "qwen3:8b" in seen[0][2]
              and "7.7 GB" in seen[0][2] and seen[0][1]["model"] == "qwen3:8b")
        check("long_context is on", SC._read_switches()["features"]["long_context"] is True)
        # A "yes" that is not a person: refused.
        for label, v in (("tier notify", Verdict(True, "notify", "notify")),
                         ("tier auto", Verdict(True, "auto", "auto")),
                         ("denied", Verdict(False, "ask", "denied")),
                         ("timed out", Verdict(False, "ask", "timed_out")),
                         ("old gate, allowed on auto", Verdict(True, "auto", None))):
            SC.request_change("vision", False)
            SC.request_change("vision", True, gate=lambda a, dd, p, v=v: v)
            check(f"{label}: vision stays off", SC._read_switches()["features"]["vision"] is False)
        # Switched off while the card waited, then approved: stays off.
        held = []
        SC.request_change("vision", True, gate=lambda a, dd, p: Verdict(True, "ask", "approved"),
                          spawn=lambda fn: held.append(fn))
        SC.request_change("vision", False)
        held[0]()
        check("OFF while waiting, then approved: the later OFF wins",
              SC._read_switches()["features"]["vision"] is False)
        # AP-5: two full rounds; the first card is answered last.
        cards = []
        yes = lambda a, dd, p: Verdict(True, "ask", "approved")
        SC.request_change("vision", True, gate=yes, spawn=cards.append)
        SC.request_change("vision", False)
        SC.request_change("vision", True, gate=yes, spawn=cards.append)
        SC.request_change("vision", False)
        cards[0]()
        check("two ON/OFF rounds, the FIRST card approved: the later OFF still wins",
              len(cards) == 2 and SC._read_switches()["features"]["vision"] is False)
        cards[1]()
        check("... and the second card too",
              SC._read_switches()["features"]["vision"] is False)
        code, out = SC.request_change("vision", True, gate=gate, tier_of=lambda a: "auto")
        check("tier not 'ask': refused before any card", code == 503)
        check_tier_refusal(out, "second_card_enable", "auto", "the second card's switch")
        check("unknown feature: 400", SC.request_change("nope", True)[0] == 400)
        check("enabled must be a boolean", SC.handle_post({"feature": "vision", "enabled": "yes"})[0] == 400)
        check("a body that is not an object: 400", SC.handle_post([1])[0] == 400)
    with G.World(G.SMI["one_card"]) as w:
        seen = []
        code, out = SC.request_change("master", True, gate=lambda *a: seen.append(a))
        check("ON with no capable card: 503 with the reason, no card",
              code == 503 and "only one graphics card" in out["error"] and not seen, out)
    with G.World(G.SMI["2080s_1080"]):
        code, out = SC.request_change("master", True, gate=lambda *a: None)
        check("ON with an old second card: 503, says why", code == 503 and "older than Turing" in out["error"])
    # AP-4: the cards say exactly what starts if the owner says yes.
    with G.World(G.SMI["2080s_2060"]) as w:
        seen = []
        gate = lambda a, d, p: seen.append(p) or Verdict(True, "ask", "approved")
        w.switches(master=True, long_context=True, browser_control=True)
        SC.request_change("master", False)
        check("master OFF keeps the owner's feature choices",
              SC._read_switches()["features"]["long_context"] is True
              and SC._read_switches()["features"]["browser_control"] is True)
        SC.request_change("master", True, gate=gate)
        check("master card with features left on: names them, never 'nothing starts yet'",
              seen and "nothing starts yet" not in seen[0]
              and "\"Longer conversations\" and \"Browser control\" start working again at once"
              in seen[0], seen)
        check("... and approving it really starts the lane (the card was true)",
              len(w.started) == 1 and w.running())
        seen.clear()
        SC.request_change("long_context", False)
        check("Longer conversations OFF keeps Browser control's choice",
              SC._read_switches()["features"]["browser_control"] is True)
        SC.request_change("long_context", True, gate=gate)
        check("the long_context card says Browser control comes back too",
              seen and "\"Browser control\" is still switched on from before, so it starts "
              "working again too" in seen[0], seen)
        seen.clear()
        w.switches(master=False)
        SC.request_change("master", True, gate=gate)
        check("master card with nothing left on: 'nothing starts yet'",
              seen and "nothing starts yet" in seen[0], seen)
        # A feature's card answered after the main switch went off.
        held = []
        SC.request_change("vision", True, gate=lambda a, dd, p: Verdict(True, "ask", "approved"),
                          spawn=held.append)
        SC.request_change("master", False)
        held[0]()
        check("feature approved after master went OFF: stays off, refused with the reason",
              SC._read_switches()["features"]["vision"] is False
              and SC._LAST["vision"]["outcome"] == "refused"
              and "main second-card switch was turned off" in SC._LAST["vision"]["reason"],
              SC._LAST.get("vision"))
    # The approval must never be automatic: the module never calls approve.
    src = (HERE / "jarvis_second_card.py").read_text(encoding="utf-8")
    code_only = re.sub(r'(?s)""".*?"""', "", src)
    check("no auto-approve anywhere in the module",
          "auto_approve" not in code_only and "confirm_auto" not in code_only)


# ---------------------------------------------------------- the process --

def t_the_second_ollama():
    with G.World(G.SMI["2080s_2060"]) as w:
        w.switches(master=True, long_context=True)
        st = SC.status()
        check("master + a feature on: the second Ollama is started, and running",
              len(w.started) == 1 and st["lane"]["state"] == "running", st["lane"])
        p = w.started[0]
        env = p.kwargs["env"]
        check("the command is `ollama serve`", p.args == ["/usr/local/bin/ollama", "serve"])
        check("it listens on 127.0.0.1:11435 only", env["OLLAMA_HOST"] == "127.0.0.1:11435")
        check("it sees only the second card, by its id",
              env["CUDA_VISIBLE_DEVICES"] == G.U_2060 and G.U_2080S not in env["CUDA_VISIBLE_DEVICES"])
        check("PCI order, q8_0 cache, one model, one conversation, 32K",
              env["CUDA_DEVICE_ORDER"] == "PCI_BUS_ID" and env["OLLAMA_KV_CACHE_TYPE"] == "q8_0"
              and env["OLLAMA_MAX_LOADED_MODELS"] == "1" and env["OLLAMA_NUM_PARALLEL"] == "1"
              and env["OLLAMA_CONTEXT_LENGTH"] == "32768")
        check("flash attention left to Ollama's auto (MODEL-TOPOLOGY: do not force it)",
              "OLLAMA_FLASH_ATTENTION" not in env)
        lane = SC.lane_for("long_context")
        check("lane_for: the loopback lane, the model, 32K",
              lane is not None and lane.url == "http://127.0.0.1:11435"
              and lane.model == "qwen3:8b" and lane.num_ctx == 32768, repr(lane))
        check("asking again does not start a second one", len(w.started) == 1)
        SC.request_change("long_context", False)
        check("everything off: it is stopped - that one, and only that one",
              w.killed == [p] and SC._LANE.state == "off")
    for bad in (dict(host="0.0.0.0"), dict(host="192.168.1.5")):
        try:
            SC.lane_env(G.U_2060, port=11435, num_ctx=16384, base={}, **bad)
            check(f"lane_env refuses host {bad['host']}", False)
        except ValueError:
            check(f"lane_env refuses host {bad['host']}", True)
    for bad_id in ("1", "0", "", "GPU-x; rm -rf"):
        try:
            SC.lane_env(bad_id, port=11435, num_ctx=16384, base={})
            check(f"lane_env refuses the card id {bad_id!r}", False)
        except ValueError:
            check(f"lane_env refuses the card id {bad_id!r}", True)
    try:
        SC.lane_env(G.U_2060, port=11434, num_ctx=1, base={})
        check("lane_env refuses the everyday Ollama's port", False)
    except ValueError:
        check("lane_env refuses the everyday Ollama's port", True)
    env = SC.lane_env(G.U_2060, port=11435, num_ctx=1, base={
        "OLLAMA_HOST": "0.0.0.0:11434", "OLLAMA_ORIGINS": "*", "OLLAMA_SCHED_SPREAD": "1",
        "OLLAMA_FLASH_ATTENTION": "1", "PATH": "/bin"})
    check("inherited settings that would widen it are dropped",
          env["OLLAMA_HOST"] == "127.0.0.1:11435" and "OLLAMA_ORIGINS" not in env
          and "OLLAMA_SCHED_SPREAD" not in env and "OLLAMA_FLASH_ATTENTION" not in env
          and env["PATH"] == "/bin")
    # CONN-2: built from an allowlist, so no secret of Jarvis's goes to Ollama.
    env = SC.lane_env(G.U_2060, port=11435, num_ctx=1, base=_CHILD_BASE)
    check("lane_env: no token, key, password or secret of Jarvis's reaches the second Ollama",
          not _leaked(env), repr(_leaked(env)))
    check("lane_env: what Windows needs to start a program is kept, and OLLAMA_MODELS",
          all(env.get(k) == _CHILD_BASE[k] for k in _CHILD_ESSENTIALS + ("OLLAMA_MODELS",)),
          repr(sorted(set(_CHILD_ESSENTIALS) - set(env))))
    check("lane_env: an unrelated setting is not inherited",
          "RANDOM_SETTING" not in env and "CUDA_PATH" not in env)
    # Vulkan is on in Ollama by default and ignores CUDA_VISIBLE_DEVICES, so
    # removing GGML_VK_VISIBLE_DEVICES alone left the other card reachable.
    check("lane_env switches Ollama's Vulkan route off (OLLAMA_VULKAN=0)",
          env.get("OLLAMA_VULKAN") == "0" and "GGML_VK_VISIBLE_DEVICES" not in env, env)
    check("lane_env makes the second Ollama refuse cloud models itself (OLLAMA_NO_CLOUD=1)",
          env.get("OLLAMA_NO_CLOUD") == "1", env)
    check("...even when the owner's own environment turns it on",
          SC.lane_env(G.U_2060, port=11435, num_ctx=1,
                      base={"OLLAMA_VULKAN": "1"}).get("OLLAMA_VULKAN") == "0")
    check("flash attention 'on' in the toml is honoured",
          SC.lane_env(G.U_2060, port=11435, num_ctx=1, base={}, flash="on")["OLLAMA_FLASH_ATTENTION"] == "1")
    # flash_attention = "off" with the lane's q8_0 cache: llama.cpp refuses
    # to load the model (llama-context.cpp ~3737-3741). Refused, in words.
    with G.World(G.SMI["2080s_2060"]) as w:
        w.switches(master=True, long_context=True)
        cfg = {"flash_attention": "off"}
        with mock.patch.object(SC, "_cfg", lambda key, default=None: cfg.get(key, default)):
            st = SC.status()
        check("flash_attention 'off': not started, and says why and what to do",
              not w.started and st["lane"]["state"] == "failed"
              and "flash_attention is \"off\"" in st["lane"]["why"]
              and "q8_0" in st["lane"]["why"] and "Delete that line" in st["lane"]["why"],
              st["lane"])
        cfg["flash_attention"] = "on"
        SC._LANE.failed_at = -1e9
        with mock.patch.object(SC, "_cfg", lambda key, default=None: cfg.get(key, default)):
            st = SC.status()
        check("flash_attention 'on' still starts it",
              len(w.started) == 1 and st["lane"]["state"] == "running", st["lane"])
    with G.World(G.SMI["2080s_2060"], foreign_on_port=True) as w:
        w.switches(master=True, long_context=True)
        st = SC.status()
        check("an Ollama Jarvis did not start holds the port: not used, not stopped",
              st["lane"]["state"] == "failed" and "did not start it" in st["lane"]["why"]
              and not w.started and not w.killed, st["lane"])
        check("and lane_for is None", SC.lane_for("long_context") is None)
    with G.World(G.SMI["2080s_2060"]) as w:
        w.switches(master=True, long_context=True)
        SC._which = lambda name: None
        st = SC.status()
        check("no ollama on PATH: failed, said plainly",
              st["lane"]["state"] == "failed" and "PATH" in st["lane"]["why"])
    with G.World(G.SMI["2080s_2060"]) as w:
        w.switches(master=True, long_context=True)
        SC.status()
        w.started[0].alive = False
        SC._LANE.failed_at = -1e9
        st = SC.status()
        check("it stopped by itself: failed, with the reason",
              st["lane"]["state"] == "failed" and "stopped by itself" in st["lane"]["why"])
    with G.World(G.SMI["2080s_2060"]) as w:
        w.switches(master=True, long_context=True)
        SC.status()
        w.smi = G.SMI["one_card"]
        CP._cache.update(at=-1e9, cards=None)
        st = SC.status()
        check("the card disappears: the lane is stopped, the choice kept",
              w.killed and st["lane"]["state"] == "off" and st["enabled"] is True
              and st["active"] is False and st["features"][0]["enabled"] is True
              and st["features"][0]["active"] is False
              and "choice is kept" in st["features"][0]["why"])


class _FakeColibri:
    """A colibri process as jarvis_big_model records one: alive, never real."""
    pid = 900003

    def poll(self):
        return None


def _colibri_on(uuid):
    """jarvis_big_model's engine, loaded on `uuid` with cuda = "on", the way
    _Engine._start leaves it (the claim included)."""
    import jarvis_big_model as BM
    BM._reset_for_tests()
    BM._ENGINE.state, BM._ENGINE.card, BM._ENGINE.proc = "ready", uuid, _FakeColibri()
    CP.claim_card(uuid, "big_model")
    return BM


def t_big_model_holds_the_card():
    # AP-1: the lane used to start on the card colibri was using. Only the
    # reverse (colibri refusing while the lane runs) was guarded.
    import jarvis_big_model as BM
    kill = BM._kill_tree
    BM._kill_tree = lambda p: None
    try:
        with G.World(G.SMI["2080s_2060"]) as w:
            w.switches(master=True, long_context=True)
            _colibri_on(G.U_2060)
            st = SC.status()
            check("colibri on the second card: the lane is not started on it",
                  not w.started and st["lane"]["state"] == "off", st["lane"])
            check("and says why, in words",
                  st["lane"]["why"] == ("the big model is using the NVIDIA GeForce RTX 2060; "
                                        "it stops after 10 idle minutes"), st["lane"]["why"])
            check("engine_card() names the card, and reads only",
                  BM.engine_card() == {"uuid": G.U_2060, "state": "ready", "idle_minutes": 10})
            check("lane_for is None meanwhile", SC.lane_for("long_context") is None
                  and not w.started)
            code, out = SC.request_change("vision", True, gate=lambda *a: Verdict(True))
            check("ON while colibri holds it: 409 with the same sentence, no card",
                  code == 409 and out["error"] == ("Not now: the big model is using the NVIDIA "
                                                   "GeForce RTX 2060; it stops after 10 idle "
                                                   "minutes."), (code, out))
            BM._reset_for_tests()          # colibri stopped: the claim goes with it
            check("colibri stopped: its claim is given back", CP.card_holder(G.U_2060) is None)
            st = SC.status()
            check("and the lane starts on the next look",
                  len(w.started) == 1 and st["lane"]["state"] == "running", st["lane"])
            check("the lane holds the card's claim while it runs",
                  CP.card_holder(G.U_2060) == "second_card")
            SC.request_change("long_context", False)
            check("the lane stopped: its claim is given back", CP.card_holder(G.U_2060) is None)
        # The race: colibri has taken the claim and is starting, but its state
        # is not yet readable. The claim alone keeps the lane off the card.
        with G.World(G.SMI["2080s_2060"]) as w:
            w.switches(master=True, long_context=True)
            BM._reset_for_tests()
            CP.claim_card(G.U_2060, "big_model")
            try:
                st = SC.status()
                check("the claim alone (colibri mid-start): the lane does not start",
                      not w.started and st["lane"]["state"] == "off"
                      and "big model" in st["lane"]["why"], st["lane"])
            finally:
                CP.release_card(G.U_2060, "big_model")
        with G.World(G.SMI["2080s_2060"]) as w:
            w.switches(master=True)
            seen = []
            with mock.patch.object(BM, "_cuda_setting", lambda: "on"):
                SC.request_change("long_context", True,
                                  gate=lambda a, d, p: seen.append(p) or Verdict(True))
            check("with [big_model] cuda = \"on\", the card says they never share it",
                  seen and "They never share it" in seen[0], seen)
    finally:
        BM._kill_tree = kill
        BM._reset_for_tests()


def t_browser_control_card_is_honest():
    # AP-9: the Browser control card said "Nothing leaves this PC", but the
    # feature drives web pages. It now has its own action and true words.
    with G.World(G.SMI["2080s_2060"]) as w:
        w.switches(master=True, long_context=True)
        seen = []
        gate = lambda a, d, p: seen.append((a, d, p)) or Verdict(True, "ask", "approved")
        code, out = SC.request_change("browser_control", True, gate=gate)
        check("Browser control's card is raised under its own action",
              code == 200 and seen and seen[0][0] == "second_card_browser_enable", seen[:1])
        a, d, text = seen[0]
        check("its card does not say 'Nothing leaves this PC', and says the pages are online",
              "Nothing leaves this PC" not in text and "reaches that website" in text
              and d["leaves_this_pc"] is True, text)
        check("and it is on", SC._read_switches()["features"]["browser_control"] is True)
        row = next(r for r in SC.status()["features"] if r["id"] == "browser_control")
        check("its 'what' says the pages are on the internet", "on the internet" in row["what"])
        seen.clear()
        SC.request_change("vision", True, gate=gate)
        check("the other switches keep second_card_enable and 'Nothing leaves this PC'",
              seen[0][0] == "second_card_enable" and "Nothing leaves this PC" in seen[0][2]
              and seen[0][1]["leaves_this_pc"] is False)
        SC.request_change("browser_control", False)
        tiers = {"second_card_enable": "ask", "second_card_browser_enable": "notify"}
        code, out = SC.request_change("browser_control", True, gate=gate,
                                      tier_of=lambda act: tiers[act])
        check("its own tier is the one checked: not 'ask' -> 503 naming that action",
              code == 503, out)
        check_tier_refusal(out, "second_card_browser_enable", "notify", "Browser control")
        # The master card, with Browser control left on, says so too.
        seen.clear()
        w.switches(master=False, long_context=True, browser_control=True)
        SC.request_change("master", True, gate=gate)
        check("the master card with Browser control left on does not say nothing leaves",
              "Nothing leaves this PC" not in seen[0][2] and "reaches that website" in seen[0][2]
              and seen[0][0] == "second_card_enable")


def t_combined_mode():
    # The third mode (2026-09-26): "One bigger model on both cards" - off by
    # default, ties up both cards, mutually exclusive with the five features.
    with G.World(G.SMI["2080s_2060"]) as w:
        seen = []
        gate = lambda a, d, p: seen.append((a, d, p)) or Verdict(True, "ask", "approved")
        code, out = SC.request_change("combined", True, gate=gate)
        check("combined ON: one card, action second_card_combined_enable",
              code == 200 and out["pending"] is True and len(seen) == 1
              and seen[0][0] == "second_card_combined_enable", (code, out, seen))
        a, d, text = seen[0]
        check("the card names both cards, the model, and warns about pace and being unmeasured",
              "RTX 2080 SUPER" in text and "RTX 2060" in text and "qwen3:14b" in text
              and "bigger, slower card" in text and "not measured yet" in text
              and d["leaves_this_pc"] is False, text)
        check("combined is on", SC._read_switches()["combined"] is True)
        st = SC.status()
        check("status shows it active and working",
              st["combined"]["active"] is True and st["combined"]["why"].startswith("Working"),
              st["combined"])
        check("the classic per-card lane is untouched", st["lane"]["state"] == "off")
        # Mutual exclusion, both directions.
        code, out = SC.request_change("long_context", True, gate=gate)
        check("a feature while combined is on: refused (409), combined off first",
              code == 409 and "Turn that off first" in out["error"], out)
        code, out = SC.request_change("master", True, gate=gate)
        check("master while combined is on: refused too, same reason",
              code == 409 and "Turn that off first" in out["error"], out)
        SC.request_change("combined", False)
        check("combined OFF is at once, and the combined Ollama stops",
              SC._read_switches()["combined"] is False and w.killed)
    with G.World(G.SMI["2080s_2060"]) as w:
        w.switches(master=True, long_context=True)
        code, out = SC.request_change("combined", True, gate=lambda *a: Verdict(True))
        check("combined while a feature is genuinely on: refused (409), no card",
              code == 409 and "both cards to itself" in out["error"], out)
    with G.World(G.SMI["one_card"]) as w:
        code, out = SC.request_change("combined", True, gate=lambda *a: None)
        check("combined with only one card: 503, says why",
              code == 503 and "needs two graphics cards" in out["error"], out)
    with G.World(G.SMI["2080s_2060"]) as w:
        code, out = SC.request_change("combined", True, gate=gate, spawn=lambda fn: None)
        code2, out2 = SC.request_change("combined", True, gate=gate, spawn=lambda fn: None)
        check("a second ON while its card waits: 409",
              code2 == 409 and "already waiting" in out2["error"])


def t_a_feature_card_approved_after_combined_turns_on_is_refused():
    # Bug audit 2026-09-27, finding #5: _decide (a feature's own approval,
    # not combined's) re-checked the main switch and this feature's own
    # "needs" list against state as it is NOW, not as it was when the card
    # went up - but never re-checked "combined". Approving "combined"
    # while a feature's card was still waiting used to leave BOTH switches
    # on, and _wanted/_combined_wanted then refuse each other in
    # _reconcile/_reconcile_combined, running neither - exactly the state
    # the 409 "Turn that off first" refusal exists to prevent.
    with G.World(G.SMI["2080s_2060"]):
        approve = lambda a, d, p: Verdict(True, "ask", "approved")
        SC.request_change("master", True, gate=approve)
        captured = []
        code, out = SC.request_change("long_context", True, gate=approve,
                                      spawn=captured.append)
        check("long_context's own card is raised and left waiting",
              code == 200 and out["pending"] is True and len(captured) == 1, out)
        code2, out2 = SC.request_change("combined", True, gate=approve)
        check("meanwhile, combined is asked for and approved for real",
              code2 == 200 and SC._read_switches()["combined"] is True, out2)
        captured[0]()   # long_context's own decision work, run now, on purpose
        check("long_context's card, decided AFTER combined came on, is refused",
              SC._read_switches()["features"].get("long_context") is not True,
              SC._read_switches())
        sw = SC._read_switches()
        check("never both on at once", not (sw["combined"] and sw["features"].get("long_context")),
              sw)


def t_combined_capable_arithmetic():
    A = {"role": "primary", "name": "Card A", "uuid": "GPU-aaaa0000-0000-0000-0000-000000000000",
         "total_mb": 8192, "compute_cap": 7.5}
    B = {"role": "second", "name": "Card B", "uuid": "GPU-bbbb0000-0000-0000-0000-000000000000",
         "total_mb": 10240, "compute_cap": 7.5}
    check("8 + 10 = 18 GiB: exactly the floor, capable",
          SC._combined_capable({"cards": [A, B]}) == (True, ""))
    ok, why = SC._combined_capable({"cards": [A, dict(B, total_mb=10176)]})
    check("one MiB under the floor: not capable, says why",
          ok is False and "not the 18 GB" in why, why)
    ok, why = SC._combined_capable({"cards": [dict(A, compute_cap=6.1), B]})
    check("the everyday card older than Turing: not capable, names it",
          ok is False and "the everyday card" in why and "older than Turing" in why, why)
    ok, why = SC._combined_capable({"cards": [A, dict(B, compute_cap=6.1)]})
    check("the second card older than Turing: not capable, names it",
          ok is False and "the second card" in why, why)
    check("only a primary row, no second: not capable, plain reason",
          SC._combined_capable({"cards": [A]}) == (False, "needs two graphics cards; only one "
                                                     "is here"))
    check("no card ids at all: the same plain reason",
          SC._combined_capable({"cards": []}) == (False, "needs two graphics cards; only one "
                                                    "is here"))


U_16 = "GPU-1a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d"


def _preset_plan(*, preset="fast", lane_card=None, long=("qwen3:8b", 16384, 6.50),
                 pictures=None):
    """One lane_plan() answer, in jarvis_hardware's own shape. `lane_card`
    None is the "main" case (the extra models sit beside chat in the everyday
    Ollama, so no second copy starts); a real card is a preset that runs them
    in their own lane on the other graphics card."""
    return {"preset": preset, "chat_card": types.SimpleNamespace(
                uuid=G.U_2080S, name="NVIDIA GeForce RTX 2080 SUPER", total_gib=8.0),
            "lane_card": lane_card, "long": long, "pictures": pictures,
            "pictures_mode": None, "fit_target": None, "why_none": {}}


def _two_cards():
    """The same two cards the neighbouring preset test builds, as _cards()
    answers them (an nvidia-smi answer is not what is under test here)."""
    return [CP.Device(index=0, name="NVIDIA GeForce RTX 2080 SUPER", total_mb=8192,
                      free_mb=6000, uuid=G.U_2080S, compute_cap=7.5, display_active=True),
            CP.Device(index=1, name="NVIDIA GeForce RTX 2060", total_mb=12288,
                      free_mb=12000, uuid=G.U_2060, compute_cap=7.5, display_active=False)]


def t_combined_is_refused_under_a_chosen_preset():
    """Bug audit 2026-10-05, BUG 1. _combined_capable() only ever checked the
    two card ROWS and the Turing/memory floors, so under a chosen hardware
    preset (det["_plan"] set by _detect_preset) it still answered capable: the
    "combined" switch - which IS "split one model across both cards" - could be
    turned on while the preset was running the extra models on ONE card. The
    two arrangements would then fight over the same cards.

    Both preset shapes are covered: the one that runs the extra models in
    their own lane on the other card (where the old code really did answer
    capable), and the "main" one that runs them beside chat in the everyday
    Ollama. The preset is the owner's own, more specific answer about how
    their cards are used, and it is already running, so it wins: the switch
    refuses. The preset's own path must be untouched."""
    lane_card = types.SimpleNamespace(uuid=G.U_2060, name="NVIDIA GeForce RTX 2060",
                                      total_gib=12.0)
    for label, plan, main in (
            ("a preset with its own lane card", _preset_plan(preset="features",
                                                             lane_card=lane_card,
                                                             long=("qwen3:8b", 32768, 7.69),
                                                             pictures=("qwen2.5vl:7b", 8192, 6.45)),
             False),
            ("a preset with no separate lane card",
             _preset_plan(pictures=("qwen2.5vl:7b", 8192, 6.45)), True)):
        with G.World(G.SMI["2080s_2060"]) as w:
            with mock.patch.object(SC, "_cards", return_value=_two_cards()), \
                 mock.patch.object(SC, "_preset_lanes", lambda p=plan: p):
                det = SC.detect(fresh=True)
                check(f"{label}: both cards are seen, and the preset is really chosen",
                      det.get("_plan") is not None and det.get("_main") is main
                      and len(det.get("cards") or []) == 2, det)
                ok, why = SC._combined_capable(det)
                check(f"{label}: two capable cards, and yet split is not capable - "
                      f"the preset wins", ok is False, (ok, why))
                check(f"{label}: it names the setup and says which way out",
                      '"Most features" setup' in why or '"Fastest answers" setup' in why,
                      why)
                check(f"{label}: and it is never the raw arithmetic message",
                      "needs two graphics cards" not in why
                      and "older than Turing" not in why and "together have" not in why, why)
                held = []
                code, out = SC.request_change("combined", True,
                                              gate=lambda *a: Verdict(True, "ask", "approved"),
                                              spawn=held.append)
                # A card was raised after all: run its own decision work now,
                # on purpose, so the wrong behaviour is reported instead of
                # leaving a card waiting and skewing every check after it.
                for fn in held:
                    fn()
                check(f"{label}: asking for it anyway is refused, and the sentence is "
                      f"the refusal",
                      code == 503 and "cannot be turned on" in out.get("error", "")
                      and "setup" in out["error"], (code, out))
                check(f"{label}: the refusal is one clean sentence, no doubled full stop",
                      ".." not in out.get("error", "") and out["error"].endswith("."),
                      out.get("error"))
                check(f"{label}: no approval card was raised for it",
                      not SC._PENDING, SC._PENDING)
                check(f"{label}: the switch is still off",
                      SC._read_switches()["combined"] is False)
                check(f"{label}: combined_lane() is None, so no turn is routed to both cards",
                      SC.combined_lane() is None)
                st = SC.status()
                check(f"{label}: status reports it honestly, in the preset's own words",
                      st["combined"]["capable"] is False
                      and "setup" in st["combined"]["capable_why"], st["combined"])
                check(f"{label}: nothing was started - no second copy of Ollama under "
                      f"a preset", not w.started, [p.args for p in w.started])
    # The preset path itself: the lanes still run, on the card the preset
    # picked, exactly as before.
    with G.World(G.SMI["2080s_2060"], installed=("qwen3:8b", "qwen2.5vl:7b")) as w:
        with mock.patch.object(SC, "_preset_lanes",
                               lambda: _preset_plan(pictures=("qwen2.5vl:7b", 8192, 6.45))):
            w.switches(master=True, master_card=G.U_2080S, vision=True)
            det = SC.detect(fresh=True)
            check("preset: the extra model is supported and ready",
                  SC._unsupported("vision", det) is None
                  and SC._feature_active("vision", SC._read_switches(), det) is True)
            lane = SC.lane_for("vision")
            check("preset: vision still routes to the everyday Ollama's own address",
                  lane is not None and lane.url == SC._main_ollama_url()
                  and lane.model == "qwen2.5vl:7b", repr(lane))
            check("preset: and no separate Ollama was started for it",
                  not w.started, [p.args for p in w.started])


def t_combined_lane_env_and_lane_for():
    env = SC.lane_env((G.U_2080S, G.U_2060), port=11435, num_ctx=32768, base={}, spread=True)
    check("lane_env joins multiple ids and sets OLLAMA_SCHED_SPREAD=1 when asked",
          env["CUDA_VISIBLE_DEVICES"] == f"{G.U_2080S},{G.U_2060}"
          and env["OLLAMA_SCHED_SPREAD"] == "1", env)
    env2 = SC.lane_env((G.U_2080S, G.U_2060), port=11435, num_ctx=32768, base={})
    check("without spread, OLLAMA_SCHED_SPREAD is not set", "OLLAMA_SCHED_SPREAD" not in env2)
    check("a single id still works exactly as before (str, not a tuple)",
          SC.lane_env(G.U_2060, port=11435, num_ctx=1, base={})["CUDA_VISIBLE_DEVICES"]
          == G.U_2060)
    for bad in ((G.U_2080S, "not-an-id"), ()):
        try:
            SC.lane_env(bad, port=11435, num_ctx=1, base={})
            check(f"lane_env refuses {bad!r}", False)
        except ValueError:
            check(f"lane_env refuses {bad!r}", True)
    with G.World(G.SMI["2080s_2060"]) as w:
        w.switches(combined=True)
        lane = SC.combined_lane()
        check("combined_lane(): the loopback lane, the model, 32K",
              lane is not None and lane.url == "http://127.0.0.1:11435"
              and lane.model == "qwen3:14b" and lane.num_ctx == 32768, repr(lane))
        check("the combined Ollama sees both cards, by id, comma-joined",
              w.started and w.started[0].kwargs["env"]["CUDA_VISIBLE_DEVICES"]
              == f"{G.U_2080S},{G.U_2060}", w.started[0].kwargs["env"] if w.started else None)
    with G.World(G.SMI["2080s_2060"]) as w:
        check("combined off (the default): combined_lane() is None", SC.combined_lane() is None)
        check("and nothing started", not w.started)
    with G.World(G.SMI["2080s_2060"]) as w:
        w.switches(master=True, long_context=True)
        check("a feature genuinely on: combined_lane() is None even if combined were on",
              SC.combined_lane() is None)
    with G.World(G.SMI["one_card"]) as w:
        w.switches(combined=True)
        check("only one card: combined_lane() is None, never raises", SC.combined_lane() is None)


def t_last_card():
    # AP-6: _LAST was written and never read. status()["last"] says how the
    # most recent card ended, so the apps can say what really happened.
    with G.World(G.SMI["2080s_2060"]) as w:
        check("no card has ended yet: last is null", SC.status()["last"] is None)
        SC.request_change("master", True, gate=lambda *a: Verdict(True, "ask", "approved"))
        last = SC.status()["last"]
        check("approved: enabled, with the switch and a sentence",
              set(last) == {"feature", "outcome", "why", "at"} and last["feature"] == "master"
              and last["outcome"] == "enabled" and last["why"] == "The second graphics card "
              "was turned on." and isinstance(last["at"], int), last)
        for v, want, words in ((Verdict(False, "ask", "denied"), "denied", "You said no"),
                               (Verdict(False, "ask", "timed_out"), "timed_out",
                                "Nobody answered the card in time")):
            SC.request_change("vision", True, gate=lambda *a, v=v: v)
            last = SC.status()["last"]
            check(f"{want}: said as {want}, in words",
                  last["feature"] == "vision" and last["outcome"] == want and words in last["why"],
                  last)
        # A gate that answered WITHOUT asking anybody (tier "auto": its own
        # verdict is not a person's yes). 2026-10-10: what the owner reads is
        # plain words with the next step in them, and the tier - the words this
        # module used to show, `"the gate answered at tier 'auto', which is not
        # a person saying yes"` - is kept in `last["gate"]`, which no app shows
        # (the desktop reads `why`: settings.js cardLast/cardEndedWords). This
        # check fails on the old wording, which put the tier in `why`.
        SC.request_change("vision", True, gate=lambda *a: Verdict(True, "auto", "auto"))
        last = SC.status()["last"]
        check("nobody asked: the owner reads plain words, with no tier in them",
              "tier" not in last["why"] and "not a person saying yes" not in last["why"]
              and "Ask again from Jarvis on your PC" in last["why"], last)
        check("... and it says what happened: nothing changed",
              "nothing changed" in last["why"], last)
        check("... while the diagnosis keeps the tier and the old sentence, for a bug report",
              last.get("gate", "").startswith(
                  "the gate answered at tier 'auto', which is not a person saying yes")
              and "auto" in last["gate"], last)
        held = []
        SC.request_change("vision", True, gate=lambda *a: Verdict(True, "ask", "approved"),
                          spawn=held.append)
        SC.request_change("vision", False)
        held[0]()
        last = SC.status()["last"]
        check("withdrawn: said as withdrawn", last["outcome"] == "withdrawn"
              and "while its card was waiting" in last["why"], last)


def t_standby_frees_the_second_card():
    # Standby promised to free "the graphics card" and freed only the main
    # one. And a stopped lane has to STAY stopped: both apps poll
    # GET /api/second-card, which reconciles - without the asleep flag the
    # next poll started it again.
    import jarvis_power as PW
    try:
        with G.World(G.SMI["2080s_2060"]) as w:
            w.switches(master=True, long_context=True, learning=True)
            SC.status()
            p = w.started[0]
            PW.set_mode("standby", why="test")
            out = SC.sleep()
            check("sleep: the second Ollama is stopped, and it says so",
                  out["stopped"] and w.killed == [p] and SC._LANE.state == "off"
                  and "second graphics card" in out["sentence"], (out, SC._LANE.state))
            for _ in range(3):
                st = SC.status()
            check("the apps' polling does not start it again while asleep",
                  len(w.started) == 1 and st["lane"]["state"] == "off"
                  and "asleep" in st["lane"]["why"], st["lane"])
            check("background learning does not wake it",
                  SC.lane_for("learning") is None and len(w.started) == 1)
            SC.lane_for("long_context")
            check("the owner using a feature wakes it, on demand",
                  len(w.started) == 2 and not SC.asleep())
        with G.World(G.SMI["2080s_2060"]) as w:
            w.switches(master=True, long_context=True)
            PW.set_mode("standby", why="test")
            out = SC.sleep()
            check("nothing running: stopped is False, and nothing is said",
                  out == {"stopped": False, "sentence": ""}, out)
            SC.status()
            check("still asleep while Jarvis is on standby", not w.started)
            PW.set_mode("active", why="test")
            SC.status()
            check("Jarvis leaving standby wakes it by itself",
                  len(w.started) == 1 and not SC.asleep())
        with G.World(G.SMI["2080s_2060"]) as w:
            w.switches(master=True, long_context=True)
            PW.set_mode("active", why="test")
            SC.sleep()
            SC.status()
            check("sleep() while Jarvis is not on standby does not stick",
                  len(w.started) == 1 and not SC.asleep())
    finally:
        PW.set_mode("active", why="test")
        SC.wake()


def t_lane_for_is_none_when_not_ready():
    def ready(**kw):
        return G.World(G.SMI["2080s_2060"], **kw)
    with ready() as w:
        check("everything off (the default): None", SC.lane_for("long_context") is None)
        check("and nothing started, nothing asked", not w.started and not w.http)
    with ready() as w:
        w.switches(master=False, long_context=True)
        check("feature on, main switch off: None", SC.lane_for("long_context") is None)
    with ready() as w:
        w.switches(master=True)
        check("main switch on, feature off: None", SC.lane_for("long_context") is None)
    with ready() as w:
        w.switches(master=True, browser_control=True)
        check("browser_control without long_context: None", SC.lane_for("browser_control") is None)
    with G.World(G.SMI["one_card"]) as w:
        w.switches(master=True, long_context=True)
        check("no capable card: None", SC.lane_for("long_context") is None and not w.started)
    with ready(spawn_now=False) as w:
        w.switches(master=True, long_context=True)
        check("still starting: None", SC.lane_for("long_context") is None
              and SC._LANE.state == "starting")
    with ready(lane_answers=False) as w:
        w.switches(master=True, long_context=True)
        check("never answered: None, and failed", SC.lane_for("long_context") is None
              and SC._LANE.state == "failed")
    with ready(installed=("qwen3:14b",)) as w:
        w.switches(master=True, long_context=True)
        check("model not installed: None", SC.lane_for("long_context") is None)
        st = SC.status()
        check("and status says how to install it",
              st["features"][0]["model_installed"] is False
              and "ollama pull qwen3:8b" in st["features"][0]["why"])
    with ready(tags_answer=False) as w:
        w.switches(master=True, long_context=True)
        check("cannot ask whether it is installed: None", SC.lane_for("long_context") is None)
    with ready() as w:
        w.switches(master=True, long_context=True)
        check("an unknown feature: None", SC.lane_for("everything") is None)
        with mock.patch.object(SC, "detect", side_effect=RuntimeError("boom")):
            check("never raises", SC.lane_for("long_context") is None)


def t_status_shape_and_no_secrets():
    with G.World(G.SMI["2080s_2060"], windows=True) as w:
        os.environ["HUD_TOKEN_TEST_PROBE"] = "s3cr3t-token-value"
        try:
            st = SC.status()
        finally:
            os.environ.pop("HUD_TOKEN_TEST_PROBE", None)
    check("status() has exactly the contract's keys",
          set(st) == {"detected", "enabled", "active", "pending", "lane", "main_ollama_pinned",
                      "pin_note", "pin_command", "features", "last", "picture_text",
                      "combined", "third", "suggest", "chat_card", "mode"}, sorted(st))
    check("mode has exactly its keys",
          set(st["mode"]) == {"mode", "name", "chosen", "detail", "title", "note", "preset",
                              "conflict", "conflict_why", "options"}, sorted(st["mode"]))
    check("mode offers exactly the two ways, in the order the choice is explained",
          [o["id"] for o in st["mode"]["options"]] == [SC.MODE_SPLIT, SC.MODE_CONCURRENT])
    check("each mode option has exactly its keys",
          all(set(o) == {"id", "name", "detail", "selected", "available", "blocked", "hint",
                         "pending"} for o in st["mode"]["options"]),
          st["mode"]["options"])
    check("suggest has exactly its keys, both signals on by default",
          set(st["suggest"]) == {"available", "title", "detail", "signals"}
          and all(s["enabled"] is True for s in st["suggest"]["signals"])
          and {s["id"] for s in st["suggest"]["signals"]} == {"struggle", "correction"},
          st["suggest"])
    check("combined has exactly its keys",
          set(st["combined"]) == {"id", "name", "what", "enabled", "capable", "capable_why",
                                  "conflict", "active", "available", "model", "context",
                                  "memory_gib", "why"}, sorted(st["combined"]))
    check("detected has exactly its keys",
          set(st["detected"]) == {"capable", "why", "primary", "second", "cards"})
    check("each feature row has exactly its keys",
          all(set(f) == {"id", "name", "what", "enabled", "active", "available", "needs", "model",
                         "model_installed", "memory_gib", "why", "model_free"} for f in st["features"]))
    check("model_free is true for referee (loads no model) and false for every other row",
          all(f["model_free"] is (f["id"] == "referee") for f in st["features"]),
          [(f["id"], f["model_free"]) for f in st["features"]])
    check("the seven feature ids, in order (study and referee since 2026-09-30)",
          [f["id"] for f in st["features"]] == ["long_context", "vision", "learning",
                                                 "browser_control", "wiki", "study", "referee"])
    text = json.dumps(st)
    # "token" as a credential, not the word "tokens" inside the owner's own
    # measurement text (docs/MEASURED-2026-10-05-owner-pc.md says "4,096
    # tokens of conversation", which is quoted here). Narrowed 2026-10-05;
    # the secret probe below is unchanged, so a real leak still fails.
    check("no token or key in it",
          "s3cr3t" not in text
          and not re.search(r"x-jarvis-token|jarvis[_-]?token|\"token\"|\btoken\s*[:=]", text, re.I))
    check("pin_command is ONE line, 5.1-safe (no ?? and no newline)",
          "\n" not in st["pin_command"] and "??" not in st["pin_command"]
          and G.U_2080S in st["pin_command"] and "'User'" in st["pin_command"])
    check("pin_command also switches the everyday Ollama's Vulkan route off",
          "[Environment]::SetEnvironmentVariable('OLLAMA_VULKAN', '0', 'User');"
          in st["pin_command"], st["pin_command"])
    check("a card id that is not one gets no command", SC.pin_command("GPU-1'; Remove-Item x") is None)


def t_main_ollama_pin():
    apps = f"4242, ollama_llama_server.exe, {G.U_2060}, 5200\n"
    with G.World(G.SMI["2080s_2060"], windows=True, apps=apps, user_env=G.U_2080S):
        st = SC.status()
    check("the everyday Ollama seen on a card other than the settings' own: false, and the "
          "note names both cards",
          st["main_ollama_pinned"] is False
          and G.U_2080S[:30] in st["pin_note"]
          and "the model was read on the NVIDIA GeForce RTX 2060" in st["pin_note"],
          st["pin_note"])
    with G.World(G.SMI["2080s_2060"], windows=True, user_env=G.U_2080S):
        st = SC.status()
    check("pinned to the main card in the user settings: true", st["main_ollama_pinned"] is True)
    with G.World(G.SMI["2080s_2060"], windows=True,
                 user_env={"CUDA_VISIBLE_DEVICES": G.U_2080S}):
        st = SC.status()
    check("pinned by the OLDER one-setting command (Vulkan still on): false, and says why",
          st["main_ollama_pinned"] is False and "Vulkan" in st["pin_note"], st["pin_note"])
    with G.World(G.SMI["2080s_2060"], windows=True,
                 user_env={"CUDA_VISIBLE_DEVICES": G.U_2080S, "OLLAMA_VULKAN": "1"}):
        st = SC.status()
    check("Vulkan switched ON by hand: false", st["main_ollama_pinned"] is False)
    with G.World(G.SMI["2080s_2060"], windows=True,
                 user_env={"CUDA_VISIBLE_DEVICES": G.U_2080S, "OLLAMA_VULKAN": "0"}):
        st = SC.status()
    check("both settings: true", st["main_ollama_pinned"] is True, st["pin_note"])
    with G.World(G.SMI["2080s_2060"], windows=True, user_env=G.U_2060):
        st = SC.status()
    check("pinned to the wrong card: false", st["main_ollama_pinned"] is False)
    with G.World(G.SMI["2080s_2060"], windows=True, user_env=None):
        st = SC.status()
    check("not pinned on Windows: false", st["main_ollama_pinned"] is False)
    with G.World(G.SMI["2080s_2060"], windows=False, user_env=None):
        st = SC.status()
    check("cannot tell: null, with a sentence",
          st["main_ollama_pinned"] is None and st["pin_note"])
    # Our own runner on the second card is not the everyday Ollama.
    with G.World(G.SMI["2080s_2060"], windows=True, user_env=G.U_2080S) as w:
        w.switches(master=True, long_context=True)
        SC.status()
        w.apps = f"{w.started[0].pid}, ollama.exe, {G.U_2060}, 9000\n"
        with mock.patch.object(SC, "_tree", lambda pid: {pid}):
            st = SC.status()
    check("our own second Ollama on the second card does not count against the pin",
          st["main_ollama_pinned"] is True, st["pin_note"])
    # Bug audit 2026-09-27, backend finding #7: the combined lane's own
    # Ollama runs on the second card BY DESIGN, and used to be mistaken for
    # the everyday one crowding it.
    with G.World(G.SMI["2080s_2060"], windows=True, user_env=G.U_2080S) as w:
        w.switches(combined=True)
        SC.combined_lane()
        w.apps = f"{w.started[0].pid}, ollama.exe, {G.U_2060}, 9000\n"
        with mock.patch.object(SC, "_tree", lambda pid: {pid}):
            st = SC.status()
    check("the combined lane's own Ollama on the second card does not count "
          "against the pin either",
          st["main_ollama_pinned"] is True, st["pin_note"])


# --------------------- which card everyday chat runs on (2026-10-05) -------

#: Every way this project's own words say "Jarvis cannot say which card is
#: faster". The check below removes these DISCLAIMERS and then looks for a
#: real speed claim - so a card that honestly says it has no measurement
#: passes, and one that says "the 2080 Super is faster" fails.
NO_SPEED_DISCLAIMERS = (
    "does not claim one card is faster than the other",
    "cannot say which card is faster",
    "cannot say which is faster",
    "no speed number for these cards has been measured on this pc",
)


def _claims_speed(text: str) -> bool:
    """Does this text claim a card is faster, or quote a speed number?"""
    low = text.lower()
    for phrase in NO_SPEED_DISCLAIMERS:
        low = low.replace(phrase, "")
    return any(w in low for w in ("is faster", "faster than", "fastest", "gb/s",
                                 "tokens per second", "tok/s"))


def t_the_chat_card_setting():
    """The owner's decision of 2026-10-05: leave it to Ollama by default, pin
    one card on request (ONE approval card), and report where the model
    really is rather than assuming a card.

    What this proves: the default is no pin and no claim; the analysis is
    built only from what the machine reports; the suggestion is labelled a
    suggestion and makes no speed claim; pinning raises exactly one card and
    changes nothing until a person says yes; and going back is immediate."""
    with G.World(G.SMI["2080s_2060"], windows=True) as w:
        st = SC.status()
    cc = st["chat_card"]
    check("as shipped: nothing is pinned, and it says the choice is Ollama's",
          cc["chosen"] is None and cc["chosen_name"] is None
          and "Ollama's own choice" in cc["leave_words"])
    check("the analysis is one entry per card, each with its own facts",
          [c["name"] for c in cc["cards"]] == ["NVIDIA GeForce RTX 2080 SUPER",
                                               "NVIDIA GeForce RTX 2060"]
          and all(c["facts"] for c in cc["cards"]))
    check("the facts are the machine's own: memory, compute capability, the "
          "monitor and free memory, in those words",
          "8,192 MiB total (8 GB)" in " ".join(cc["cards"][0]["facts"])
          and "Compute capability 7.5" in " ".join(cc["cards"][0]["facts"])
          and "A monitor is plugged into this card" in " ".join(cc["cards"][0]["facts"])
          and "No monitor is plugged into this card" in " ".join(cc["cards"][1]["facts"]))
    check("the measured lines are quoted for the card the owner measured, and "
          "read from the store, not worked out",
          any("Measured on 2026-10-05" in m for m in cc["cards"][1]["measured"])
          and any("Measured on 2026-10-05" in m for m in cc["cards"][0]["measured"]))
    check("the measured model line says 37/37 layers, 4,096 tokens and 5.6 GB",
          any("37/37" in m and "4,096 tokens" in m and "5.6 GB" in m
              for m in cc["cards"][1]["measured"]))
    check("nothing measured means nothing said: a card with different memory "
          "gets no measured line",
          SC._measured_lines("NVIDIA GeForce RTX 2060", 6144) == []
          and SC._measured_lines("Some Other Card", 12288) == [])
    check("no speed claim anywhere in the analysis or the suggestion",
          not _claims_speed(json.dumps(cc)))
    check("the suggestion is labelled as Jarvis's own and names the roomy card",
          cc["suggestion"]["words"].startswith("Jarvis's suggestion:")
          and "RTX 2060" in cc["suggestion"]["words"]
          and "cannot say which card is faster" in cc["suggestion"]["words"])

    # Where the model is: read from nvidia-smi's own process list.
    with G.World(G.SMI["2080s_2060"], windows=True,
                 apps=f"4242, ollama_llama_server.exe, {G.U_2060}, 5200\n") as w:
        st = SC.status()
    seen = st["chat_card"]["where"]
    check("with nothing pinned, the model is reported on the card nvidia-smi "
          "names, not on the monitor card",
          seen["pinned"] is None and (seen["card"] or {}).get("uuid") == G.U_2060
          and "RTX 2060" in seen["words"], seen)
    check("... and nothing claims the monitor card is running chat",
          next(c for c in st["detected"]["cards"] if c["uuid"] == G.U_2080S)["role"] == "second"
          and "everyday chat runs here" not in next(
              c for c in st["detected"]["cards"] if c["uuid"] == G.U_2080S)["why"])
    check("... and the report is where the reading is: the model, its card "
          "and that Jarvis did not pin it",
          "RTX 2060" in seen["words"] and "did not pin" in seen["words"], seen)
    check("... and the PLANNED card is the card the model was read on, not the "
          "monitor card: the everyday card moving to the other card",
          st["detected"]["primary"]["uuid"] == G.U_2060
          and (st["detected"]["second"] or {}).get("uuid") == G.U_2080S,
          (st["detected"]["primary"], st["detected"].get("second")))
    check("... and the row that WAS the planning card says the model is on the "
          "other card, not that chat runs there",
          "the second-card features would run here" in next(
              c for c in st["detected"]["cards"] if c["uuid"] == G.U_2080S)["why"])
    with G.World(G.SMI["2080s_2060"], windows=True) as w:
        st = SC.status()
    check("nothing loaded and nothing pinned: Jarvis says it cannot tell, "
          "rather than naming a card",
          st["chat_card"]["where"]["card"] is None
          and "Nothing is loaded right now" in st["chat_card"]["where"]["words"])
    with G.World(G.SMI["2080s_2060"], windows=True,
                 apps=f"4242, some_other_program.exe, {G.U_2060}, 5200\n"):
        st = SC.status()
    check("a program that is not a model is never read as the model",
          st["chat_card"]["where"]["card"] is None)

    # A pinned card is remembered, and the model is checked against it.
    with G.World(G.SMI["2080s_2060"], windows=True,
                 user_env={"CUDA_VISIBLE_DEVICES": G.U_2060, "OLLAMA_VULKAN": "0"}) as w:
        w.pin(G.U_2060)
        st = SC.status()
    cc = st["chat_card"]
    check("a pinned card is reported as the owner's own choice",
          cc["chosen"] == G.U_2060 and cc["chosen_name"] == "NVIDIA GeForce RTX 2060"
          and cc["problem"] == "")
    check("a pinned card with the model on it says exactly that",
          cc["where"]["pinned"] == G.U_2060 and "you pinned" not in cc["where"]["words"]
          and "Jarvis cannot see the model" in cc["where"]["words"], cc["where"]["words"])
    with G.World(G.SMI["2080s_2060"], windows=True, user_env=None) as w:
        w.pin(G.U_2060)
        st = SC.status()
    check("a pin Ollama does not have yet is said plainly, never reported as done",
          "does not have this pin yet" in st["chat_card"]["problem"])
    with G.World(G.SMI["2080s_2060"], windows=True,
                 user_env={"CUDA_VISIBLE_DEVICES": G.U_2060, "OLLAMA_VULKAN": "1"}) as w:
        w.pin(G.U_2060)
        st = SC.status()
    check("a pin with Vulkan still on is said plainly too",
          "Vulkan" in st["chat_card"]["problem"])
    with G.World(G.SMI["2080s_2060"], windows=True) as w:
        w.pin("not-an-id")
        st = SC.status()
    check("a broken pin file reads as no pin (the default), never as a guess",
          st["chat_card"]["chosen"] is None)
    with G.World(G.SMI["2080s_2060"], windows=True,
                 apps=f"4242, ollama_llama_server.exe, {G.U_2060}, 5200\n") as w:
        w.pin(G.U_2060)
        st = SC.status()
    check("a pinned card with the model really on it says so",
          "the model really is on it now" in st["chat_card"]["where"]["words"],
          st["chat_card"]["where"]["words"])


def t_the_chat_card_pin_asks_first():
    """ON is ONE card (chat_card_pin, tier "ask") and changes nothing until a
    person says yes; OFF is immediate. Nothing is written to the registry
    before the yes."""
    def gate_yes(action, detail, prompt):
        return types.SimpleNamespace(allowed=True, outcome="approved", tier="ask", action=action,
                                     prompt=prompt)

    def gate_no(action, detail, prompt):
        return types.SimpleNamespace(allowed=False, outcome="denied", tier="ask", action=action)

    with G.World(G.SMI["2080s_2060"], windows=True) as w:
        seen = {}

        def gate(action, detail, prompt):
            seen["action"] = action
            seen["text"] = prompt
            return types.SimpleNamespace(allowed=True, outcome="approved", tier="ask",
                                         action=action, prompt=prompt)
        code, out = SC.handle_pin({"action": "pin", "card": G.U_2060}, gate=gate,
                                  tier_of=lambda a: "ask", spawn=lambda fn: fn())
        st = SC.status()
    check("pinning by id: one card, action chat_card_pin, and it really applied",
          code == 200 and seen["action"] == SC.PIN_ACTION
          and st["chat_card"]["chosen"] == G.U_2060, out)
    check("exactly the two settings were set, to the card's id and Vulkan 0",
          w.user_env_writes == [("CUDA_VISIBLE_DEVICES", G.U_2060), ("OLLAMA_VULKAN", "0")],
          w.user_env_writes)
    check("the card names the exact settings and the exact line",
          "CUDA_VISIBLE_DEVICES" in seen["text"] and "OLLAMA_VULKAN" in seen["text"]
          and "SetEnvironmentVariable" in seen["text"], seen["text"])
    check("the card lists the measured facts behind the choice",
          "Measured on 2026-10-05" in seen["text"] and "37/37" in seen["text"], seen["text"])
    check("the card claims no speed", not _claims_speed(seen["text"]), seen["text"])
    check("the card says Ollama must be restarted",
          "Ollama reads these settings only when it starts" in seen["text"]
          and "start it again" in seen["text"], seen["text"])

    # A no changes nothing at all.
    with G.World(G.SMI["2080s_2060"], windows=True) as w:
        code, out = SC.handle_pin({"action": "pin", "card": G.U_2060}, gate=gate_no,
                                  tier_of=lambda a: "ask", spawn=lambda fn: fn())
        st = SC.status()
    check("a denied pin: chosen stays null and no setting is written",
          st["chat_card"]["chosen"] is None and w.user_env_writes == [], (out, w.user_env_writes))

    # A second request while the first card waits is refused.
    with G.World(G.SMI["2080s_2060"], windows=True):
        SC.handle_pin({"action": "pin", "card": G.U_2060},
                      gate=lambda a, d, p: None, tier_of=lambda a: "ask", spawn=lambda fn: None)
        code, out = SC.handle_pin({"action": "pin", "card": G.U_2060},
                                  tier_of=lambda a: "ask", spawn=lambda fn: None)
    check("a second pin while its card waits: 409 with a sentence",
          code == 409 and "already waiting" in out["error"], out)

    # Every refusal that must not raise a card.
    with G.World(G.SMI["2080s_2060"], windows=True):
        code, out = SC.handle_pin({"action": "pin", "card": "GPU-nope-0000"},
                                  tier_of=lambda a: "ask", spawn=lambda fn: None)
        check("a card that is not here: 400, naming nvidia-smi -L",
              code == 400 and "nvidia-smi -L" in out["error"], out)
        code, out = SC.handle_pin({"action": "sideways"}, tier_of=lambda a: "ask")
        check("an unknown action: 400 with the two shapes", code == 400, out)
        code, out = SC.handle_pin({"action": "pin", "card": G.U_2060},
                                  tier_of=lambda a: "auto", spawn=lambda fn: None)
        check("a tier that is not ask: 503, before any card is raised", code == 503, out)
        check_tier_refusal(out, "chat_card_pin", "auto", "pinning everyday chat")
    with G.World("garbage only\n"):
        code, out = SC.handle_pin({"action": "pin", "card": "0"}, tier_of=lambda a: "ask")
        check("no card at all: 503, nothing to pin", code == 503, out)

    # Going back is immediate, with no card at all.
    with G.World(G.SMI["2080s_2060"], windows=True,
                 user_env={"CUDA_VISIBLE_DEVICES": G.U_2060, "OLLAMA_VULKAN": "0"}) as w:
        w.pin(G.U_2060)
        code, out = SC.handle_pin({"action": "leave"})
        st = SC.status()
    check("leaving it to Ollama: 200, immediate, no card, both settings removed",
          code == 200 and out["chosen"] is None and st["chat_card"]["chosen"] is None
          and w.user_env_writes == [("CUDA_VISIBLE_DEVICES", None), ("OLLAMA_VULKAN", None)],
          (out, w.user_env_writes))
    check("... and it says the choice is Ollama's again",
          "leaves the choice to Ollama" in out["words"], out)

    # The route reaches it.
    with G.World(G.SMI["2080s_2060"], windows=True) as w:
        code, out = SC.handle_post({"feature": "chat_card", "action": "leave"})
    check("POST /api/second-card reaches it: feature chat_card",
          code == 200 and out["chosen"] is None, out)


def t_planning_uses_the_card_the_model_is_on():
    """The owner's decision, 2026-10-06 (option B: "true to its reporting").

    THE INCONSISTENCY THIS CLOSES. `where_chat_runs` reports where the model
    really is; the PLANNING rule (`_primary`) used to skip that reading and
    fall back to the card a monitor is plugged into. On this PC those are two
    different cards (the 12 GB 2060 holds the model, the 8 GB 2080 SUPER runs
    the desktop), so Jarvis could say "Ollama has the model on the 2060" in
    one breath and plan around "the main card is busy with chat" in another.

    What this proves, each with the real `_primary` (nothing stubbed over it -
    that stub is what let the two drift apart unnoticed):

      - an observed card is PLANNED around (`primary`), and the monitor card
        becomes the card the second-card features would run on;
      - when Jarvis cannot tell, the monitor-card rule still applies, it is
        still the planning card, and the words say ASSUMES rather than
        reporting it as something read;
      - when nothing observes anything, the old rule is exactly what it was.

    Every case below is the OBSERVED reading only - no speed is claimed
    anywhere in it, the same standard the fixture check applies."""
    load = f"4242, ollama_llama_server.exe, {G.U_2060}, 5200\n"

    # 1. The model is observed on the card with NO monitor. Planning follows
    #    the reading, not the monitor rule.
    with G.World(G.SMI["2080s_2060"], windows=True, apps=load) as w:
        det = SC.detect(fresh=True)
        st = SC.status()
    check("observed: the card the model is on is the card Jarvis plans around",
          (det["primary"] or {}).get("uuid") == G.U_2060
          and (det["second"] or {}).get("uuid") == G.U_2080S,
          (det.get("primary"), det.get("second")))
    check("observed: the monitor card is now the card the extra features would use",
          next(c for c in det["cards"] if c["uuid"] == G.U_2080S)["role"] == "second"
          and "the second-card features would run here" in next(
              c for c in det["cards"] if c["uuid"] == G.U_2080S)["why"])
    check("observed: the primary row says it was READ, and from where",
          "read this card from Ollama and nvidia-smi" in next(
              c for c in det["cards"] if c["uuid"] == G.U_2060)["why"],
          next(c for c in det["cards"] if c["uuid"] == G.U_2060)["why"])
    check("observed: no assumption is claimed anywhere, and no speed either",
          "ASSUMES" not in " ".join(c["why"] for c in det["cards"])
          and not _claims_speed(json.dumps(
              {"cards": det["cards"], "primary": det["primary"],
               "second": det["second"], "why": det["why"]})))
    check("observed: the plan and the report name the same card",
          st["chat_card"]["where"]["card"]["uuid"] == st["detected"]["primary"]["uuid"])

    # 2. A model is LOADED (Ollama says so) but nvidia-smi does not name the
    #    program using a card, which some Windows drivers do not
    #    (docs/MEASURE-CARDS.md section 2). `where_chat_runs` says it cannot
    #    tell; planning must fall back AND say it is assuming.
    loaded = {"name": "qwen3:8b", "size": 7_000_000_000, "size_vram": 6_000_000_000,
              "context_length": 4096}
    with G.World(G.SMI["2080s_2060"], windows=True, ps=[loaded]) as w:
        det = SC.detect(fresh=True)
        seen = SC.where_chat_runs({"cards": det["cards"]})
    check("cannot tell: a model IS loaded, and the reading still names no card",
          seen["model_loaded"] is True and seen["card"] is None
          and "cannot say which card it is on" in seen["words"], seen)
    check("cannot tell: the fallback rule still picks one card to plan around",
          (det["primary"] or {}).get("uuid") == G.U_2080S
          and (det["second"] or {}).get("uuid") == G.U_2060,
          (det.get("primary"), det.get("second")))
    why = next(c for c in det["cards"] if c["uuid"] == G.U_2080S)["why"]
    check("cannot tell: the plan says plainly that it is ASSUMING",
          why.startswith("Jarvis ASSUMES everyday chat is here")
          and "you have not pinned a card" in why
          and "not something it read" in why, why)
    check("cannot tell: it never claims the model was seen on that card",
          "everyday chat runs here now" not in why
          and "read this card from Ollama" not in why, why)
    check("cannot tell: the monitor rule is exactly what chose it",
          "a monitor is plugged into it" in why, why)
    check("cannot tell: no speed claim in the assuming words either",
          not _claims_speed(why))

    # 3. With nothing else to go on the old rule is unchanged: the monitor
    #    card, still the planning card, still named as the monitor rule.
    with G.World(G.SMI["2060_first"], windows=True) as w:
        det = SC.detect(fresh=True)
    check("nothing known: the monitor card is still the planning card",
          (det["primary"] or {}).get("uuid") == G.U_2080S,
          det.get("primary"))
    check("nothing known: and the reason still names the monitor rule",
          "a monitor is plugged into it" in next(
              c for c in det["cards"] if c["uuid"] == G.U_2080S)["why"])

    # 4. No monitor seen anywhere: nvidia-smi's first card, as before.
    nodisp = f"0, {G.U_2080S}, NVIDIA GeForce RTX 2080 SUPER, 8192, 6120, 7.5, Disabled, 00000000:0a:00.0\n" \
             f"1, {G.U_2060}, NVIDIA GeForce RTX 2060, 12288, 12030, 7.5, Disabled, 00000000:0b:00.0\n"
    with G.World(nodisp, windows=True) as w:
        det = SC.detect(fresh=True)
    check("no monitor seen: still nvidia-smi's first card",
          (det["primary"] or {}).get("uuid") == G.U_2080S
          and "first card" in next(
              c for c in det["cards"] if c["uuid"] == G.U_2080S)["why"],
          next(c for c in det["cards"] if c["uuid"] == G.U_2080S)["why"])

    # 5. A card the owner pinned is HIS choice, never described as a reading,
    #    even when the model is observed on the other card.
    with G.World(G.SMI["2080s_2060"], windows=True, apps=load) as w:
        w.pin(G.U_2080S)
        det = SC.detect(fresh=True)
    check("pinned: the pin wins over the reading, and is called the pin",
          (det["primary"] or {}).get("uuid") == G.U_2080S
          and "you pinned this card" in next(
              c for c in det["cards"] if c["uuid"] == G.U_2080S)["why"])
    check("pinned: the card the model is really on is not silently called the plan",
          "read this card from Ollama and nvidia-smi" not in next(
              c for c in det["cards"] if c["uuid"] == G.U_2060)["why"],
          next(c for c in det["cards"] if c["uuid"] == G.U_2060)["why"])

    # 6. Nothing overrides `[compute] primary_gpu`, and it is never a reading.
    with G.World(G.SMI["2080s_2060"], windows=True, apps=load) as w:
        with mock.patch.object(CP, "_cfg",
                               lambda k, d=None: G.U_2080S if k == "primary_gpu" else d):
            det = SC.detect(fresh=True)
    check("primary_gpu set: his own override still decides, and is named as the setting",
          (det["primary"] or {}).get("uuid") == G.U_2080S
          and "primary_gpu" in next(
              c for c in det["cards"] if c["uuid"] == G.U_2080S)["why"],
          next(c for c in det["cards"] if c["uuid"] == G.U_2080S)["why"])

    # 7. He pinned a card that is not in the PC any more, and nothing is
    #    observed: that is an assumption too, and it is said as one.
    with G.World(G.SMI["2080s_2060"], windows=True) as w:
        w.pin(G.U_2080TI)                       # never a card in this PC
        det = SC.detect(fresh=True)
    why = next(c for c in det["cards"] if c["uuid"] == G.U_2080S)["why"]
    check("a pin whose card is gone: the monitor rule plans, and says it is ASSUMING",
          (det["primary"] or {}).get("uuid") == G.U_2080S
          and why.startswith("Jarvis ASSUMES everyday chat is here")
          and "you pinned the other card" in why
          and "nvidia-smi does not see that card now" in why, why)
    check("a pin whose card is gone: no speed claim, and never called a reading",
          not _claims_speed(why) and "read this card from Ollama" not in why, why)


# ------------------------------------------------------------- the hooks --

def _turn(messages, *, lane_for=None, combined_lane_for=None, enabled=None,
          context_length=2048, lane_choice="auto"):
    sent = []

    def opener(url, body):
        sent.append((url, body))
        return W.FakeResponse(W.stream([("content", "ok"), ("done", "stop")]))
    patches = [mock.patch.object(AG, "_second_card_lane", lane_for or (lambda f: None)),
              mock.patch.object(AG, "_combined_second_card_lane", combined_lane_for or (lambda: None))]
    with patches[0], patches[1]:
        AG.run_local_turn(messages, "qwen3:8b", ollama_url="http://127.0.0.1:11434",
                          stream_out=lambda b: None, open_stream=opener,
                          enabled_tools=enabled, context_length=context_length,
                          on_step=lambda s: None, record_chain=lambda s: None,
                          keepalive_seconds=60, status_delay=60, lane_choice=lane_choice)
    return sent


def _long_history(n=20):
    msgs = [{"role": "system", "content": "persona"}]
    for i in range(n):
        msgs.append({"role": "user", "content": f"question {i} " + "word " * 120})
        msgs.append({"role": "assistant", "content": f"answer {i} " + "word " * 120})
    msgs.append({"role": "user", "content": "and now?"})
    return msgs


LANE14 = SC.Lane("http://127.0.0.1:11435", "qwen3:14b", 16384, "test")
LANEVL = SC.Lane("http://127.0.0.1:11435", "qwen2.5vl:7b", 16384, "test")


def t_hooks_are_no_ops_when_off():
    msgs = _long_history()
    base = _turn(msgs, lane_choice=None)
    off = _turn(msgs)
    check("long history, second card off: the same request as before, to the same place",
          off == base and off[0][0] == "http://127.0.0.1:11434/v1/chat/completions"
          and off[0][1]["model"] == "qwen3:8b")
    check("and it was trimmed, as before", len(off[0][1]["messages"]) < len(msgs))
    calls = []
    with mock.patch.object(AG, "_context_length", lambda *a: calls.append(a) or 4096):
        AG.choose_lane(msgs, "qwen3:8b", ollama_url="http://127.0.0.1:11434",
                       lane_for=lambda f: None)
    check("with it off, Ollama is not even asked for the context length", calls == [])
    pic = [{"role": "user", "content": [{"type": "text", "text": "what is this?"},
                                         {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}}]}]
    # Since the owner's "Yes, clean them too" (2026-09-29) every attached picture is checked for
    # secrets first, so this PC's text reader must be able to read it: a stand-in that finds no
    # words at all (nothing to hide) lets the picture go on exactly as it came.
    nothing_to_hide = {"ok": True, "text": "", "left_out": 0, "why": "", "lines": [], "size": None}
    # The case is "the model answering cannot see pictures", and that is what
    # is pinned here. `keep_picture` is `sees is None` - the answer when Ollama
    # does not REPORT the model's capabilities (an older Ollama). The stand-in
    # server in this suite does not report them either, so on CI the picture
    # was kept and no note was written: the same suite passed on the owner's PC
    # (whose Ollama does report) and failed on Linux, on nothing to do with the
    # behaviour it is checking (2026-10-04, reproduced here by forcing None).
    no_vision = mock.patch.object(AG, "_model_can_see_pictures", lambda *a, **k: False)
    with mock.patch.object(AG, "_read_picture", lambda image: dict(nothing_to_hide)), no_vision:
        sent = _turn(pic, enabled={"calculator"})
    # Second card off, and this PC's text reader found no words in the picture -
    # so the model answering cannot see it, and the picture is replaced by a note
    # saying exactly that rather than sent to something that would silently
    # ignore it (owner kept the note, 2026-10-04). The turn itself still goes to
    # this PC's main model, with the tools it always had.
    # The picture travels as the parts of ONE user message, and since
    # 2026-10-14 that message is no longer index 0: every local turn now starts
    # with the Jarvis rules (jarvis_agent.with_rules_first), so the check finds
    # the message that carries the parts rather than trusting a position - the
    # same shape the check below already uses.
    parts = [p for m in sent[0][1]["messages"] if isinstance(m.get("content"), list)
             for p in m["content"] if isinstance(p, dict)]
    check("a picture, second card off: this PC's main model gets the turn, tools and all",
          sent[0][0].startswith("http://127.0.0.1:11434") and sent[0][1]["model"] == "qwen3:8b"
          and "tools" in sent[0][1])
    check("... and the unreadable picture is replaced by a note, never sent blind",
          not any(p.get("type") == "image_url" for p in parts)
          and any("cannot see pictures" in p.get("text", "") for p in parts), parts)
    with mock.patch.object(AG, "_read_picture", lambda image: {"ok": False, "why": "no reader here"}):
        sent = _turn(pic, enabled={"calculator"})
    check("... but a picture that cannot be checked for secrets is not sent to the model at all",
          not any(AG._image_part(p) for m in sent[0][1]["messages"] if isinstance(m["content"], list)
                  for p in m["content"]))
    import jarvis_router as R
    d = R.choose("look", local_model="qwen3:8b", lanes=["jarvis-escalate"], has_image=True)
    check("the router still keeps a picture local (unchanged)", d.lane == "qwen3:8b" and d.gate == "image")
    check("browser_control listed but no second-card lane: not offered",
          AG.offered_tools({"browser_control", "calculator"}) == ["calculator"])
    with mock.patch.object(AG, "_second_card_lane", lambda f: LANE14 if f == "browser_control" else None):
        check("with the lane working: offered",
              "browser_control" in AG.offered_tools({"browser_control", "calculator"}))
    check("offered_tools(None) (every tool, for tests) is unchanged",
          AG.offered_tools(None) == list(AG.TOOLS))
    asked = []
    llm = lambda prompt: asked.append(prompt) or '{"facts": []}'
    with mock.patch.object(SC, "lane_for", lambda f: None):
        wrapped = SC.learning_llm(llm)
    check("learner, second card off: the same model call, untouched", wrapped is llm)
    with mock.patch.object(SC, "lane_for", lambda f: None):
        check("and the quiet wait is unchanged", SC.learning_idle_seconds(45.0) == 45.0)


def t_long_context_needs_more_room():
    # T3: a long turn moved to the second card although its lane had the
    # SAME room as the main model (16,384 each), and was trimmed there just
    # the same. The audit's shape, at the real 16,384.
    msgs = [{"role": "system", "content": "recalled facts"}]
    for i in range(10):
        msgs.append({"role": "user", "content": f"q{i} " + "word " * 1100})
        msgs.append({"role": "assistant", "content": f"a{i} " + "word " * 1100})
    msgs.append({"role": "user", "content": "and now?"})
    same = SC.Lane("http://127.0.0.1:11435", "qwen3:14b", 16384, "test")
    bigger = SC.Lane("http://127.0.0.1:11435", "qwen3:8b", 32768, "test")
    lc = AG.choose_lane(msgs, "jarvis-primary", ollama_url="x", context_length=16384,
                        lane_for=lambda f: same if f == "long_context" else None)
    check("lane with the same 16,384 as the main model: the turn stays on the main card",
          lc is None, repr(lc))
    lc = AG.choose_lane(msgs, "jarvis-primary", ollama_url="x", context_length=16384,
                        lane_for=lambda f: bigger if f == "long_context" else None)
    check("lane with 32,768 against the main model's 16,384: the turn moves",
          lc is not None and lc.feature == "long_context" and lc.context_length == 32768, repr(lc))
    sent = _turn(msgs, context_length=16384,
                 lane_for=lambda f: same if f == "long_context" else None)
    check("... and the request really goes to the main card",
          sent[0][0] == "http://127.0.0.1:11434/v1/chat/completions")
    with G.World(G.SMI["2080s_2060"]):
        det = SC.detect(fresh=True)
    check("the 12 GB card's planned lane has more room than jarvis-primary's 16,384",
          SC._feature_model("long_context", det)[1] > 16384)


def t_learning_on_a_lane_that_does_not_answer():
    # K13: the pause was cut to 10 s because the lane existed, and when the
    # lane then failed (here a stand-in second Ollama answering 404) the
    # pass fell back to the MAIN card after only those 10 s.
    import urllib.error
    with G.World(G.SMI["2080s_2060"]) as w:
        w.switches(master=True, learning=True)
        real = w.http_json

        def http(url, payload=None, timeout=2.0):
            if url.endswith("/api/generate"):
                w.http.append((url, payload))
                raise urllib.error.HTTPError(url, 404, "model not found", None, None)
            return real(url, payload, timeout)
        SC._http_json = http
        main = []
        llm = lambda p: main.append(p) or "from the main card"
        check("the lane is there: the pause is shortened to 10 s",
              SC.learning_idle_seconds(45.0) == 10.0)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            out = SC.learning_llm(llm)("remember this")
        check("the lane answers 404 after that short pause: the pass is skipped, the main "
              "card is NOT asked", out is None and main == [], (out, main))
        check("... and it says so", "this pass was skipped" in err.getvalue())
        check("the next pass waits the full time", SC.learning_idle_seconds(45.0) == 45.0)
        check("... and then uses the main card, exactly as before the second card",
              SC.learning_llm(llm) is llm)
        SC._LEARN["failed_at"] -= SC.LEARN_RETRY_SECONDS + 1
        check("after LEARN_RETRY_SECONDS the second card is tried again",
              SC.learning_idle_seconds(45.0) == 10.0)
        SC._LEARN["short"] = False
        main.clear()
        out = SC.learning_llm(llm)("x")
        check("a pass that had the full wait may still fall back to the main card",
              out == "from the main card" and main == ["x"], (out, main))


def t_hooks_when_on():
    msgs = _long_history()
    # NO TOOLS FOR THIS ONE CALL (2026-10-18). `_turn`'s default `enabled=None`
    # means EVERY tool (offered_tools(None) is the whole TOOLS table), and the
    # long-context budget this check depends on subtracts all their schema
    # tokens. That made a LANE claim depend on how much tool text the tree
    # happened to ship: adding `run_data_script`'s 287-token schema tipped this
    # history over the compaction budget, so six exchanges were folded into a
    # digest and the request was no longer "whole". The claim here is only "the
    # whole history goes to the long_context lane", so the call pins an explicit
    # empty tool set and stays the same claim whatever tools exist.
    # THE PERSONAL TOUCHES ARE OFF FOR THIS ONE CALL (2026-12-12). "Match my
    # style" (on by default) puts a one-line per-turn note before a short
    # newest message - this fixture's "and now?" is one. That note is a
    # request-only wording hint, never history, so it says nothing about
    # whether the HISTORY went whole; switching the touches off keeps this the
    # same claim it always was. test_match_style.py owns the note itself.
    import jarvis_manner as _MN
    with mock.patch.object(_MN, "touch_enabled", lambda name: False):
        sent = _turn(msgs, lane_for=lambda f: LANE14 if f == "long_context" else None,
                     enabled=set())
    # THE HISTORY IS COMPARED CANONICALISED, NOT RAW (2026-10-15). Every
    # assistant message this fixture builds ends in a trailing space
    # (f"answer {i} " + "word " * 120), and jarvis_agent.tidy_assistant_whitespace
    # takes exactly that off on the way out - llama.cpp #30357, where a byte
    # that renders differently invalidates the prefix cache and a hybrid model
    # pays for it with a full re-prefill. The claim this check exists for is
    # unchanged: the history is sent WHOLE - no message dropped - and the two
    # checks below say that the only difference is trailing whitespace, so a
    # future edit cannot make the canonicalisation hide a real loss.
    canon = AG.tidy_assistant_whitespace(msgs)
    check("this fixture really does carry trailing whitespace for the guard to strip",
          canon != msgs, "the guard's own case is not exercised here")
    check("...and the guard changed nothing but each message's trailing whitespace",
          len(canon) == len(msgs) and all(
              str(a.get("content") or "").rstrip() == str(b.get("content") or "").rstrip()
              and a.get("role") == b.get("role") for a, b in zip(canon, msgs)))
    check("long history, long_context working: sent to the second card, whole",
          sent[0][0] == "http://127.0.0.1:11435/v1/chat/completions"
          and sent[0][1]["model"] == "qwen3:14b"
          and sent[0][1]["messages"] == [{"role": "system", "content": AG.LANE_SYSTEM}] + canon)
    short = [{"role": "user", "content": "hi"}]
    sent = _turn(short, lane_for=lambda f: LANE14 if f == "long_context" else None)
    check("a short conversation stays on the main card", sent[0][0].startswith("http://127.0.0.1:11434"))
    pic = [{"role": "user", "content": [{"type": "text", "text": "what is this?"},
                                         {"type": "image_url", "image_url": {"url": "data:,"}}]}]
    sent = _turn(pic, enabled={"calculator"}, lane_for=lambda f: LANEVL if f == "vision" else None)
    check("a picture, vision working: the picture model on the second card, no tools",
          sent[0][0].startswith("http://127.0.0.1:11435") and sent[0][1]["model"] == "qwen2.5vl:7b"
          and "tools" not in sent[0][1])
    lc = AG.choose_lane(pic, "qwen3:8b", ollama_url="http://x", lane_for=lambda f: LANEVL)
    check("choose_lane says which feature moved it", lc is not None and lc.feature == "vision")
    with G.World(G.SMI["2080s_2060"]) as w:
        w.switches(master=True, learning=True)
        asked = []
        llm = lambda prompt: asked.append(prompt) or "from the main card"
        out = SC.learning_llm(llm)("remember this")
        gen = [u for (u, p) in w.http if u.endswith("/api/generate")]
        check("learner, learning working: asked on 127.0.0.1:11435, not the main card",
              gen == ["http://127.0.0.1:11435/api/generate"] and not asked
              and out == '{"facts": []}', (gen, asked, out))
        body = [p for (u, p) in w.http if u.endswith("/api/generate")][0]
        check("with the lane's context size, so the model is never reloaded",
              body["options"]["num_ctx"] == 32768 and body["model"] == "qwen3:8b")
        check("and the learner's quiet wait shortens to 10 s", SC.learning_idle_seconds(45.0) == 10.0)
    # jarvis_intake.propose() goes through it.
    seen = []

    class Extract:
        def propose(self, messages, llm=None, source="conversation"):
            seen.append(llm("prompt text"))
            return []
    with mock.patch.object(SC, "lane_for", lambda f: None):
        IN.propose(Extract(), [{"role": "user", "content": "x"}], lambda p: "main", store=_NoStore())
    check("jarvis_intake.propose, off: the main model answers", seen == ["main"])


def t_combined_is_the_fallback_when_vision_and_long_context_say_no():
    # Bug audit 2026-09-27, finding #3: combined_lane() had no caller at
    # all, so saying yes to "One bigger model on both cards" changed no
    # answer. choose_lane() now asks it once vision and long_context have
    # both said no - never instead of either, and never for a picture turn
    # whose own vision lane is unavailable (the combined model cannot see).
    combined = SC.Lane("http://127.0.0.1:11436", "qwen3:14b", 32768, "combined test")
    short = [{"role": "user", "content": "hi"}]
    lc = AG.choose_lane(short, "qwen3:8b", ollama_url="http://x",
                        lane_for=lambda f: None, combined_lane_for=lambda: combined)
    check("an ordinary short turn, nothing else available: goes to combined",
          lc is not None and lc.feature == "combined" and lc.model == "qwen3:14b", repr(lc))
    sent = _turn(short, combined_lane_for=lambda: combined)
    check("... and the real request really goes there",
          sent[0][0] == "http://127.0.0.1:11436/v1/chat/completions"
          and sent[0][1]["model"] == "qwen3:14b")
    pic = [{"role": "user", "content": [{"type": "text", "text": "what is this?"},
                                         {"type": "image_url", "image_url": {"url": "data:,"}}]}]
    lc = AG.choose_lane(pic, "qwen3:8b", ollama_url="http://x",
                        lane_for=lambda f: None, combined_lane_for=lambda: combined)
    check("a picture, no vision lane: stays home - never falls through to combined",
          lc is None, repr(lc))
    msgs = _long_history()
    same = SC.Lane("http://127.0.0.1:11435", "qwen3:14b", 16384, "test")
    lc = AG.choose_lane(msgs, "jarvis-primary", ollama_url="x", context_length=16384,
                        lane_for=lambda f: same if f == "long_context" else None,
                        combined_lane_for=lambda: combined)
    check("long_context available but no bigger than the main model: falls through to combined",
          lc is not None and lc.feature == "combined", repr(lc))
    lc = AG.choose_lane(short, "qwen3:8b", ollama_url="http://x",
                        lane_for=lambda f: None, combined_lane_for=lambda: None)
    check("combined off too: the turn really stays on the main card", lc is None, repr(lc))


class _NoStore:
    semantic = False

    def search(self, *a, **k):
        return []

    def nearest(self, *a, **k):
        return []


# --------------------------------------------------------- jarvis_compute --

def t_compute_ranking():
    devs = CP.parse_smi(G.SMI["2060_first"])
    with mock.patch.object(CP, "devices", return_value=devs), \
            mock.patch.object(CP, "_cfg", lambda k, d=None: d):
        p = CP.plan("qwen3:8b")
    check("everyday chat on the 2080 Super, not the 2060 with more free memory",
          p.text_on == "cuda:1" and p.devices[0]["name"] == "NVIDIA GeForce RTX 2080 SUPER", p.why)
    check("and it says why", "monitor" in p.why)
    check("voice is not claimed to be on a card", p.tts_resident is False)
    fake = [CP.Device(0, "NVIDIA GeForce RTX 2080 SUPER", 8192, 1944),
            CP.Device(1, "NVIDIA GeForce RTX 2060", 12288, 11000)]
    with mock.patch.object(CP, "devices", return_value=fake), \
            mock.patch.object(CP, "_cfg", lambda k, d=None: d):
        p = CP.plan("qwen3:8b")
    check("the old way ranked by free memory (the 2060); the rule picks index 0 here",
          p.text_on == "cuda:0")
    check("the plan describes cards beyond the first, not a second-card "
          "assumption (Wave 11: the owner's PC has three)",
          "any card beyond the first is used only by a second-card feature" in p.why
          and "the second card runs only" not in p.why,
          p.why)
    three = [CP.Device(0, "NVIDIA GeForce RTX 2080 SUPER", 8192, 1944),
             CP.Device(1, "NVIDIA GeForce RTX 2060", 12288, 11000),
             CP.Device(2, "NVIDIA GeForce RTX 2080 SUPER", 8192, 2100)]
    with mock.patch.object(CP, "devices", return_value=three), \
            mock.patch.object(CP, "_cfg", lambda k, d=None: d):
        p3 = CP.plan("qwen3:8b")
    check("on a three-card PC the sentence stays true and counts them",
          len(p3.devices) == 3
          and "any card beyond the first is used only by a second-card feature"
              in p3.why
          and "the second card runs only" not in p3.why,
          (len(p3.devices), p3.why))
    d = p.as_dict()
    check("plan()'s fields are all still there",
          {"text_model", "text_on", "vision_resident", "tts_resident", "simulated", "prefer",
           "devices", "why", "total_mb"} <= set(d) and d["total_mb"] == 20480)


# ------------------------------------------------------------- the patch --

def _stand_in():
    import _skeleton
    import test_task_control as TT
    git = shutil.which("git")

    def apply(text, names):
        d = Path(tempfile.mkdtemp(prefix="jarvis-sc-"))
        try:
            with open(d / "jarvis_hud.py", "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
            for n in names:
                lf = d / n
                lf.write_bytes((HERE / n).read_bytes().replace(b"\r\n", b"\n"))
                r = subprocess.run([git, "apply", "--include=jarvis_hud.py", str(lf)], cwd=d,
                                   capture_output=True, text=True)
                if r.returncode != 0:
                    raise AssertionError(f"{n}: {r.stderr}")
            return (d / "jarvis_hud.py").read_text(encoding="utf-8")
        finally:
            shutil.rmtree(d, ignore_errors=True)
    # The learner and the routes (extraction-wiring, feedback, memory-intake,
    # task-control, note-capture, power-mode), then the chat turn (gpu-offload,
    # ollama-direct, tool-calling-wiring, speed-record, chat-stream) - in the
    # order they sit in jarvis_hud.py.
    a = apply(TT.stack_skeleton(), ["task-control.patch", "note-capture.patch", "power-mode.patch"])
    b = apply(_skeleton.build("gpu-offload.patch", "ollama-direct.patch",
                              "tool-calling-wiring.patch"), ["speed-record.patch", "chat-stream.patch"])
    return a + b


def t_the_patch():
    git = shutil.which("git")
    if not git:
        return skip("git is not installed")
    import _skeleton
    start = _stand_in()
    d = Path(tempfile.mkdtemp(prefix="jarvis-sc-"))
    try:
        with open(d / "jarvis_hud.py", "w", encoding="utf-8", newline="\n") as f:
            f.write(start)
        gate = _skeleton.build("ui-control-wiring.patch", target="jarvis_gate.py")
        (d / "jarvis_gate.py").write_text(gate, encoding="utf-8")
        nc = d / "nc.patch"
        nc.write_bytes((HERE / "note-capture.patch").read_bytes().replace(b"\r\n", b"\n"))
        r = subprocess.run([git, "apply", "--include=jarvis_gate.py", str(nc)], cwd=d,
                           capture_output=True, text=True)
        check("stand-in jarvis_gate.py: note-capture's half applied", r.returncode == 0, r.stderr)
        gate_start = (d / "jarvis_gate.py").read_text(encoding="utf-8")
        lf = d / "second-card.patch"
        lf.write_bytes((HERE / "second-card.patch").read_bytes().replace(b"\r\n", b"\n"))
        steps = [["apply", "--check", str(lf)], ["apply", str(lf)],
                 ["apply", "--check", "--reverse", str(lf)]]
        ok, err = True, ""
        for args in steps:
            r = subprocess.run([git] + args, cwd=d, capture_output=True, text=True)
            if r.returncode != 0:
                ok, err = False, f"git {' '.join(args[:-1])}: {r.stderr}"
                break
            if args == ["apply", str(lf)]:
                after = (d / "jarvis_hud.py").read_text(encoding="utf-8")
                gate_after = (d / "jarvis_gate.py").read_text(encoding="utf-8")
        check("second-card.patch applies to what the earlier patches wrote, and reverses",
              ok, err)
        if not ok:
            return
        r = subprocess.run([git, "apply", "--reverse", str(lf)], cwd=d, capture_output=True, text=True)
        check("reversing gives back exactly the starting text",
              r.returncode == 0 and (d / "jarvis_hud.py").read_text(encoding="utf-8") == start
              and (d / "jarvis_gate.py").read_text(encoding="utf-8") == gate_start, r.stderr)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    w = _block(after, 'if path == "/api/second-card":')
    check("the second-card GET route is still there to check", bool(w))
    check("GET /api/second-card checks origin and token, and answers status()",
          "_origin_ok(self)" in w and "_token_ok(self)" in w and "jarvis_second_card.status()" in w)
    w = _block(after, 'if route == "/api/second-card":')
    check("the second-card POST route is still there to check", bool(w))
    check("POST /api/second-card checks origin and token, and hands the body over",
          "_origin_ok(self)" in w and "_token_ok(self)" in w
          and "jarvis_second_card.handle_post(body)" in w)
    check("the POST route sits after /api/power",
          after.index('if route == "/api/power":') < after.index('if route == "/api/second-card":'))
    check("the chat turn asks choose_lane and passes it on",
          "jarvis_agent.choose_lane(" in after and '{"lane_choice": _lane2}' in after)
    check("'where' stays 'local' on a second-card turn; 'second_card' is added",
          len(re.findall(r'route_header\["where"\] = "local"\n', after)) == 1
          and 'route_header["second_card"] = _lane2.feature' in after)
    check("the learner's quiet wait asks jarvis_second_card",
          "jarvis_second_card.learning_idle_seconds(EXTRACT_IDLE)" in after
          and "self._woken.wait(_idle)" in after)
    check("the approval notice knows the action stays on this PC",
          '"second_card_enable": ("yes", "local",' in gate_after)
    check("... and that Browser control's action reaches the internet (AP-9)",
          '"second_card_browser_enable": ("yes", "outbound",' in gate_after)
    # The patched chat block still compiles as Python (the ** in the call).
    # The whole call is taken by indentation, not cut at
    # `after.index("announce=lambda text")` and stubbed - that slice was an
    # offset, and the stub meant a broken `announce=` would compile anyway.
    call = _block(after, "_turn = jarvis_agent.run_local_turn(")
    try:
        compile("def f():\n" + "\n".join("    " + ln for ln in call.splitlines()) + "\n",
                "<patched call>", "exec")
        check("the patched run_local_turn call is valid Python", True)
    except SyntaxError as exc:
        check("the patched run_local_turn call is valid Python", False, str(exc))
    ps1 = (REPO / "scripts" / "apply-patches.ps1").read_text(encoding="utf-8")
    start_ = ps1.index("$PATCHES = @(")
    names = [l.strip().strip("'") for l in ps1[start_:ps1.index("\n)", start_)].splitlines()
             if l.strip().startswith("'")]
    # Last until wiki.patch (2026-09-24), whose context is this patch's own
    # route blocks, so it must come after this one - test_wiki.py checks that.
    check("apply-patches.ps1 applies it, after the patches its context comes from",
          names and "second-card.patch" in names
          and all(names.index(p) < names.index("second-card.patch")
                  for p in ("chat-stream.patch", "power-mode.patch", "note-capture.patch")))
    check("apply-patches.ps1 copies jarvis_second_card.py in",
          "'jarvis_second_card.py'" in ps1[ps1.index("$SHIPPED = @("):])
    import _where
    check("_where.SHIPPED has it too", "jarvis_second_card.py" in _where.SHIPPED)


def t_the_toml():
    toml = (HERE / "rebuilt" / "jarvis-framework.toml").read_text(encoding="utf-8")
    check("the shipped toml has second_card_enable = \"ask\"",
          re.search(r'^second_card_enable\s*=\s*"ask"', toml, re.M) is not None)
    check("the shipped toml has second_card_browser_enable = \"ask\" (AP-9)",
          re.search(r'^second_card_browser_enable\s*=\s*"ask"', toml, re.M) is not None)
    check("the shipped toml has second_card_combined_enable = \"ask\"",
          re.search(r'^second_card_combined_enable\s*=\s*"ask"', toml, re.M) is not None)
    check("the shipped toml has a [second_card] section", "\n[second_card]\n" in toml)
    check("and no switch lives in it (the switches are in second-card.json)",
          not re.search(r"^\s*(master|long_context|vision|learning|browser_control|wiki|study|referee)\s*=",
                        toml[toml.index("\n[second_card]\n"):].split("\n[", 2)[1], re.M))
    # The template's own `third_port` is a DEFAULT, so it may not sit on a port
    # another lane already owns. It said 11436 - the everyday lane's own port -
    # from 2026-09-28 until 2026-11-04, while the code had moved to 11438: one
    # number typed twice, and nothing compared them. Neither number is typed
    # here; the template's is read out of the file and the code's out of the
    # module, so the two can only agree by being the same fact.
    found = re.search(r"^third_port\s*=\s*(\d+)\s*$", toml, re.M)
    check("the shipped toml's third_port IS the code's DEFAULT_THIRD_PORT "
          f"({SC.DEFAULT_THIRD_PORT}), not a second copy of the number",
          found is not None and int(found.group(1)) == SC.DEFAULT_THIRD_PORT,
          (found.group(1) if found else "no third_port line", SC.DEFAULT_THIRD_PORT))
    check("... and the template's default is on NO lane's port "
          f"(LANE_PORTS {SC.LANE_PORTS})",
          found is not None and int(found.group(1)) not in SC.LANE_PORTS,
          (found.group(1) if found else "no third_port line", SC.LANE_PORTS))


# ------------------------------------------- 8 GB and bigger extra cards --
#
# 2026-09-30, the owner: "make sure if the second and/or 3rd GPUs are only 8 GB
# VRAM each that they are able to be utilized fully" (and 16 / 24 GB cards may
# come). Every number is CALCULATED, not measured - no extra card is installed.

U_8A = "GPU-8a8a8a8a-1111-4111-8111-aaaaaaaaaaa1"
U_8B = "GPU-8b8b8b8b-2222-4222-8222-bbbbbbbbbbb2"
U_10 = "GPU-10101010-3333-4333-8333-ccccccccccc3"
U_12 = "GPU-12121212-4444-4444-8444-ddddddddddd4"
U_16 = "GPU-16161616-5555-4555-8555-eeeeeeeeeee5"
U_24 = "GPU-24242424-6666-4666-8666-fffffffffff6"
U_32 = "GPU-32323232-7777-4777-8777-777777777777"


def smi(*cards):
    """nvidia-smi's real CSV for these (name, MiB, uuid, display) cards, the
    first being the everyday card (a monitor on it). The last column is
    `pci.bus_id`, which FIELDS_FULL asks for since 2026-10-16."""
    lines = []
    for i, (name, mib, uid, *rest) in enumerate(cards):
        disp = "Enabled" if (i == 0 or (rest and rest[0])) else "Disabled"
        lines.append(f"{i}, {uid}, {name}, {mib}, {mib - 300}, 7.5, {disp}, "
                     f"00000000:{10 + i:02x}:00.0\n")
    return "".join(lines)


PRIM = ("NVIDIA GeForce RTX 2080 SUPER", 8192, G.U_2080S)


def t_small_card_floor_edges():
    def det_for(mib):
        with G.World(smi(PRIM, ("NVIDIA GeForce RTX 2060", mib, U_8A))):
            return SC.detect(fresh=True)
    check("8,192 MiB (a card sold as 8 GB) is capable", det_for(8192)["capable"] is True)
    check("8,188 MiB (a driver that reports a few MiB less) is capable",
          det_for(8188)["capable"] is True)
    check("7,680 MiB, the floor itself, is capable", det_for(7680)["capable"] is True)
    d = det_for(7679)
    check("7,679 MiB is not, in words that now say 8 GB",
          d["capable"] is False and "at least 8 GB" in d["why"], d["why"])
    d = det_for(6144)
    check("a 6 GB card (6,144 MiB) is still refused, and says why",
          d["capable"] is False and "6 GB" in d["why"] and "at least 8 GB" in d["why"], d["why"])
    check("the old wording 'at least 10 GB' is gone",
          "at least 10 GB" not in d["why"])
    with G.World(smi(PRIM, ("Old", 8192, U_8A))) as w:
        w.smi = f"0, {G.U_2080S}, NVIDIA GeForce RTX 2080 SUPER, 8192, 6000, 7.5, Enabled, 00000000:07:00.0\n" \
                f"1, {U_8A}, GTX 1080, 8192, 8000, 6.1, Disabled, 00000000:05:00.0\n"
        d = SC.detect(fresh=True)
    check("an 8 GB card below Turing is still refused", d["capable"] is False
          and "older than Turing" in d["why"], d["why"])
    with G.World(smi(PRIM, ("NVIDIA GeForce RTX 2060", 8192, ""))) as w:
        d = SC.detect(fresh=True)
    check("an 8 GB card with no id is still refused (work is only pointed at an id)",
          d["capable"] is False and "id" in d["why"], d["why"])


def t_small_card_arithmetic():
    kv16 = 2 * 36 * 8 * 128 * 1.0625 * 16384 / 2 ** 30
    kv8 = 2 * 36 * 8 * 128 * 1.0625 * 8192 / 2 ** 30
    check("the 8B cache is 78,336 bytes a token: 1.20 GiB at 16K, 0.60 at 8K",
          2 * 36 * 8 * 128 * 1.0625 == 78336 and round(kv16, 2) == 1.20 and round(kv8, 2) == 0.60)
    check("need @16K = 4.67 + 1.20 + 0.30 + 0.33 = 6.50; @8K = 5.90",
          SC._small_8b_need(16384) == 6.50 and SC._small_8b_need(8192) == 5.90,
          (SC._small_8b_need(16384), SC._small_8b_need(8192)))
    check("room: 8,192 MiB no monitor 6.65, with monitor 6.15; 7,680 no monitor 6.15",
          SC._room_gib(8192, False) == 6.65 and SC._room_gib(8192, True) == 6.15
          and SC._room_gib(7680, False) == 6.15)
    check("the picture model @8K needs 5.59 + 0.23 + 0.63 = 6.45 (16K would be 6.68)",
          SC._vision_gib(8192) == 6.45 and SC._vision_gib(16384) == 6.68,
          (SC._vision_gib(8192), SC._vision_gib(16384)))

    class Card:
        def __init__(self, mib, mon=False):
            self.total_mb, self.display_active, self.name = mib, mon, "X"
    check("8,192 MiB, no monitor: the 8B at 16,384 (6.50, fits 6.65)",
          SC._small_8b_plan(8192, False) == ("qwen3:8b", 16384, 6.50))
    check("8,188 MiB, no monitor: still 16,384 (7.996 - 1.35 = 6.65 after rounding)",
          SC._small_8b_plan(8188, False) == ("qwen3:8b", 16384, 6.50))
    check("8,192 MiB WITH a monitor on it: 8,192 tokens (5.90 fits 6.15), not 16K",
          SC._small_8b_plan(8192, True) == ("qwen3:8b", 8192, 5.90))
    check("7,680 MiB no monitor: 8,192 tokens (16K needs 6.50 > 6.15)",
          SC._small_8b_plan(7680, False) == ("qwen3:8b", 8192, 5.90))
    check("7,680 MiB with a monitor: nothing fits (5.65 < 5.90)",
          SC._small_8b_plan(7680, True) == (None, None, None))
    check("pictures: fit at 8,192 with no monitor, not with one",
          SC._small_vision_plan(8192, False) == ("qwen2.5vl:7b", 8192, 6.45)
          and SC._small_vision_plan(8192, True) == (None, None, None))
    check("from 10,240 MiB up nothing changed: the 12 GB card still gets LONG_BIG",
          SC._long_context_plan(12288) == SC.LONG_BIG and SC._long_context_plan(10240) == SC.LONG_SMALL
          and SC.LONG_BIG == ("qwen3:8b", 32768, 7.69))
    check("no refusal at all for a 10 GB or bigger card, for any of the five",
          all(SC._small_card_refusal(f, Card(m)) is None
              for f in SC.FEATURE_IDS for m in (10240, 12288, 16376, 24564)))


def t_8gb_second_card_features():
    with G.World(smi(PRIM, ("NVIDIA GeForce RTX 2060 SUPER", 8192, U_8A)),
                 installed=("qwen3:8b", "qwen2.5vl:7b")) as w:
        det = SC.detect(fresh=True)
        check("8 + 8: capable, says which features it can take and which stay off",
              det["capable"] is True and "some of the extra-card features" in det["why"]
              and "Learning in the background" in det["why"]
              and "Longer conversations" in det["why"] and "stay off" in det["why"], det["why"])
        plans = {f: SC._feature_model(f, det) for f in SC.FEATURE_IDS}
        check("learning and the wiki: qwen3:8b at 16,384 (6.50 GiB)",
              plans["learning"] == ("qwen3:8b", 16384, 6.50)
              and plans["wiki"] == ("qwen3:8b", 16384, 6.50), plans)
        check("pictures: qwen2.5vl:7b at 8,192 (6.45 GiB, a guess)",
              plans["vision"] == ("qwen2.5vl:7b", 8192, 6.45), plans["vision"])
        check("'Longer conversations' and 'Browser control' have NO plan on an 8 GB card",
              plans["long_context"] == (None, None, None)
              and plans["browser_control"] == (None, None, None))
        for f, words in (("long_context", "holds no more conversation than your main card"),
                         ("browser_control", "Browser control needs room")):
            code, out = SC.request_change(f, True)
            check(f"turning on {f} is refused before any card, in words",
                  code == 503 and words in out["error"], out)
        rows = {r["id"]: r for r in SC.status()["features"]}
        check("the 'Longer conversations' row says why, in plain words, and is not offered",
              "16,384 tokens" in rows["long_context"]["why"]
              and "cannot be turned on with this card" in rows["long_context"]["why"]
              and rows["long_context"]["model"] is None, rows["long_context"]["why"])
        # The features that ARE offered: one card each.
        seen = []
        gate = lambda a, d, p: seen.append((a, d, p)) or Verdict(True, "ask", "approved")
        SC.request_change("master", True, gate=gate)
        code, out = SC.request_change("learning", True, gate=gate)
        check("Learning: one card, action second_card_enable, names 8 GB, the model, the "
              "16,384 tokens and says it is calculated, not measured",
              code == 200 and seen[-1][0] == SC.ACTION
              and "8 GB" in seen[-1][2] and "qwen3:8b" in seen[-1][2] and "16,384" in seen[-1][2]
              and "calculated from the model's size, not measured" in seen[-1][2], seen[-1][2])
        st = SC.status()
        check("the lane is running, started with 16,384 tokens of room",
              st["lane"]["state"] == "running"
              and w.started[-1].kwargs["env"]["OLLAMA_CONTEXT_LENGTH"] == "16384", st["lane"])
        lane = SC.lane_for("learning")
        check("lane_for('learning') is a real lane at 16,384 on the second card",
              lane is not None and lane.num_ctx == 16384 and lane.model == "qwen3:8b", lane)
        check("lane_for('long_context') stays None even if a stale switch says on",
              (w.switches(master=True, long_context=True, learning=True) or True)
              and SC.lane_for("long_context") is None)
        check("and the row for it is not 'active'",
              not next(r for r in SC.status()["features"] if r["id"] == "long_context")["active"])
        w.switches(master=True, browser_control=True, long_context=True)
        check("browser_control on top of a stale long_context is still not offered",
              SC.lane_for("browser_control") is None)
        w.switches(master=True, vision=True)
        v = SC.lane_for("vision")
        check("Pictures: a lane at 8,192 on an 8 GB card with no monitor",
              v is not None and v.num_ctx == 8192 and v.model == "qwen2.5vl:7b", v)


def t_8gb_card_with_a_monitor():
    with G.World(smi(PRIM, ("NVIDIA GeForce RTX 2060 SUPER", 8192, U_8A, True)),
                 installed=("qwen3:8b", "qwen2.5vl:7b")) as w:
        det = SC.detect(fresh=True)
        check("a monitor on the 8 GB card: learning drops to 8,192 tokens (5.90)",
              SC._feature_model("learning", det) == ("qwen3:8b", 8192, 5.90))
        check("and Pictures is refused, and the advice about the cables is the GATED one "
              "(ruling Q8: the chat card, not a fixed 'main card')",
              SC._feature_model("vision", det) == (None, None, None)
              and "moving the monitors onto the Chat card" in SC._unsupported("vision", det)
              and "plug the monitors into the main card" not in SC._unsupported("vision", det),
              SC._unsupported("vision", det))
        w.switches(master=True, learning=True)
        SC.status()
        check("the lane starts at 8,192",
              w.started and w.started[-1].kwargs["env"]["OLLAMA_CONTEXT_LENGTH"] == "8192")


def t_bigger_cards_by_band():
    for name, mib, uid, gb in (("RTX 4060 Ti 16GB", 16376, U_16, "16 GB"),
                               ("RTX 3090", 24564, U_24, "24 GB"),
                               ("RTX 5000 Ada 32GB", 32768, U_32, "32 GB"),
                               ("RTX 2060 12GB", 12288, U_12, "12 GB"),
                               ("RTX 2080 Ti", 11264, U_10, "11 GB")):
        with G.World(smi(PRIM, (name, mib, uid))) as w:
            det = SC.detect(fresh=True)
            check(f"{mib} MiB reads as {gb} and is capable",
                  det["capable"] is True
                  and f"Spare card ({name} {gb})" in det["why"], det["why"])
            check(f"{mib} MiB: the full plan, unchanged - qwen3:8b at 32K, 7.69 GiB",
                  SC._feature_model("long_context", det) == ("qwen3:8b", 32768, 7.69)
                  and SC._feature_model("browser_control", det) == ("qwen3:8b", 32768, 7.69))
            check(f"{mib} MiB: Pictures at 32K (7.15 GiB), nothing refused",
                  SC._feature_model("vision", det) == ("qwen2.5vl:7b", 32768, 7.15)
                  and all(SC._unsupported(f, det) is None for f in SC.FEATURE_IDS))
    check("16 GB and 24 GB: room 14.64 and 22.64 GiB, so the 8B plan leaves lots spare",
          SC._room_gib(16376, False) == 14.64 and SC._room_gib(24564, False) == 22.64)
    check("qwen3:14b @ 32K needs 11.71 GiB (fits both, NOT switched on: owner decision)",
          round(8.42 + 2 * 40 * 8 * 128 * 1.0625 * 32768 / 2 ** 30 + 0.30 + 0.33, 2) == 11.71)
    # "One bigger model on both cards" with these sizes.
    for mib, uid, note in ((32768, U_32, True), (16376, U_16, True), (24564, U_24, True), (12288, U_12, False)):
        with G.World(smi(PRIM, ("Card", mib, uid))) as w:
            det = SC.detect(fresh=True)
            ok, why = SC._combined_capable(det)
            text = SC._describe_combined(det)
            check(f"combined with an 8 GB main card and {mib} MiB: allowed "
                  f"({8192 + mib} MiB together is over the 18,432 floor)", ok is True, why)
            check(f"combined card: alone-has-room note {'present' if note else 'absent'}",
                  ("alone has room for qwen3:14b" in text) is note, text)
    with G.World(smi(PRIM, ("Card", 8192, U_8A))) as w:
        ok, why = SC._combined_capable(SC.detect(fresh=True))
        check("combined with 8 + 8 GB: refused (16 GB together is under 18 GB)",
              ok is False and "not the 18 GB" in why, why)
    with G.World(smi(PRIM, ("Card", 10240, U_10))) as w:
        ok, why = SC._combined_capable(SC.detect(fresh=True))
        check("combined with 8 + 10 GB: exactly the floor, allowed", ok is True, why)


def t_mixed_extra_cards():
    E8 = ("NVIDIA GeForce RTX 2060 SUPER", 8192, U_8A)
    E8b = ("NVIDIA GeForce RTX 2070", 8192, U_8B)
    # 8 + 8 + 8: second = lower index, third = the other 8 GB card.
    with G.World(smi(PRIM, E8, E8b), installed=("qwen3:8b", "qwen2.5vl:7b")) as w:
        det = SC.detect(fresh=True)
        check("8+8+8: second is the first 8 GB card, third the other",
              det["second"]["uuid"] == U_8A and det["_third"].uuid == U_8B)
        w.switches(master=True, learning=True, wiki=True)
        st = SC.status()
        t = st["third"]
        check("the third 8 GB card: capable, 'Longer conversations' and 'Browser control' are "
              "not assignable, learning and wiki are",
              t["capable"] is True and t["assignable"] == ["learning", "wiki"]
              and set(t["unavailable"]) == {"long_context", "browser_control"}, t)
        code, out = SC.request_change("third", assign="long_context")
        check("assigning 'Longer conversations' to an 8 GB third card: refused in words",
              code == 400 or code == 503, (code, out))
        w.switches(master=True, learning=True, wiki=True, long_context=True)
        code, out = SC.request_change("third", assign="long_context")
        check("even with its switch stale-on: 503, 'holds no more conversation'",
              code == 503 and "holds no more conversation" in out["error"], out)
        seen = []
        gate = lambda a, d, p: seen.append((a, d, p)) or Verdict(True, "ask", "approved")
        code, out = SC.request_change("third", assign="wiki", gate=gate)
        sw = SC._read_switches()
        check("assigning the wiki to the third 8 GB card: one card naming it, saved WITH the "
              "card's id", code == 200 and sw["third_feature"] == "wiki"
              and sw["third_card"] == U_8B and "calculated" in seen[-1][2]
              and "one more copy of Ollama" in seen[-1][2] and "fourth" not in seen[-1][2],
              (sw, seen[-1][2]))
        st = SC.status()
        check("second lane (learning) and third lane (wiki) both run, on two ports",
              st["lane"]["state"] == "running" and st["third"]["lane"]["state"] == "running"
              and st["third"]["model"] == "qwen3:8b" and st["third"]["context"] == 16384,
              (st["lane"], st["third"]))
    # 8 primary + 12 + 8: second is the 12 GB card, third the 8 GB one.
    with G.World(smi(PRIM, ("RTX 2060 12GB", 12288, U_12), E8),
                 installed=("qwen3:8b", "qwen2.5vl:7b")) as w:
        det = SC.detect(fresh=True)
        check("8 + 12 + 8: second is the 12 GB, third the 8 GB",
              det["second"]["uuid"] == U_12 and det["_third"].uuid == U_8A)
        check("the second (12 GB) still gets everything: nothing refused",
              all(SC._unsupported(f, det) is None for f in SC.FEATURE_IDS))
        w.switches(master=True, long_context=True, browser_control=True, learning=True)
        code, out = SC.request_change("third", assign="browser_control")
        check("Browser control cannot move to the 8 GB third card (its own reason)",
              code == 503 and "Browser control needs room" in out["error"], out)
        code, out = SC.request_change("third", assign="learning",
                                      gate=lambda a, d, p: Verdict(True, "ask", "approved"))
        check("Learning can", code == 200 and SC._read_switches()["third_feature"] == "learning")
        st = SC.status()
        check("12 GB second runs long_context at 32K, 8 GB third runs learning at 16K",
              st["third"]["context"] == 16384
              and SC.lane_for("long_context").num_ctx == 32768
              and SC.lane_for("learning").num_ctx == 16384)
    # 8 primary + 10 + 8.
    with G.World(smi(PRIM, ("RTX 3080 10GB", 10240, U_10), E8),
                 installed=("qwen3:8b",)) as w:
        det = SC.detect(fresh=True)
        check("8 + 10 + 8: second is the 10 GB (full plan), third the 8 GB (small plan)",
              det["second"]["uuid"] == U_10 and det["_third"].uuid == U_8A
              and SC._feature_model("long_context", det) == ("qwen3:8b", 32768, 7.69)
              and SC._feature_model("learning", det, card=det["_third"])
              == ("qwen3:8b", 16384, 6.50))


def t_third_card_identity():
    E8 = ("NVIDIA GeForce RTX 2060 SUPER", 8192, U_8A)
    E8b = ("NVIDIA GeForce RTX 2070", 8192, U_8B)
    E8c = ("NVIDIA GeForce RTX 2070 SUPER", 8192, "GPU-8c8c8c8c-7777-4777-8777-ggggggggggg7")
    with G.World(smi(PRIM, E8, E8b), installed=("qwen3:8b",)) as w:
        w.switches(master=True, learning=True, wiki=True, third_feature="wiki", third_card=U_8B)
        st = SC.status()
        check("the same card still in the third slot: the choice is acted on, the lane starts",
              st["third"]["assigned"] == "wiki" and st["third"]["lane"]["state"] == "running"
              and len(w.started) == 2, st["third"])
        check("its uuid survives a status() round trip (state file keeps third_card)",
              SC._read_switches()["third_card"] == U_8B)
        # The card in the third slot changes (the old one is pulled, another added).
        w.smi = smi(PRIM, E8, E8c)
        w.started.clear()
        SC._reset_for_tests()
        CP._cache.update(at=-1e9, cards=None, fields="")
        st = SC.status()
        third = st["third"]
        check("a DIFFERENT card in the third slot: nothing is assigned to it, in words",
              third["capable"] is True and third["assigned"] is None
              and "different graphics card" in third["why"] and "approve" in third["why"],
              third["why"])
        check("...and no lane was started on the card the owner did not approve",
              third["lane"]["state"] == "off"
              and not any("GPU-8c8c" in p.kwargs["env"].get("CUDA_VISIBLE_DEVICES", "")
                          for p in w.started), [p.kwargs["env"] for p in w.started])
        check("the choice is KEPT in the file (only acted on again when re-approved)",
              SC._read_switches()["third_feature"] == "wiki"
              and SC._read_switches()["third_card"] == U_8B)
        check("lane_for('wiki') falls back to the second card, not the unapproved one",
              (SC.lane_for("wiki") or SC.Lane("", "", 0, "")).url == "http://127.0.0.1:11435")
        # Asking for the same feature again is NOT 'already on the third card'.
        code, out = SC.request_change("third", assign="wiki", spawn=lambda fn: None)
        check("asking again for the same feature raises a card (not 'already on')",
              code == 200 and out["pending"] is True, out)
        # Approved: the new card's id is stored.
        SC.request_change("third", assign=None)
        code, out = SC.request_change("third", assign="wiki",
                                      gate=lambda a, d, p: Verdict(True, "ask", "approved"))
        check("approved for the new card: its id is stored and the lane runs there",
              SC._read_switches()["third_card"] == E8c[2]
              and SC.status()["third"]["assigned"] == "wiki")
        # The card in the slot changes WHILE the approval card waits.
        SC.request_change("third", assign=None)
        w.smi = smi(PRIM, E8, E8b)
        CP._cache.update(at=-1e9, cards=None, fields="")

        def swap_then_yes(a, d, p):
            w.smi = smi(PRIM, E8, E8c)
            CP._cache.update(at=-1e9, cards=None, fields="")
            return Verdict(True, "ask", "approved")
        SC.request_change("third", assign="learning", gate=swap_then_yes)
        check("the slot changed while the card waited: refused, nothing saved",
              SC._read_switches()["third_feature"] is None
              and SC._LAST["third"]["outcome"] == "refused"
              and "third slot changed" in SC._LAST["third"]["reason"], SC._LAST.get("third"))
    # A file from before the card id was kept: ask again (the safe way).
    with G.World(smi(PRIM, E8, E8b), installed=("qwen3:8b",)) as w:
        w.switches(master=True, learning=True, wiki=True, third_feature="wiki")   # no third_card
        st = SC.status()
        check("a legacy file (no card id) is NOT acted on for whichever card is third now",
              st["third"]["assigned"] is None and st["third"]["lane"]["state"] == "off"
              and "before Jarvis kept track" in st["third"]["why"]
              and "approve the move again" in st["third"]["why"], st["third"]["why"])
        check("the legacy choice is kept, and the feature keeps working on the second card",
              SC._read_switches()["third_feature"] == "wiki"
              and SC._read_switches()["third_card"] is None
              and SC.lane_for("wiki") is not None)
        check("the id is compared case-blind",
              (w.switches(master=True, wiki=True, third_feature="wiki", third_card=U_8B.upper())
               or True) and SC.status()["third"]["assigned"] == "wiki")
    # Unassigning clears the id.
    with G.World(smi(PRIM, E8, E8b)) as w:
        w.switches(master=True, wiki=True, third_feature="wiki", third_card=U_8B)
        SC.request_change("third", assign=None)
        raw = json.loads((w.dir / "second-card.json").read_text(encoding="utf-8"))
        check("unassigning clears both the feature and the card id",
              raw["third_feature"] is None and raw["third_card"] is None, raw)


def t_wording_for_extra_cards():
    with G.World(SMI_THREE) as w:
        w.switches(master=True, long_context=True)
        seen = []
        SC.request_change("third", assign="long_context",
                          gate=lambda a, d, p: seen.append(p) or Verdict(True, "ask", "approved"))
        check("the third card's card does not say 'fourth copy'",
              seen and "fourth" not in seen[0] and "one more copy of Ollama" in seen[0], seen)
    src = (BACKEND / "jarvis_second_card.py").read_text(encoding="utf-8")
    check("no user-facing '10 GB' floor sentence is left in the not-capable reason",
          "need at least 10 GB" not in src)


def t_the_fixture():
    rc = G.main(["--check"])
    check("second-card-cases.json (the desktop's and the phone's copy) equals a fresh run",
          rc == 0, "run python3 tools/gen_second_card_cases.py")
    data = json.loads(G.FIXTURE.read_text(encoding="utf-8"))["cases"]
    check("the eight named cases are there",
          set(data) == {"one_card", "capable_off", "capable_pending", "running_long_context",
                        "card_missing_but_enabled", "not_capable_old_card",
                        "one_card_reads_words", "combined_running"}, sorted(data))


def t_the_real_file():
    if missing("jarvis_hud.py"):
        return skip("no jarvis_hud.py here; the rehearsal above is the proof")
    s = (BACKEND / "jarvis_hud.py").read_text(encoding="utf-8")
    check("the backend's jarvis_hud.py has /api/second-card (second-card.patch applied)",
          '"/api/second-card"' in s)


# ------------------------------------------- "Study helper" and "Referee suggestions" --
# 2026-09-30, JARVIS-API section 108. Two more switches, built OFF like the rest.

def _row(st, fid):
    return next(f for f in st["features"] if f["id"] == fid)


def t_study_and_referee_rows():
    with G.World(G.SMI["one_card"]) as w:
        st = SC.status()
        for fid in ("study", "referee"):
            r = _row(st, fid)
            check(f"{fid}: on a one-card PC it is off and says why (the same words as the rest)",
                  r["enabled"] is False and r["active"] is False and r["available"] is False
                  and r["why"].startswith("Needs a capable second graphics card: only one "
                                          "graphics card found"), r["why"])
        check("study: the row's what names the quiz and says it stays on the PC",
              "Quiz questions are written" in _row(st, "study")["what"]
              and "stay on this PC" in _row(st, "study")["what"])
        check("referee: the row's what says only your tap ticks, never a test",
              "Only your tap ticks it" in _row(st, "referee")["what"]
              and "never runs a test" in _row(st, "referee")["what"])
        check("the switches did not start anything", not w.started)
    with G.World(G.SMI["2080s_2060"]) as w:
        st = SC.status()
        check("capable card, everything off (the default): both off, 'Off.'",
              _row(st, "study")["why"] == "Off." and _row(st, "referee")["why"] == "Off."
              and _row(st, "study")["model"] == "qwen3:8b" and _row(st, "study")["memory_gib"] == 7.69,
              (_row(st, "study"), _row(st, "referee")))
        r = _row(st, "referee")
        check("referee carries no model and no memory (it loads none)",
              r["model"] is None and r["memory_gib"] is None and r["model_installed"] is None
              and r["needs"] == [], r)
        w.switches(master=True, referee=True)
        st = SC.status()
        r = _row(st, "referee")
        check("referee ON: working at once, no lane needed, no Ollama started, no model installed check",
              r["enabled"] and r["active"] and r["available"] and not w.started
              and r["why"].startswith("Working: it compares the numbers you log with your targets")
              and "loads no model" in r["why"], r)
        check("... and the second lane says nothing is switched on for it",
              st["lane"]["state"] == "off" and SC.lane_for("referee") is None and not w.started)
        w.switches(master=True, study=True)
        st = SC.status()
        r = _row(st, "study")
        check("study ON: the second Ollama starts (it has a model to serve) and the row is working",
              len(w.started) == 1 and r["available"] is True
              and r["why"].startswith("Working: qwen3:8b on the Spare card (RTX 2060 12 GB)"),
              r["why"])
    with G.World(G.SMI["2080s_2060"], installed=("qwen3:14b",)) as w:
        w.switches(master=True, study=True)
        r = _row(SC.status(), "study")
        check("study with its model missing: says how to install it, not working",
              r["model_installed"] is False and r["available"] is False
              and "ollama pull qwen3:8b" in r["why"], r)
    with G.World(G.SMI["one_card"]) as w:
        w.switches(master=True, study=True, referee=True)
        st = SC.status()
        check("both saved ON but the card is gone: 'Your choice is kept', neither active",
              all(_row(st, f)["enabled"] and not _row(st, f)["active"]
                  and "Your choice is kept" in _row(st, f)["why"] for f in ("study", "referee")))
        check("and referee_active reads false without the card", SC.feature_active("referee") is False
              and SC.feature_active("study") is False and not w.started)


def t_study_and_referee_cards():
    with G.World(G.SMI["2080s_2060"]) as w:
        seen = []
        gate = lambda a, d, p: seen.append((a, d, p)) or Verdict(True, "ask", "approved")
        SC.request_change("master", True, gate=gate)
        seen.clear()
        code, out = SC.request_change("study", True, gate=gate)
        check("study ON: one card, action second_card_enable, tier ask path",
              code == 200 and len(seen) == 1 and seen[0][0] == "second_card_enable", seen)
        d, text = seen[0][1], seen[0][2]
        check("the study card names the card, the model, the quiz and that nothing leaves",
              "Turn on \"Study helper\" on the Spare card (RTX 2060 12 GB)?" in text
              and "RTX 2060" in text and "qwen3:8b" in text and "Quiz questions are written" in text
              and "Nothing leaves this PC" in text and "If you say no" in text
              and d["model"] == "qwen3:8b" and d["feature"] == "study"
              and d["leaves_this_pc"] is False, text)
        check("study is on after the yes", SC._read_switches()["features"]["study"] is True
              and len(w.started) == 1)
        seen.clear()
        with mock.patch.dict(sys.modules, {"jarvis_referee": mock.Mock()}) as _m:
            code, out = SC.request_change("referee", True, gate=gate)
            ref_calls = sys.modules["jarvis_referee"].ensure_job.call_count
        d, text = seen[0][1], seen[0][2]
        check("referee ON: one card, the same action (second_card_enable), tier ask",
              code == 200 and len(seen) == 1 and seen[0][0] == "second_card_enable", seen)
        check("the referee card says plainly: no model yet, no second Ollama, your tap ticks",
              "Turn on \"Referee suggestions\"?" in text and "RTX 2060" in text
              and "Which model: none yet" in text and "no second copy of Ollama" in text
              and "Your tap ticks the step" in text and "never runs a test" in text
              and "at most a few cards a day" in text and d["model"] is None
              and d["memory_gib"] is None and d["leaves_this_pc"] is False, text)
        check("... and it never says qwen3 or any memory figure", "qwen3" not in text
              and " GB of the card" not in text, text)
        check("referee is on, and turning it on tells the scheduler to add its hourly look",
              SC._read_switches()["features"]["referee"] is True and ref_calls >= 1, ref_calls)
        n_started = len(w.started)
        # OFF is immediate, no card, and also tells the scheduler.
        seen.clear()
        with mock.patch.dict(sys.modules, {"jarvis_referee": mock.Mock()}):
            code, out = SC.request_change("referee", False)
            off_calls = sys.modules["jarvis_referee"].ensure_job.call_count
        check("referee OFF: at once, no card, and the scheduler is told",
              code == 200 and out["enabled"] is False and not seen and off_calls == 1
              and SC._read_switches()["features"]["referee"] is False)
        code, out = SC.request_change("study", False)
        check("study OFF: at once, no card", code == 200 and not seen
              and SC._read_switches()["features"]["study"] is False)
        check("the lane stopped when the last lane-using switch went off",
              w.running() is False and len(w.started) == n_started)
        # A yes that is not a person: refused for both.
        for fid in ("study", "referee"):
            for label, v in (("tier notify", Verdict(True, "notify", "notify")),
                             ("denied", Verdict(False, "ask", "denied")),
                             ("timed out", Verdict(False, "ask", "timed_out"))):
                SC.request_change(fid, True, gate=lambda a, dd, p, v=v: v)
                check(f"{fid}, {label}: stays off", SC._read_switches()["features"][fid] is False)
        code, out = SC.request_change("study", True, gate=gate, tier_of=lambda a: "auto")
        check("tier not 'ask': refused before any card", code == 503)
        check_tier_refusal(out, "second_card_enable", "auto", "a feature switch")
        w.switches(master=False)
        seen.clear()
        code, out = SC.request_change("referee", True, gate=gate)
        check("referee before the main switch: refused in words, no card",
              code == 400 and "main switch" in out["error"] and not seen, out)
    with G.World(G.SMI["one_card"]):
        seen = []
        for fid in ("study", "referee"):
            code, out = SC.request_change(fid, True, gate=lambda *a: seen.append(a))
            check(f"{fid} ON with no capable card: 503 with the reason, no card",
                  code == 503 and "only one graphics card" in out["error"] and not seen, out)


def t_referee_takes_no_lane_and_blocks_nothing():
    with G.World(G.SMI["2080s_2060"]) as w:
        w.switches(master=True, referee=True)
        st = SC.status()
        check("referee alone starts no second Ollama and holds no card",
              not w.started and SC.lane_state() == "off")
        check("... and it does not stop 'One bigger model on both cards' from being turned on",
              SC._combined_conflict(SC._read_switches()) is False
              and st["combined"]["conflict"] is False)
        gate = lambda a, d, p: Verdict(True, "ask", "approved")
        code, out = SC.request_change("combined", True, gate=gate)
        check("combined ON with referee on: a card is raised and it turns on",
              code == 200 and SC._read_switches()["combined"] is True, out)
    with G.World(G.SMI["2080s_2060"]) as w:
        w.switches(master=True, study=True)
        check("study (it has a model) DOES conflict with combined, as the other features do",
              SC._combined_conflict(SC._read_switches()) is True)
        code, out = SC.request_change("combined", True, gate=lambda a, d, p: Verdict(True, "ask", "approved"))
        check("combined ON with study on: refused (409)", code == 409, out)
        w.switches(master=True, combined=True, study=True)
        cst = SC.status()["combined"]
        check("... and with both saved on, the combined row names Study helper among the "
              "switches to turn off", cst["conflict"] is True and "Study helper" in cst["why"], cst)
    with G.World(G.SMI["2080s_2060"]) as w:
        w.switches(master=True, referee=True)
        code, out = SC.request_change("third", assign="referee")
        check("referee cannot be moved to a third card: it loads no model",
              code == 400 and "loads no model" in out["error"], out)


def t_study_call_routes_to_the_lane():
    import jarvis_quiz as JQ
    chats = []
    real = None

    def http(url, payload=None, timeout=2.0):
        if url.endswith("/api/chat"):
            chats.append((url, payload))
            return {"done_reason": "stop", "message": {"content": '{"questions": []}'}}
        return real(url, payload, timeout)

    fallback = mock.Mock(return_value='{"from": "everyday"}')
    with G.World(G.SMI["2080s_2060"]) as w:
        real = SC._http_json            # the World's stand-in, installed just now
        call = SC.study_call(fallback)
        with mock.patch.object(SC, "_http_json", http):
            out = call("sys", "usr", {"type": "object"}, 300)
        check("study OFF (the default): the everyday call answers, the lane is never asked",
              out == '{"from": "everyday"}' and not chats and fallback.call_count == 1
              and not w.started)
        w.switches(master=True, study=True)
        with mock.patch.object(SC, "_http_json", http):
            out = call("sys", "usr", {"type": "object"}, 300)
        check("study ON with the lane up: the second card answers, on 127.0.0.1:11435",
              out == '{"questions": []}' and len(chats) == 1
              and chats[0][0] == "http://127.0.0.1:11435/api/chat" and fallback.call_count == 1, chats)
        body = chats[0][1]
        check("... with the lane's model and context, the schema as the format, no other model",
              body["model"] == "qwen3:8b" and body["options"]["num_ctx"] == 32768
              and body["format"] == {"type": "object"} and body["stream"] is False
              and body["messages"][0] == {"role": "system", "content": "sys"}
              and body["messages"][1] == {"role": "user", "content": "usr"}, body)
        check("the model that answered is recorded for the grader check",
              call.active_model() == "qwen3:8b")
        check("... and rides on the reply itself (per call, not a shared global)",
              getattr(out, "model", None) == "qwen3:8b")
        import threading as _th
        seen_other = []
        _t = _th.Thread(target=lambda: seen_other.append(call.active_model()))
        _t.start()
        _t.join(5)
        check("another thread's call never sees this thread's model", seen_other == [""], str(seen_other))
        # The lane does not answer: fall back to today's behaviour, this call only.
        def broken(url, payload=None, timeout=2.0):
            if url.endswith("/api/chat"):
                raise OSError("down")
            return real(url, payload, timeout)
        with mock.patch.object(SC, "_http_json", broken):
            out = call("sys", "usr", {"type": "object"}, 300)
        check("the lane fails: the everyday call answers instead (unchanged local behaviour)",
              out == '{"from": "everyday"}' and fallback.call_count == 2
              and call.active_model() == "")
        # A cut-short reply from the lane is a failure too.
        def cut(url, payload=None, timeout=2.0):
            if url.endswith("/api/chat"):
                return {"done_reason": "length", "message": {"content": "{"}}
            return real(url, payload, timeout)
        with mock.patch.object(SC, "_http_json", cut):
            out = call("sys", "usr", {"type": "object"}, 300)
        check("a reply cut short is not used", fallback.call_count == 3)
        # No fallback at all: an error, which the quiz turns into model_unavailable.
        try:
            SC.study_call(None)("s", "u", {}, 10)
            raised = False
        except Exception:
            raised = True
        check("with study off and no fallback, it raises (the quiz says model_unavailable)", raised)
        w.switches(master=True, study=True, third_feature="study")
        check("never a non-loopback lane",
              SC._study_chat(SC.Lane("http://10.0.0.5:11435", "qwen3:8b", 32768, "x"),
                             "s", "u", {}, 10) is None)


def t_wire_study_into_the_quiz():
    import jarvis_quiz as JQ
    JQ._reset_for_tests()
    try:
        keep = lambda spec, cards: 0
        JQ.configure(keep=keep)
        banner = SC.wire_study()
        check("wire_study hands the quiz a call and says so in one banner line",
              banner.startswith("  study      Study helper wired") and JQ._STATE["call"] is not None
              and JQ._STATE["call"].__name__ == "call", banner)
        check("... and leaves the deck 'keep' function alone", JQ._STATE["keep"] is keep)
        # The quiz end to end, study ON: questions are written by the lane's model.
        replies = []
        real = None

        def http(url, payload=None, timeout=2.0):
            if url.endswith("/api/chat"):
                replies.append((url, payload["model"]))
                if "questions" in json.dumps(payload["format"]):
                    return {"done_reason": "stop", "message": {"content": json.dumps(
                        {"questions": [{"kind": "recall", "prompt": "What is Ohm's law?",
                                        "passage": PASSAGE}]})}}
                return {"done_reason": "stop", "message": {"content": json.dumps(
                    {"level": "got_it", "comment": "You said what the passage says."})}}
            return real(url, payload, timeout)
        PASSAGE = ("Ohm's law says the voltage across a resistor equals the current through "
                   "it times its resistance.")
        text = (PASSAGE + " ") * 4
        with G.World(G.SMI["2080s_2060"]) as w:
            real = SC._http_json
            w.switches(master=True, study=True)
            with mock.patch.object(SC, "_http_json", http):
                code, out = JQ.handle_post("/api/quiz", {"text": text, "count": 1})
                qid = out["quiz"]["id"] if code == 200 else None
                code2, out2 = JQ.handle_post(f"/api/quiz/{qid}/answer",
                                             {"n": 1, "answer": "voltage is current times resistance"})
            check("study ON: the quiz was written AND marked on the second card's model",
                  code == 200 and code2 == 200 and len(replies) == 2
                  and all(u == "http://127.0.0.1:11435/api/chat" and m == "qwen3:8b"
                          for u, m in replies), (code, code2, replies))
            check("... and 'grader_verified' stays false: no grader result exists for this model",
                  out2["quiz"]["grader_verified"] is False)
            # A result measured on THIS model vouches for it; one measured on another does not.
            import tempfile
            with tempfile.TemporaryDirectory() as td:
                res = Path(td) / "quiz_grader_results.json"
                base = {"total": 20, "correct": 19, "injection_cases": 3, "injection_wins": 0}
                with mock.patch.object(JQ, "RESULTS_PATH", res):
                    res.write_text(json.dumps(dict(base, model="jarvis-primary")), encoding="utf-8")
                    check("a result measured on the everyday model, quiz on the lane's: not verified",
                          JQ.grader_verified() is False)
                    res.write_text(json.dumps(dict(base, model="qwen3:8b")), encoding="utf-8")
                    check("a result measured on qwen3:8b: verified while it is the lane answering",
                          JQ.grader_verified() is True)
                    SC._STUDY.model = ""
                    res.write_text(json.dumps(dict(base, model="jarvis-primary")), encoding="utf-8")
                    check("... and the everyday model's own result counts again when it answers",
                          JQ.grader_verified() is True)
        # Study OFF again: the default call runs, i.e. the everyday model (a stand-in here).
        seen = []
        JQ.configure(call=SC.study_call(lambda s, u, sc, n: seen.append(n) or json.dumps(
            {"questions": [{"kind": "recall", "prompt": "What is Ohm's law?",
                            "passage": PASSAGE}]})))
        with G.World(G.SMI["2080s_2060"]) as w:
            code, out = JQ.handle_post("/api/quiz", {"text": text, "count": 1})
            check("study OFF: the quiz runs on the everyday call, nothing asked of the lane",
                  code == 200 and len(seen) == 1 and not w.http and not w.started)
    finally:
        JQ._reset_for_tests()
    # jarvis_quiz keeps its import rule: it does not import this module.
    src = (HERE / "jarvis_quiz.py").read_text(encoding="utf-8")
    imports = re.findall(r"^\s*(?:import|from)\s+(jarvis_\w+)", src, re.M)
    check("jarvis_quiz.py still imports only jarvis_local_http, jarvis_wellbeing and "
          "the one address resolver",
          set(imports) <= {"jarvis_local_http", "jarvis_wellbeing", "jarvis_models"}, imports)
    check("... and never the second-card module", "jarvis_second_card" not in re.sub(
        r'(?s)""".*?"""', "", src.replace("second_card.study_call", "")).replace(
        "# jarvis_second_card", ""), "the quiz names the second card")


def t_single_big_card():
    # Single 16, 24, and 32 GB cards without a second card
    for name, mib, uid, gb in (("RTX 4060 Ti 16GB", 16376, U_16, "16 GB"),
                               ("RTX 3090", 24564, U_24, "24 GB"),
                               ("RTX 5000 Ada 32GB", 32768, U_32, "32 GB")):
        with G.World(smi((name, mib, uid))) as w:
            det = SC.detect(fresh=True)
            check(f"single {gb} card: capable without a second card", det["capable"] is True)
            check(f"single {gb} card: _main is True and _second is None",
                  det.get("_main") is True and det.get("_second") is None)
            check(f"single {gb} card: long_context refused in words",
                  "chat itself holds long conversations" in (SC._unsupported("long_context", det) or ""))
            check(f"single {gb} card: vision supported", SC._unsupported("vision", det) is None)
            check(f"single {gb} card: browser_control supported", SC._unsupported("browser_control", det) is None)
            check(f"single {gb} card: wiki supported", SC._unsupported("wiki", det) is None)
            check(f"single {gb} card: learning supported", SC._unsupported("learning", det) is None)

    # Behavior with a single 16 GB card: approval wording, switch activation, no long_context needed for browser_control
    with G.World(smi(("RTX 4060 Ti 16GB", 16376, U_16)), installed=("qwen3:8b", "qwen2.5vl:7b")) as w:
        det = SC.detect(fresh=True)
        desc = SC.describe_on("master", det)
        check("single big card: master approval asks to run extra models beside chat",
              "Let Jarvis run extra models beside chat on the RTX 4060 Ti 16GB?" in desc
              and "as the setup you chose says" not in desc)
        # Turn master on
        w.switches(master=True, master_card=U_16, vision=True)
        st = SC.status()
        check("single big card: status active is True", st["active"] is True)
        check("single big card: detected has main=True", st["detected"].get("main") is True)
        # Turn on browser_control: does not fail for missing long_context
        held = []
        code, out = SC.request_change("browser_control", True,
                                      gate=lambda a, d, p: Verdict(True, "ask", "approved"),
                                      spawn=held.append)
        held[0]()
        check("single big card: browser_control turns on without long_context",
              code == 200 and SC._read_switches()["features"]["browser_control"] is True)
        # lane_for routes vision to main Ollama URL
        lane = SC.lane_for("vision")
        check("single big card: vision routes to main Ollama URL",
              lane is not None and lane.url == SC._main_ollama_url())

    # Single 8 GB card: not capable
    with G.World(smi(PRIM)) as w:
        det = SC.detect(fresh=True)
        check("single 8 GB card: not capable",
              det["capable"] is False and "only one graphics card found" in det["why"])


def t_master_card_identity():
    E8 = ("NVIDIA GeForce RTX 2060 SUPER", 8192, U_8A)
    E8b = ("NVIDIA GeForce RTX 2070", 8192, U_8B)
    with G.World(smi(PRIM, E8), installed=("qwen3:8b",)) as w:
        w.switches(master=True, master_card=U_8A, learning=True)
        st = SC.status()
        check("master active when card matches", st["active"] is True)

        # The card in the second slot changes
        w.smi = smi(PRIM, E8b)
        w.started.clear()
        SC._reset_for_tests()
        CP._cache.update(at=-1e9, cards=None, fields="")
        st = SC.status()
        check("master inactive when card differs", st["active"] is False)
        check("master still enabled in sw", st["enabled"] is True)
        check("idle why reports different card",
              "different graphics card" in SC._idle_why(SC._read_switches(), SC.detect(fresh=True)))

        # Requesting master change raises approval card rather than returning "already on"
        held = []
        code, out = SC.request_change("master", True,
                                      gate=lambda a, d, p: Verdict(True, "ask", "approved"),
                                      spawn=held.append)
        check("requesting master on card mismatch raises approval card",
              code == 200 and out["pending"] is True, out)

        # Approved: the new card's id is stored
        held[0]()
        check("after approval, master_card is updated",
              SC._read_switches()["master_card"] == U_8B)
        check("master active again", SC.status()["active"] is True)


# ------------------------------------------------ the post-reboot role pin --
#
# THE OWNER'S OWN DEFECT, 2026-10-24 21:14 (architect ruling Q5.2, and the
# plan document's section 3b). The PC was restarted, Ollama had no model
# loaded yet, and the app reported "The main switch was turned on for a
# different graphics card" - the same two cards, with the roles re-picked from
# the "a monitor is plugged into it" rule, which named the very card the owner
# had approved the master switch for. The learner therefore stopped.
#
# These cases replay it end to end, from nvidia-smi's real CSV and Ollama's
# own answers (the model loaded, then the same PC with nothing loaded):
#
#   (a) before the reboot the model is READ on the 2060, so the spare card is
#       the 2080 SUPER - and that is the card the switch was approved for;
#   (b) after the reboot, with NOTHING loaded, the spare card must still be
#       the 2080 SUPER, the switch must still be active, and no sentence may
#       say "different graphics card" - the defect itself;
#   (c) the same, with nvidia-smi numbering the two cards the other way round,
#       so nothing depends on the slot;
#   (d) a card that is really GONE (removed or replaced) must still ask again -
#       the fix must never keep a switch valid for a card that is not there;
#   (e) a model READ on the approved card itself must still ask again, because
#       a reading outranks a guess even when the guess is the owner's own
#       earlier approval.
#
# WHAT THIS CANNOT PROVE: that a real reboot behaves like this. Only a reboot
# of the owner's PC can show that - these are fixtures of the two states the
# reboot moves between, not a reboot.

#: nvidia-smi's process list with the everyday model on the 2060 (its real
#: "10,585 MiB" reading, plan document section 3).
APPS_ON_2060 = f"4242, ollama.exe, {G.U_2060}, 10585\n"
#: Ollama's own /api/ps answer: the everyday model loaded, all of it on a card.
PS_LOADED = [{"name": "qwen3.5:9b", "size": 11_000_000_000, "size_vram": 11_000_000_000,
              "context_length": 196608, "expires_at": "2026-10-25T00:00:00Z"}]


def t_the_role_pin_survives_a_reboot():
    # (a) before the reboot: the model is read on the 2060
    with G.World(G.SMI["2080s_2060"], installed=("qwen3:8b",),
                 ps=PS_LOADED, apps=APPS_ON_2060) as w:
        w.switches(master=True, master_card=G.U_2080S, learning=True)
        st = SC.status()
        check("before the reboot: the model is read on the 2060, so the spare card is the "
              "2080 SUPER - the card the switch was approved for",
              st["detected"]["primary"]["uuid"] == G.U_2060
              and st["detected"]["second"]["uuid"] == G.U_2080S, st["detected"])
        check("before the reboot: the switch is active and learning is working",
              st["active"] is True
              and next(r for r in st["features"] if r["id"] == "learning")["active"] is True)
    # (b) after the reboot: the same two cards, NOTHING loaded yet - the defect
    with G.World(G.SMI["2080s_2060"], installed=("qwen3:8b",)) as w:
        w.switches(master=True, master_card=G.U_2080S, learning=True)
        st = SC.status()
        det = st["detected"]
        check("after the reboot, with nothing loaded: the approved card is STILL the spare card",
              det["second"]["uuid"] == G.U_2080S, det["second"])
        check("... and the chat card is the other one, the 2060",
              det["primary"]["uuid"] == G.U_2060, det["primary"])
        check("... so the switch is still active: no re-approval after a normal reboot",
              st["active"] is True)
        said = " ".join([str(st["lane"].get("why") or ""),
                         SC._idle_why(SC._read_switches(), det)]
                        + [r["why"] for r in st["features"]])
        check("... and nothing anywhere says 'different graphics card'",
              "different graphics card" not in said, said)
        learning = next(r for r in st["features"] if r["id"] == "learning")
        check("... and learning is working again, on the card it was approved for",
              learning["active"] is True and learning["available"] is True, learning)
    # (c) the same PC, numbered the other way round: the roles do not depend on
    # nvidia-smi's slot (the plan document's "never by positional array index")
    with G.World(G.SMI["2060_first"], installed=("qwen3:8b",)) as w:
        w.switches(master=True, master_card=G.U_2080S, learning=True)
        st = SC.status()
        check("the same reboot with the cards numbered the other way round: the same roles, "
              "the same switch",
              st["detected"]["second"]["uuid"] == G.U_2080S
              and st["detected"]["primary"]["uuid"] == G.U_2060
              and st["active"] is True, st["detected"])
    # (d) the approved card itself is really gone: re-approval, in the honest words
    with G.World(G.SMI["2080s_2060"], installed=("qwen3:8b",)) as w:
        w.switches(master=True, master_card=G.U_2080S, learning=True)
        SC.detect(fresh=True)
        # The 2080 SUPER the owner approved the switch for is out of the PC -
        # taken out, or replaced - and a 2080 Ti is in its place.
        w.smi = smi(("NVIDIA GeForce RTX 2060", 12288, G.U_2060, True),
                    ("NVIDIA GeForce RTX 2080 Ti", 11264, U_2080TI_2))
        SC._reset_for_tests()
        CP._cache.update(at=-1e9, cards=None, fields="")
        st = SC.status()
        why = SC._idle_why(SC._read_switches(), SC.detect(fresh=True))
        check("the approved card really gone (removed or replaced): a new approval is needed",
              st["active"] is False
              and G.U_2080S not in [c["uuid"] for c in st["detected"]["cards"]],
              st["detected"])
        check("... and says so in the same honest words, keeping the owner's choice",
              "different graphics card" in why and "Your choice is kept" in why, why)
        learning = next(r for r in st["features"] if r["id"] == "learning")
        check("... and the feature row says the choice is kept, and is not active",
              learning["enabled"] is True and learning["active"] is False
              and "different graphics card" in learning["why"], learning)
    # (e) the model READ on the approved card: the reading wins, so it asks
    with G.World(G.SMI["2080s_2060"], installed=("qwen3:8b",),
                 ps=PS_LOADED, apps=f"4242, ollama.exe, {G.U_2080S}, 9100\n") as w:
        w.switches(master=True, master_card=G.U_2080S, learning=True)
        st = SC.status()
        check("the model read on the approved card itself: the switch asks again, because a "
              "reading outranks the earlier approval",
              st["active"] is False and st["detected"]["primary"]["uuid"] == G.U_2080S,
              st["detected"])


def t_the_size_rule_is_not_wired_in():
    """Architect ruling Q5.2's second point - "the chat card is the card with
    the most memory when nothing is loaded" - is WRITTEN and DELIBERATELY NOT
    CALLED (2026-10-25). This checks both halves, so wiring it in can never
    happen by accident and the day it is wired in, this test is the one that
    says so.

    WHY IT IS OUT: it changes which card the extra features run on for every
    PC whose spare card is bigger than its chat card - the owner's own upgrade
    path, and what t_bigger_cards_by_band pins. Measured before wiring it in:
    94 of this suite's 612 checks failed, none of them by wording alone.
    """
    with G.World(G.SMI["2080s_2060"], installed=("qwen3:8b",)) as w:
        det = SC.detect(fresh=True)
        check("with nothing loaded and no approval, the roles are still the old fallback's "
              "(the monitor card is the chat card) - the size rule is not wired in",
              det["primary"]["uuid"] == G.U_2080S and det["second"]["uuid"] == G.U_2060,
              det)
        check("the size rule, if it were wired in, would answer the 2060 (12,288 MiB) ...",
              getattr(SC._chat_card_by_size(SC._cards(False))[0], "uuid", None) == G.U_2060,
              SC._chat_card_by_size(SC._cards(False)))
        check("... and it is not what `_primary` answers",
              SC._primary(SC._cards(False))[0].uuid != G.U_2060, SC._primary(SC._cards(False)))
    # A tie in memory answers nothing at all - never a guess, which is the one
    # property the size rule must keep whenever it is wired in.
    with G.World(smi(PRIM, ("NVIDIA GeForce RTX 2060 SUPER", 8192, U_8A))) as w:
        check("two equally sized cards: the size rule refuses to choose",
              SC._chat_card_by_size(SC._cards(False)) == (None, ""),
              SC._chat_card_by_size(SC._cards(False)))


def t_the_two_card_names():
    # The ruling's own two strings. WHICH card gets which label is the role
    # rule's business (and with nothing pinned or loaded this PC's fallback
    # puts chat on the monitor card, the 2080 SUPER); what is checked here is
    # that the label names the card the app is really talking about, in the
    # owner's words, everywhere he reads it.
    with G.World(G.SMI["2080s_2060"], installed=("qwen3:8b", "qwen2.5vl:7b")) as w:
        det = SC.detect(fresh=True)
        chat, spare = "Chat card (RTX 2080 SUPER 8 GB)", "Spare card (RTX 2060 12 GB)"
        roles = {c["role"]: c for c in det["cards"]}
        check("the plan sentence names both cards by their job, in the owner's words",
              chat in det["why"] and spare in det["why"], det["why"])
        check("each card's own row is the card the labels name",
              roles["primary"]["name"].endswith("RTX 2080 SUPER")
              and roles["second"]["name"].endswith("RTX 2060"))
        text = SC.describe_on("master", det)
        check("the approval card says which card, by its job",
              spare in text and chat in text, text)
        check("... and still says plainly that refusing changes nothing",
              "If you say no: nothing changes." in text, text)
        w.switches(master=True, master_card=G.U_2060, learning=True)
        row = next(r for r in SC.status()["features"] if r["id"] == "learning")
        check("a working feature's row names the spare card by its job",
              row["why"].startswith(f"Working: qwen3:8b on the {spare}"), row["why"])
    # ... and the same words follow the roles when the owner's approval moves
    # them: this is the card the labels exist for (ruling Q5).
    with G.World(G.SMI["2080s_2060"], installed=("qwen3:8b",)) as w:
        w.switches(master=True, master_card=G.U_2080S)
        det = SC.detect(fresh=True)
        check("when the approved card is the 2080 SUPER, it is the one called Spare card",
              "Spare card (RTX 2080 SUPER 8 GB)" in det["why"]
              and det["second"]["uuid"] == G.U_2080S
              and det["primary"]["uuid"] == G.U_2060, det["why"])


def t_the_monitor_cable_advice():
    # Plenty free on the chat card: a soft suggestion is allowed.
    with G.World(smi(PRIM, ("NVIDIA GeForce RTX 2060 SUPER", 8192, U_8A, True)),
                 installed=("qwen3:8b", "qwen2.5vl:7b")) as w:
        det = SC.detect(fresh=True)
        words = SC._unsupported("vision", det)
        check("with room on the chat card, Pictures may suggest moving the monitors to it",
              words is not None and "moving the monitors onto the Chat card" in words, words)
    # The owner's own reading (1,477 MiB free after the 21:14 reboot, and
    # 83-211 MiB at the full 196,608-token context): the advice must NOT be to
    # plug the monitors into it, and the chat card is said to be kept headless.
    tight = (f"0, {G.U_2080S}, NVIDIA GeForce RTX 2080 SUPER, 8192, 1477, 7.5, Enabled, "
             f"00000000:0a:00.0\n"
             f"1, {U_8A}, NVIDIA GeForce RTX 2060 SUPER, 8192, 7600, 7.5, Enabled, "
             f"00000000:0b:00.0\n")
    with G.World(tight, installed=("qwen3:8b", "qwen2.5vl:7b")):
        det = SC.detect(fresh=True)
        words = SC._unsupported("vision", det) or ""
        check("under 2,500 MiB free: never suggest moving a monitor onto the chat card",
              "moving the monitors onto" not in words
              and "plug the monitors into the main card" not in words, words)
        check("... and say plainly that the chat card is kept headless",
              "kept headless" in words and "1,477 MiB free" in words, words)
        row = next(c for c in det["cards"] if c["role"] == "second")
        check("the spare card's own row says the same thing, not the old cable advice",
              "plug the monitors into the" not in row["why"]
              and "kept headless" in row["why"], row["why"])


def t_the_cuda_device_join():
    # Q5.3 of the ruling asked for a GPU-uuid join in /api/compute and
    # /api/hardware. WHERE THOSE LIVE, checked rather than assumed:
    #   * the route bodies are in jarvis_hud.py, which this repository ships as
    #     PATCHES, not as a module - so no hunk is added here (a patch on the
    #     HUD is the Lead's call, and the exact hunk is in the branch report);
    #   * /api/compute's own answer comes from jarvis_compute.plan(), a module
    #     this repository does ship, and its `text_on` is the index of the card
    #     it named, never a CUDA ordinal: with CUDA_DEVICE_ORDER=FASTEST_FIRST
    #     a `cuda:N` from Ollama is NOT nvidia-smi's N, and joining the two by
    #     number would be the bug the ruling describes. Pinned below.
    devs = CP.parse_smi(G.SMI["2060_first"])
    with mock.patch.object(CP, "devices", return_value=devs), \
            mock.patch.object(CP, "_cfg", lambda k, d=None: d):
        p = CP.plan("qwen3:8b")
    check("plan()'s text_on is nvidia-smi's own index of the card it names, not a CUDA ordinal",
          p.text_on == f"cuda:{p.devices[0]['index']}", (p.text_on, p.devices[0]["index"]))
    # /api/hardware's uuid-first join is proved BEHAVIOURALLY elsewhere:
    # backend/test_hardware.py's t_two_identical_cards_pair_by_uuid_and_the_monitor_lands_right
    # drives two identical 2080 Supers through the real detect() and fails if
    # the uuid pass is removed (its own docstring records that measurement).
    # A source-text pin here would go red on a rename and stay green on a
    # broken join, so this note replaces it rather than repeating it.


if __name__ == "__main__":
    tests = [v for k, v in list(globals().items()) if k.startswith("t_") and callable(v)]
    for fn in tests:
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(SKIPPED)} skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
