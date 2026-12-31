package com.jarvis.client.ui

/**
 * Every screen's mark for "Just this phone" (phone-only plan, step 1 part C,
 * 2026-12-26): it works on the phone alone, or it needs Atlas on a PC.
 *
 * The `when` below has no `else` on purpose: a new [Screen] with no mark here
 * does not compile, so nothing reaches a phone with no PC unmarked. A screen
 * marked [NEEDS_PC] opens the "This needs a PC" page there instead, so a link
 * from Find or anywhere else never lands on a dead end.
 */
enum class Reach { WORKS_ALONE, NEEDS_PC }

fun Screen.reach(): Reach = when (this) {
    // Chat, the talk button, notes, timers and alarms all live on Home.
    Screen.HOME,
    Screen.SETTINGS,
    Screen.SECURITY,
    Screen.FAQ,
    Screen.CHECKS,
    Screen.LOCAL_AI,
    Screen.EDIT_HUD,
    Screen.FACE_STUDIO,
    Screen.FIND,
    Screen.APPEARANCE,
    Screen.PHONE_CAN,
    Screen.HOW_YOU_LIKE,
    Screen.MY_DAY,
    // With no PC, History shows the chats this phone keeps (offline/PhoneChats.kt).
    Screen.HISTORY,
    // The words and the matching are this app's own copy: no PC needed.
    Screen.MAKE,
    // The feature list, the rules and the FAQ are this app's own copy.
    Screen.HELP,
    // Read and kept on this phone alone.
    Screen.SCREENSHOTS,
    -> Reach.WORKS_ALONE

    // Everything here reads from, or acts on, Atlas on a PC.
    Screen.BRAIN,
    Screen.INBOX,
    Screen.VOICE,
    Screen.VOICE_CHECK,
    Screen.VOICES,
    Screen.LIVE,
    Screen.HANDOFF,
    Screen.APPROVALS,
    Screen.FEATURES,
    Screen.PINS,
    Screen.CALENDAR,
    Screen.REMINDERS,
    Screen.STORY,
    Screen.READER,
    Screen.TASKS,
    Screen.MODES,
    Screen.PRIVACY,
    -> Reach.NEEDS_PC
}
