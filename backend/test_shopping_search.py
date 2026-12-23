"""test_shopping_search.py - "find me a well reviewed charger on Amazon" means
search the web (field test of 2026-12-23).

    python3 backend/test_shopping_search.py

No network, no model.
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_search.py", "jarvis_agent.py", "jarvis_standing_rules.py")

import jarvis_agent as A  # noqa: E402
import jarvis_search as S  # noqa: E402
import jarvis_standing_rules as R  # noqa: E402

passed = failed = 0


def check(name, cond, detail=""):
    global passed, failed
    if cond:
        passed += 1
        print(f"ok    {name}")
    else:
        failed += 1
        print(f"FAIL  {name}\n        {detail}")


ASK = ("Can you find me a well reviewed 25W Qi2.2 Pixelsnap magnetic charger on Amazon? "
       "Filter out promotional reviews.")
for said in (ASK, "find me a good magnetic charger on amazon", "recommend a 25W Qi2 charger",
             "which charger has the best reviews"):
    check(f"something to buy: {said!r}", S.wants_shopping(said) and S.wants_fresh(said))
for said in ("find my file about amazon", "did i get an email from amazon",
             "I watched a film on the river Amazon", "what is 25 times 4",
             "recommend a name for my cat"):
    check(f"not shopping: {said!r}", not S.wants_shopping(said))

shown = A._with_basics(["my_files", "product_check"], ["my_files", "product_check", "web_search"],
                       ASK)
check("web search is offered and the file search makes way",
      shown[0] == "web_search" and "my_files" not in shown, shown)
text = " ".join(m["content"] for m in A.with_web_note([{"role": "system", "content": "s"},
                                                        {"role": "user", "content": ASK}], True))
check("the model is told to search and compare", "never ask" in text and "short list" in text,
      text)
other = " ".join(m["content"] for m in A.with_web_note([{"role": "system", "content": "s"},
                                                         {"role": "user", "content":
                                                          "latest news"}], True))
check("another web question gets no shopping words", "something to buy" not in other, other)
check("the rules note gives no sentence to copy", "Using metric" not in R.NOTE_HEAD, R.NOTE_HEAD)

print(f"{passed} passed, {failed} failed")
raise SystemExit(1 if failed else 0)
