"""test_medical_status_chat.py - "do I have a medical record stored" in chat,
COUNTS ONLY (2026-12-08; the owner chose "read-only status only").

    python3 backend/test_medical_status_chat.py

Proves, with a scratch folder, a fake gate and an in-memory key (never Windows
Credential Manager): the sentence matches whole; the answer is counts and never
a record's words; the privacy latch is set FIRST; a latch that will not set
means nothing is looked at; asking creates no file and no key; nothing is
decrypted; and the sentences that would WRITE or READ entries do not match.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_quick.py", "jarvis_medical_advocate.py")

import jarvis_medical_advocate as MED  # noqa: E402
import jarvis_quick as Q  # noqa: E402


class _Gate:
    def __init__(self, result=True):
        self.calls, self.result = [], result

    def latch_taint(self, why=""):
        self.calls.append(why)
        return self.result


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="jarvis-medstatus-"))
        self.db = self.tmp / "medical" / "health.db"
        self._env = os.environ.get("JARVIS_MEDICAL_DB")
        os.environ["JARVIS_MEDICAL_DB"] = str(self.db)
        self.gate = _Gate()
        self._gate = sys.modules.get("jarvis_gate")
        sys.modules["jarvis_gate"] = self.gate
        self._prov = MED.key_provider
        self.key_asked = []
        MED.key_provider = lambda: self.key_asked.append(1) or b"\x2a" * 32

    def tearDown(self):
        MED.key_provider = self._prov
        if self._env is None:
            os.environ.pop("JARVIS_MEDICAL_DB", None)
        else:
            os.environ["JARVIS_MEDICAL_DB"] = self._env
        if self._gate is None:
            sys.modules.pop("jarvis_gate", None)
        else:
            sys.modules["jarvis_gate"] = self._gate
        shutil.rmtree(self.tmp, ignore_errors=True)

    def ask(self, text):
        return Q.answer(text, sched=None)


class StatusChat(Case):
    def test_sentences_match_whole(self):
        for s in ("do i have a medical record stored", "is my medical record set up",
                  "how many entries are in my medical record",
                  "what is the status of my medical record"):
            self.assertIsNotNone(Q._medical_status(s), s)
        for s in ("add a lab result to my medical record", "show my medical record",
                  "what does my medical record say about my blood pressure",
                  "erase my medical record", "do i have a medical appointment today"):
            self.assertIsNone(Q._medical_status(s), s)

    def test_no_file_says_so_and_creates_nothing(self):
        r = self.ask("do i have a medical record stored")
        self.assertEqual(r.intent, "medical_status")
        self.assertIn("no medical record stored", r.reply)
        self.assertFalse(self.db.exists())
        self.assertFalse(self.db.parent.exists())
        self.assertEqual(self.key_asked, [], "asking must not ask for or make a key")
        self.assertEqual(len(self.gate.calls), 1, "the latch is set once, first")

    def test_counts_only_never_contents(self):
        MED.add_record("labs", label="HbA1c SECRETWORD", value="6.1")
        MED.add_record("conditions", label="Asthma SECRETWORD")
        self.key_asked.clear()
        r = self.ask("is my medical record set up")
        self.assertIn("1 condition(s)", r.reply)
        self.assertIn("1 lab result(s)", r.reply)
        self.assertNotIn("SECRETWORD", r.reply)
        self.assertNotIn("HbA1c", r.reply)
        self.assertNotIn("Asthma", r.reply)
        self.assertEqual(self.key_asked, [], "counting must not decrypt anything")
        self.assertTrue(r.private)
        self.assertIn("local models for 30 minutes", r.reply)

    def test_latch_that_will_not_set_looks_at_nothing(self):
        MED.add_record("labs", label="x")
        self.gate.result = False
        r = self.ask("do i have a medical record stored")
        self.assertIn("nothing was read or written", r.reply)
        self.assertNotIn("condition(s)", r.reply)

    def test_is_read_only_intent(self):
        self.assertIn("medical_status", Q.READ_ONLY_INTENTS)


if __name__ == "__main__":
    unittest.main(verbosity=1)
