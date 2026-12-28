"""The PC never picks, downloads or tests a model for a request about the PHONE's model.

The phone does those itself (jarvis-client phonemodel/), so a sentence typed on
the PC is answered with where to ask, and nothing on the PC changes.
"""

from __future__ import annotations

import unittest

import jarvis_quick as Q


def _name(said: str):
    got = Q.match(said)
    return getattr(got, "name", None)


class PhoneModelQuickTest(unittest.TestCase):

    def test_requests_about_the_phones_model_get_the_fixed_answer(self):
        for said in (
            "download a model for my phone",
            "can you download a model for my phone?",
            "help me choose a model for my phone",
            "which local model should my phone use",
            "benchmark the model on my phone",
            "test my phone model",
            "how fast is the model on my phone",
            "download Gemma on my phone",
            "what models are on my phone",
        ):
            self.assertEqual("phone_model", _name(said), said)

    def test_other_sentences_are_left_alone(self):
        for said in (
            "can you install a model from my phone?",
            "what model are you using on my phone",
            "what is my phone model",
            "which phone model do I have",
            "download a model",
            "test the speaker on my phone",
            "download a model for my pc",
            "what model does my phone use",
        ):
            self.assertNotEqual("phone_model", _name(said), said)


if __name__ == "__main__":
    unittest.main()
