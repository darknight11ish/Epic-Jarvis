"""A local answer never says it is sending to the cloud, and "start an
incognito chat" says where Incognito is (field test 2026-12-23)."""
import _where  # noqa: F401  (puts the backend on the path)

_where.require_shipped("jarvis_claims.py", "jarvis_quick.py")
import jarvis_claims as C
import jarvis_quick as Q

passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    passed, failed = passed + bool(ok), failed + (not ok)
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok else f"\n        {detail}"))


SAID = "I'll send this to the cloud to get a more detailed comparison."
kept, n = C.strip_cloud_promise(SAID + " Here are three ways.")
check("the promise is taken out of the answer", n == 1 and "cloud" not in kept
      and "three ways" in kept, (kept, n))
check("and counts as a cloud claim where nothing was taken out",
      C.cloud_send_claim(SAID, []))
for fine in ("I can send this to the cloud if you like.",
             "If you want, I'll send this to the cloud.",
             "I won't send this to the cloud.",
             "Should I send this to the cloud?",
             "I'll send you the three designs."):
    check(f"left alone: {fine}", C.strip_cloud_promise(fine) == (fine, 0))

RECAP = ("I calculated the percentage, answered your question about cats, and "
         "provided the current date.")
kept, n = C.strip_task_recap("12. Cats purr to settle. " + RECAP)
check("a recap of the answer is taken out", n == 1 and kept.strip() == "12. Cats purr to settle.",
      (kept, n))
for fine in ("I calculated 12.", "I explained it above.",
             "I added the reminder and sent the note.",
             "Cats purr, and I answered quickly."):
    check(f"left alone: {fine}", C.strip_task_recap(fine) == (fine, 0))

for words in ("start an incognito chat", "open incognito chat", "go incognito",
              "turn on incognito mode"):
    got = Q.match(words)
    check(f"{words!r} is about Incognito, not a program",
          got is not None and got.name == "incognito_how", got and got.name)
for words in ("what does incognito mode do", "open notepad"):
    got = Q.match(words)
    check(f"{words!r} is not", got is None or got.name != "incognito_how")

# "Start a private chat" was read as a program to open (batch 2, 2027-01-02).
for words in ("start a private chat", "Start a new private chat.", "open a temporary chat",
              "go incognito", "switch to private mode please", "hey Atlas, start a private chat",
              "can you please start a private chat", "start a private chat, please",
              "I want to start a private chat", "start a private chat now", "launch a private chat",
              "launch incognito", "start a private session", "let's start a private chat"):
    got = Q.match(words)
    check(f"{words!r} is answered about Incognito", got is not None and got.name == "incognito_how",
          got and got.name)
for words in ("open the private folder", "start a chat about private schools", "use private"):
    got = Q.match(words)
    check(f"{words!r} is not about Incognito", got is None or got.name != "incognito_how")
check("the reply says where it is and says Atlas",
      "Modes" in Q.INCOGNITO_HOW and "Jarvis" not in Q.INCOGNITO_HOW)

print(f"{passed} passed, {failed} failed")
raise SystemExit(1 if failed else 0)
