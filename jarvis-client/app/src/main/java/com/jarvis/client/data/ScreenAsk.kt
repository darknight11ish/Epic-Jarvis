package com.jarvis.client.data

/**
 * The owner asking Atlas to read this phone's screen or to scroll it
 * (2026-12-30), from the typed box or Atlas Live. Pure, so `ScreenAskTest`
 * checks it without a phone.
 *
 * Only words the owner typed or said are ever given to this - never an answer,
 * a shared text or anything read off a screen - so nothing on a screen can
 * start a read or a scroll. It is narrow on purpose: the WHOLE sentence must
 * be one of these shapes, or it is an ordinary message.
 *
 * The owner's decision of 2026-12-30: "free to scroll" is the default (after he
 * asks, reading and scrolling in the apps on his list need no card) and "every
 * time" keeps one card per read or scroll. Taps, typing, Back and Home keep
 * one card each either way.
 */
object ScreenAsk {

    sealed interface Asked {
        /** Read the words on the screen; [app] is the name said, or "" for the app in front. */
        data class Read(val app: String) : Asked

        /** Scroll; [up] false means down. [thenRead] adds "and read it". */
        data class Scroll(val up: Boolean, val app: String, val thenRead: Boolean) : Asked

        /** Turn free reading and scrolling on or off. */
        data class Free(val on: Boolean) : Asked

        /** "Is free scrolling on?" */
        data object IsFree : Asked
    }

    /** "on my phone", "on the screen", "in Chrome": where, never on the PC. */
    private const val PHONE = "(?: on (?:my|the|this) phone(?:'s screen| screen)?)?"
    private const val IN_APP = "(?: (?:in|on) (?:the )?(?<app>(?!my |the |this |screen|phone|pc|computer|laptop|desktop)[\\w .&'+-]{1,40}?)(?: app)?)?"
    private const val SCREEN = "(?:(?:my |the |this )?(?:phone(?:'s)? )?(?:screen|page))"
    private const val THEN_READ = "(?<read>(?:,? (?:and|then) (?:then )?(?:read(?: (?:it|that|me|the (?:screen|page)|what'?s there))?|tell me what(?:'s| is) there))(?: to me| out loud)?)?"

    private val READ = listOf(
        "(?:read|read out|read me|tell me|look at) $SCREEN$PHONE$IN_APP(?: to me| out loud)?",
        "(?:read|tell me) what(?:'s| is) (?:on|going on on) $SCREEN$PHONE$IN_APP(?: to me| out loud)?",
        "what(?:'s| is)(?: going)? on(?: on)? $SCREEN$PHONE$IN_APP",
        "what(?:'s| is)(?: going)? on(?: on)? (?:my|the|this) phone(?:(?:'s)? screen)?",
        "read (?:what(?:'s| is) )?on (?:my|the|this) phone(?:(?:'s)? screen)?",
        "what am i looking at(?: on my phone)?",
        "read (?:the )?(?<app>(?!my |the |this )[\\w .&'+-]{1,40}?)(?: app)? (?:screen|page) on my phone",
    ).map { Regex(it) }

    private val SCROLL = Regex(
        "(?:scroll|page|swipe)(?: it| the screen| the page| this page)? (?<dir>down|up)" +
            "(?: a (?:bit|little)| some(?: more)?| more| once| again)?" +
            PHONE + IN_APP + PHONE + THEN_READ,
    )
    private val KEEP = Regex("keep scrolling(?: down)?$PHONE$IN_APP$THEN_READ")
    private val IN_APP_FIRST = Regex(
        "(?:in|on) (?:the )?(?<app>[\\w .&'+-]{1,40}?)(?: app)?,? (?:scroll|page) (?<dir>down|up)$PHONE$THEN_READ",
    )

    /** "Open Chrome and scroll down" / "open Chrome and read it". */
    private const val OPEN = "(?:open up|open|go to|go into|pull up) (?:the )?(?<app>(?!my |the )[\\w .&'+-]{1,40}?)(?: app)?" +
        "$PHONE(?:,? and then|,? and|,? then|,) "
    private val OPEN_SCROLL = Regex(
        "${OPEN}scroll (?<dir>down|up)(?: a (?:bit|little)| some(?: more)?| more| once| again)?$PHONE$THEN_READ",
    )
    private val OPEN_READ = Regex(
        "${OPEN}(?:read(?: (?:it|me|the screen|the page|what'?s there))?|tell me what(?:'s| is) (?:there|on it))(?: to me| out loud)?$PHONE",
    )

    private val FREE_ON = Regex(
        "(?:turn|switch) on free (?:scrolling|reading(?: and scrolling)?)|" +
            "(?:turn|switch) free (?:scrolling|reading(?: and scrolling)?) on|" +
            "(?:you can )?(?:scroll|read and scroll|scroll and read) without (?:asking|a card|cards)",
    )
    private val FREE_OFF = Regex(
        "(?:turn|switch) off free (?:scrolling|reading(?: and scrolling)?)|" +
            "(?:turn|switch) free (?:scrolling|reading(?: and scrolling)?) off|" +
            "ask me (?:every time|first) (?:before|when) (?:you )?(?:scroll|read(?: my screen)?|read and scroll|scroll and read)(?:ing)?|" +
            "ask (?:me )?before (?:every |each )?(?:scroll|read)(?:ing)?",
    )
    private val IS_FREE = Regex("is free (?:scrolling|reading(?: and scrolling)?) on")

    /** What the sentence asks, or null for anything else. */
    fun parse(text: String?): Asked? {
        val said = text.orEmpty().trim().replace(Regex("\\s+"), " ")
        if (said.isEmpty() || said.length > AppControl.WANT_MAX) return null
        val low = said.lowercase().replace('’', '\'').trimEnd('.', '!', '?', ' ')
        val rest = low.replaceFirst(AppControlCommand.LEAD, "").removeSuffix(" please").removeSuffix(",")
        if (FREE_ON.matches(rest)) return Asked.Free(true)
        if (FREE_OFF.matches(rest)) return Asked.Free(false)
        if (IS_FREE.matches(rest)) return Asked.IsFree
        for (shape in listOf(SCROLL, IN_APP_FIRST, OPEN_SCROLL)) {
            shape.matchEntire(rest)?.let { m ->
                return Asked.Scroll(
                    up = m.groups["dir"]!!.value == "up",
                    app = m.groups["app"]?.value?.trim().orEmpty(),
                    thenRead = m.groups["read"] != null,
                )
            }
        }
        // After OPEN_SCROLL: "open Chrome and scroll down and read it" also ends
        // in "read it", and here the app would be "chrome and scroll down".
        OPEN_READ.matchEntire(rest)?.let { return Asked.Read(it.groups["app"]!!.value.trim()) }
        KEEP.matchEntire(rest)?.let { m ->
            return Asked.Scroll(false, m.groups["app"]?.value?.trim().orEmpty(), m.groups["read"] != null)
        }
        for (shape in READ) {
            shape.matchEntire(rest)?.let { m ->
                val app = runCatching { m.groups["app"]?.value }.getOrNull()?.trim().orEmpty()
                return Asked.Read(app)
            }
        }
        return null
    }

    /**
     * True when the sentence itself says it means the phone, so that with App
     * control off Atlas says how to turn it on instead of sending the words on
     * (where the PC would read its OWN screen).
     */
    fun saysPhone(text: String?): Boolean = text.orEmpty().lowercase().contains("phone")

    // ------------------------------------------------------- plain words ----

    const val FREE_TITLE = "Scroll and read without asking"
    const val FREE_DETAIL =
        "On: after you ask, Atlas reads or scrolls in your listed apps with no card. " +
            "Off: one card every time. Taps, typing, Back and Home always need a card. " +
            "Turning it on asks for your fingerprint or PIN."
    const val FREE_ON_SAID =
        "Free scrolling is on. When you ask, I read and scroll in your listed apps with no " +
            "card. Taps and typing still need one."
    const val FREE_OFF_SAID = "Free scrolling is off. Every read and scroll now needs a card first."

    // Turning it on waits for this phone's own check ([FreeScrollGate]).
    const val FREE_CHECK_TITLE = "Scroll and read without asking?"
    const val FREE_CHECK_DETAIL =
        "After you ask, Atlas reads and scrolls your listed apps with no card."
    const val FREE_CHECK_STAYS = "free scrolling is still off"
    const val FREE_ASK_SAID =
        "Nothing has changed yet. To turn free scrolling on, pass the fingerprint or PIN " +
            "check in Atlas on this phone."
    const val FREE_LOCKED = "Your phone is locked, so free scrolling is still off."
    const val OFF_SAID =
        "App control is off on this phone, so nothing was read. Turn on \"${AppControl.OPTION_TITLE}\" " +
            "in Settings first."
    const val NO_APP =
        "I don't know which app you mean. Open the app first, or say its name, like " +
            "\"read Chrome on my phone\"."
    const val LOCKED = "Your phone is locked, so nothing was read and nothing ran."
    const val BUSY = "A screen task is already running. Press Stop first. Nothing new was started."
    const val NOTHING_TO_SCROLL = "I could not find anything to scroll on that screen."

    fun notListed(app: String): String =
        "$app is not on your app list, so nothing was read and nothing ran. Add it in Settings, App control."

    fun reading(app: String): String = "Reading $app. Stop is on screen."

    fun scrolling(app: String, up: Boolean): String =
        "Scrolling ${if (up) "up" else "down"} in $app. Stop is on screen."

    fun scrolled(app: String, up: Boolean): String = "Scrolled ${if (up) "up" else "down"} in $app."

    fun waitingCard(app: String, what: String): String =
        "Waiting for your card: $what in $app. Approve it on your phone or PC."
}
