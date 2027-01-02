package com.jarvis.client.offline

/**
 * "What this phone can do" (2026-12-27): every ability a
 * person might expect, and whether this phone alone does it today. One list,
 * read by the first screen and by the screen of that name, so the two cannot
 * disagree. Pure Kotlin.
 */
object PhoneCan {

    enum class Status(val label: String) {
        WORKS("Works here"),
        ADD_MODEL("Add a model"),
        PICK_SPEECH("Choose a speech option"),
        NEEDS_PC("Needs a PC"),
        OFF("Off until you turn it on"),
        NOT_YET("Not built yet"),
    }

    /** What the phone has set up, which decides three of the answers. */
    data class Setup(val modelOn: Boolean, val speechChosen: Boolean, val cloudOn: Boolean = false)

    data class Ability(val name: String, val note: String, val status: (Setup) -> Status)

    private fun always(status: Status): (Setup) -> Status = { status }

    val ALL: List<Ability> = listOf(
        Ability("Chat", "A small model on this phone. Check facts, dates, health and money answers.") {
            if (it.modelOn) Status.WORKS else Status.ADD_MODEL
        },
        Ability("Talk button", "Your speech is turned into words on this phone. Unlocked phone only.") {
            if (it.speechChosen) Status.WORKS else Status.PICK_SPEECH
        },
        Ability("Timers and alarms", "Set in the phone's own Clock app.", always(Status.WORKS)),
        Ability("Reminders", "Any day, repeats too. \"Remind me Friday at 3 to call Sam.\"", always(Status.WORKS)),
        Ability("Calendar and lists", "Kept on this phone. Not linked to Google Calendar.", always(Status.WORKS)),
        Ability("Morning briefing", "Today's calendar, reminders and lists. No weather or news.", always(Status.WORKS)),
        Ability("Notes", "Kept on this phone. Typed ones also go to your PC, if you have one.", always(Status.WORKS)),
        Ability("How you like your phone", "What you tell Atlas you prefer. You can see and delete it.", always(Status.WORKS)),
        Ability("Crisis help, app lock, Offline", "All on this phone.", always(Status.WORKS)),
        Ability("Faces, colours and Home screen", "Change how Atlas looks.", always(Status.WORKS)),
        Ability("Screenshots on this phone", "Reads the words in your screenshots and sorts them.", always(Status.WORKS)),
        Ability("Memory of you", "Beyond your preferences, nothing is remembered between chats.", always(Status.NOT_YET)),
        Ability("Saved chats", "What this phone answers is kept here and can be searched. You can turn it off.", always(Status.WORKS)),
        Ability("Automations", "Say a rule, approve it, and this phone runs it.", always(Status.WORKS)),
        Ability("Car reader", "Reads a car through a Bluetooth plug. Settings, Car reader.", always(Status.OFF)),
        Ability("Cloud help", "A free cloud model, with your own free key. You choose how much it is used.") {
            if (it.cloudOn) Status.WORKS else Status.OFF
        },
        Ability("Email, files and web search", "These run on a PC today.", always(Status.NEEDS_PC)),
        Ability("Smart home, weather and news", "These run on a PC today.", always(Status.NEEDS_PC)),
        Ability("Doing things in other apps", "Approval cards come from the PC.", always(Status.NEEDS_PC)),
        Ability("Atlas Live and \"Hey Atlas\"", "Your voice is checked on the PC.", always(Status.NEEDS_PC)),
    )

    /** The first screen's two short lines. */
    const val WORKS_LINE =
        "Works on the phone: timers, reminders, a calendar, lists, a morning briefing and notes. " +
            "Chat and the talk button work once you add a model."
    const val NEEDS_PC_LINE =
        "Needs a PC: email, files, web search, smart home, acting in other apps and \"Hey Atlas\"."

    const val TITLE = "What this phone can do"
    const val LEAD = "With no PC. Nothing here has to be set up to read it."
    const val BACKUP =
        "A backup file carries your settings and preferences, not your notes, reminders, calendar or lists. " +
            "Removing Atlas deletes those."
}
