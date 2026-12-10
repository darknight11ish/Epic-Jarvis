# Atlas Live test plan (2026-12-10)

**Status: written, NOT run.** Run it on the owner's PC and phone after the voice upload fix (PR 1892) is merged and installed. Every row starts as NOT-TESTED; only a row driven on real hardware may be marked PASS (BLOCKED and NOT-TESTABLE are never passes).

Before you start: on the PC, Settings -> Voice has Live on; the voice print is enrolled; the phone is paired. Note the Atlas version on both.

## A. Basics (switches all off, the shipped defaults)
1. Say "Hey Atlas, let's talk" on the phone. Expect "I'm listening." and the Live sign.
2. Ask a short question. Expect a spoken answer in your voice setting.
3. Stay silent for the quiet time (default 90 s). Expect "Live ended - it was quiet."
4. Say "Okay Atlas, that's all for now". Expect "Okay. Live ended."
5. Say "give me twenty more minutes" while Live is on. Expect "Okay, 20 more minutes."
6. Say "hold on". With the switch off, expect NO hold (it is treated as an ordinary sentence).

## B. Hold on (Settings rows from this PR)
1. Turn on "Let me say hold on..." in Settings (PC or phone). Start Live, say "hold on". Expect "Okay, I'll wait." and no quiet end for the hold time.
2. Change "How long a plain hold on waits" to 30 s. Say "hold on", stay silent 40 s. Expect Live to end shortly after 30 s.
3. Say "give me five minutes". Expect a 5-minute hold (the cap), whatever the row says.
4. Set "Keep Live open while Atlas is thinking" to 60 s, ask a question the model is slow on. Expect Live to stay open while it works.
5. Set both back to off/0 and confirm the first rows of section A again.

## C. Spoken failure line
1. Turn on "Say it out loud when Live cannot answer".
2. With Live on, stop Ollama (or make the model unavailable) and ask something. Expect the spoken line "Sorry, I couldn't get an answer. Try again in a moment." on the phone. (The desktop shows its normal error; it does not speak the line yet.)
3. Turn the switch off, repeat. Expect silence plus the on-screen notice only.
4. Restart Ollama and confirm Live answers normally again.

## D. Safety checks that must still hold
1. A different voice (play a recording) is refused and gets no answer.
2. A card waiting pauses Live; approving or declining resumes it.
3. Ask for something that needs approval by voice: Atlas never approves it for you.
4. The quiet timer still ends Live even after a hold (holds are capped at 5 minutes).

## E. Report
For each row: PASS / FAIL / BLOCKED / NOT-TESTED, the Atlas version, the date, and one line of what you saw. Put the filled copy in `field-test-archive/`.
