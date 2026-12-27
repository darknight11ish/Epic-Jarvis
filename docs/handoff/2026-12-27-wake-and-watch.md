# Handoff, 27 December: wake phrase and "watch my screen"

## Done
- #2412 (reminder Stop, floating icon, Face studio search) merged on 24 December.
- #2612: three "Hey Atlas" listening fixes. Open, **not merged**. Checks had not
  finished when this was written. The PC and desktop tests run by hand passed;
  the Kotlin was not compiled.

## Left
1. Merge #2612 when its checks pass (ask the owner first).
2. On a real phone: with a follow-up question open, turn the PC's network off and
   answer; it should go back to waiting for "Hey Atlas". Turn it on again; the
   "nothing was sent" notice should clear.
3. The unfinished work in `2026-12-27-unsent-work.patch` (not applied to any code):
   - **Watch the phone's screen by asking**: finished on the PC and phone, Kotlin
     never compiled. The owner asked to be asked before it is merged.
   - **Plain "Hey Atlas" with no voice check on an unlocked phone** (DEF-033):
     only the PC side. Wanted by the owner: unlocked and no app lock, plain
     "Hey Atlas" works; locked, "Hey Atlas, let's talk". Still to do: the phone
     sends `wake_word_unlocked` / `wake_word_locked` when the PC's status says
     `wake_lock_state`; old wording; tests; docs; changelog and decision files.
     Tell the owner that anyone or a TV could then start Live on an unlocked phone.
   - The patch is from before 24 December. Use `git apply --3way`; on the main of
     27 December, `AppSettingRoute.kt` had a conflict.
4. Delete this folder's patch once its work is in.

No reminders are set by the session that wrote this.
