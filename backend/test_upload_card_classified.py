"""test_upload_card_classified.py - the phone's send-a-file card is a local,
reversible save, not an "UNCLASSIFIED" permanent/outbound action.

    python3 backend/test_upload_card_classified.py

WHY THIS EXISTS (the field test of 2026-11-29 15:03 PT). Sending a file from
the Android app to this PC worked end to end - the file landed in
``C:\\Users\\pcadmin\\Documents\\From my phone\\atlas-filesend-test.txt`` with an
identical sha256 - but the phone drew the approval card as **"UNCLASSIFIED -
Unclassified action - treated as permanent and able to leave this PC"**.

The phone reads those words from the card payload: ``jarvis-client``'s ``Risk``
model carries ``reversible``, ``reach``, ``swipe_ok``, ``why`` and
``classified``, and ``ApprovalCard.kt``'s ``ReachBadge`` draws the UNCLASSIFIED
pill exactly when ``classified`` is false. The published base gate had **no
``_RISK`` row** for ``receive_uploaded_document``, so ``risk_for`` answered the
``_UNKNOWN_RISK`` fallback and the phone told the truth about what it was sent:
a save the gate had never classified.

The action really is a local, reversible save: nothing is written before the
one card is approved, a denial or timeout deletes anything staged, the saved
file is an ordinary file that can be deleted, and the bytes come from the
owner's own phone over the private link and stay on this PC. The published
base now carries the row (and its ``_NO_RULE_FROM_DENIAL`` entry) in its
end-of-file update block; ``tools/repair_live_backend_gaps.py`` puts both onto
a live install that predates them.

What this suite proves, without a live PC and without pinning source text:
  * the base's row classifies the action reversible "yes" and reach "local",
    so ``risk_for`` answers ``classified: true`` and the phone's own branch
    picks LOCAL and NO UNDO-free pills, never UNCLASSIFIED;
  * the action is still one that ALWAYS asks (it is in both
    ``jarvis_asks_first.HARD_LIMITS`` and ``MUST_ASK``) and the shipped tier
    table still says "ask", so a save can never become a standing yes;
  * a denial does not offer a standing rule (the action is in
    ``_NO_RULE_FROM_DENIAL``), so "not this file" cannot stop every future
    send;
  * the card's words never claim the file was saved before the owner says
    yes - the success sentence is a different string, used after approval.
"""
import os
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
BASE = REPO / "jarvis-backend"

# A scratch config home before anything is imported: jarvis_gate reads its
# database path at import time, and the owner's own ~/.openjarvis is never
# touched (the same rule and shape as test_approval_guards.py).
SCRATCH = Path(tempfile.mkdtemp(prefix="jarvis-upload-card-classified-"))
os.environ.setdefault("OPENJARVIS_CONFIG_DIR", str(SCRATCH))
os.environ.setdefault("JARVIS_CONFIG_DIR", str(SCRATCH))

sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_upload.py", "jarvis_asks_first.py", "jarvis_card_words.py")

# The published copy of the gate, and rebuilt/ for the framework libraries the
# shipped tier table is read with - the same shape test_approval_guards.py uses.
_SAVED_PATH = list(sys.path)
_SAVED_DONT_WRITE_BYTECODE = sys.dont_write_bytecode
sys.dont_write_bytecode = True
sys.path.insert(0, str(BASE))
sys.path.insert(0, str(HERE / "rebuilt"))

import jarvis_gate as G  # noqa: E402
import jarvis_asks_first as Q  # noqa: E402
import jarvis_upload as U  # noqa: E402

sys.path[:] = _SAVED_PATH
sys.dont_write_bytecode = _SAVED_DONT_WRITE_BYTECODE

import tomllib  # noqa: E402
import jarvis_card_words as W  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def main():
    action = U.CARD_ACTION
    check("the upload module's one card action is the phone's receive action",
          action == "receive_uploaded_document", action)

    risk = G.risk_for(action)
    check("the base gate classifies the action (the phone no longer draws UNCLASSIFIED)",
          risk["classified"] is True, risk)
    check("... as reversible (a saved file can be deleted; a denial or timeout leaves nothing)",
          risk["reversible"] == "yes", risk["reversible"])
    check("... and local (the file stays on this PC)", risk["reach"] == "local",
          risk["reach"])
    check("... so a swipe may approve a card the app draws as a swipeable local save",
          risk["swipe_ok"] is True, risk["swipe_ok"])
    check("... the warning is the row's own words, not the unclassified sentence",
          risk["why"] != G.UNCLASSIFIED_WARNING and "From my phone" in risk["why"],
          risk["why"])

    # The phone's ReachBadge: classified == false is the ONLY branch that draws
    # UNCLASSIFIED; a real "yes"/"local" row draws the neutral LOCAL label.
    check("the phone's badge branch picks LOCAL for this card",
          risk["classified"] and risk["reach"] != "outbound"
          and risk["reversible"] != "no")
    check("... a negative control takes the other branch (the check is not a tautology)",
          G.risk_for("this_action_is_not_a_real_gate_action")["classified"] is False)

    # Always asks, by name in both tables and by the shipped tier - so no app
    # and no settings line can turn a phone save into a standing yes.
    check("the action is in HARD_LIMITS (no app or settings line relaxes it)",
          action in Q.HARD_LIMITS)
    check("... and in MUST_ASK", action in Q.MUST_ASK)
    shipped = tomllib.loads((HERE / "rebuilt" / "jarvis-framework.toml")
                            .read_text(encoding="utf-8"))
    tier = ((shipped.get("autonomy") or {}).get("tiers") or {}).get(action)
    check("... and the shipped tier table says 'ask'", tier == "ask", tier)

    # A denial answers the one card, never a standing rule.
    check("a denial does not become a standing rule",
          action in G._NO_RULE_FROM_DENIAL)

    # Card words: the question is asked in the present; nothing says the file is
    # already saved. The success sentence is its own string, used only after a
    # person says yes.
    text = U.card("atlas-filesend-test.txt", 25, r"C:\Users\pcadmin\Documents")
    check("the card asks before the save, in the present",
          "Let Jarvis save this file from your phone?" in text, text[:120])
    check("... it names the landing folder", "From my phone" in text)
    check("... and says nothing is kept on a no",
          "If you say no: nothing is kept." in text)
    check("... it never claims the file is already saved", "Saved" not in text, text)
    check("... the success sentence is a different string",
          U.SAVED.startswith('Saved in "') and U.WAITING.startswith("Waiting for your yes"))
    check("... and the card's written title does not claim a save that happened",
          "wants to save" in W.title_for(action)
          and "saved" not in W.title_for(action).lower(),
          W.title_for(action))

    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:  # pragma: no cover - a crash is a failure, never a pass
        traceback.print_exc()
        print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
        sys.exit(1)
