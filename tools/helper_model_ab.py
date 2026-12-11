"""Is the Gemma 4 helper (draft) model really faster on this PC?  Numbers only.

Run it by hand, on the PC, AFTER you made a second model name that has the helper
attached (see docs/HELPER-MODEL-SPEED-TEST-2026-12-08.md for the two Ollama commands).

    py -3 tools/helper_model_ab.py --base gemma4:26b-a4b-it-qat --helper gemma4-26b-helper

It asks both names the same three fixed questions, temperature 0, three rounds each
(the first round is thrown away: it includes loading the model). It then prints
tokens a second for each, the speed-up, and whether the two names wrote the SAME
words. The helper idea promises the same answer, only faster, so words that differ
are a red flag even if the speed is better. Nothing from your chats is used or kept;
the questions are the fixed ones in jarvis_speed.FIXED_PROMPTS. Talks to this PC only.
Exit 0 means it measured; it does NOT mean the helper is worth switching on.
"""
from __future__ import annotations

import argparse
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
import jarvis_speed as S  # noqa: E402


def run(model, base, rounds, post=None):
    """-> (tokens_per_s samples after the warm-up, the texts of the last round)."""
    call = post or S._post_json
    rates, texts = [], []
    for i in range(rounds):
        texts = []
        for p in S.FIXED_PROMPTS:
            reply = call(f"{base}/api/generate", {
                "model": model, "prompt": p, "stream": False, "think": False,
                "options": {"num_predict": 64, "temperature": 0, "seed": 7}})
            texts.append(str(reply.get("response", "")))
            t = S.timing_from_reply(reply)
            if i > 0 and t and t.get("tokens_per_s"):
                rates.append(float(t["tokens_per_s"]))
    return rates, texts


def compare(base_rates, helper_rates, base_texts, helper_texts):
    if not base_rates or not helper_rates:
        return {"ok": False, "note": "Ollama gave no timing numbers, so nothing was measured."}
    b, h = statistics.median(base_rates), statistics.median(helper_rates)
    if not any(t.strip() for t in base_texts) or not any(t.strip() for t in helper_texts):
        return {"ok": False, "note": "An answer came back empty, so the words cannot be compared. Nothing was proven."}
    same = base_texts == helper_texts
    return {"ok": True, "base_tokens_per_s": round(b, 1), "helper_tokens_per_s": round(h, 1),
            "speedup": round(h / b, 2) if b else None, "same_words": same,
            "note": ("Faster and the same words." if h > b * 1.1 and same else
                     "Faster, but the words differ: do not trust it yet." if h > b * 1.1 else
                     "Not clearly faster on this PC: leave it off.")}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--base", required=True)
    ap.add_argument("--helper", required=True)
    ap.add_argument("--rounds", type=int, default=3)
    a = ap.parse_args(argv)
    url = S.ollama_url().rstrip("/")
    if not S.is_loopback(url):
        print(f"Not run: Ollama's address ({url}) is not this PC.")
        return 2
    br, bt = run(a.base, url, max(2, a.rounds))
    hr, ht = run(a.helper, url, max(2, a.rounds))
    r = compare(br, hr, bt, ht)
    for k, v in r.items():
        print(f"{k}: {v}")
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
