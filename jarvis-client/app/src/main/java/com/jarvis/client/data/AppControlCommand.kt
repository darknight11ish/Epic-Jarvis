package com.jarvis.client.data

/**
 * The way in from chat and Atlas Live (screen control stage 1, 2026-12-25):
 * does the owner's OWN sentence ask Atlas to act in one of the apps on their
 * list? Pure, so `AppControlCommandTest` checks it without a phone.
 *
 * Only words the owner typed or said are ever given to this: never an answer,
 * a shared text or a screen. It asks for nothing by itself - a match opens
 * that one app and asks the PC to plan ONE step, which still needs its card.
 *
 * NARROW ON PURPOSE. It matches only a sentence that opens with "open ..."
 * (or "use", "go to") or says "on my phone", names an app ON THE LIST by its
 * own name, and then says what to do. Everything else is an ordinary message.
 */
object AppControlCommand {

    data class Hit(val app: AppControl.AppEntry, val want: String)

    private const val OPENERS = "(?:open up|open|go into|go to|pull up|launch|use)"
    private const val THE = "(?:(?:my|the) )?"
    private const val PHONE = "on (?:my|the|this) phone"

    internal val LEAD = Regex(
        "^(?:(?:hey |ok |okay )?atlas[,!.]? |please |can you |could you |would you |will you |" +
            "i want you to |i need you to |go ahead and )+",
    )

    /**
     * The match, or null for an ordinary message. [text] is what goes to the
     * PC as the request, so it is returned as the owner wrote it.
     */
    fun match(text: String?, allowed: List<AppControl.AppEntry>): Hit? {
        val said = text?.trim()?.replace(Regex("\\s+"), " ").orEmpty()
        if (said.isEmpty() || allowed.isEmpty()) return null
        val low = said.lowercase().replace(LEAD, "")
        // The longest name first, so "Google Maps" wins over "Maps".
        for (app in allowed.sortedByDescending { it.label.length }) {
            val name = app.label.trim().lowercase()
            if (name.isEmpty()) continue
            val label = "$THE${Regex.escape(name)}(?: app)?"
            // Something to DO must follow: a bare "open Clock" is not a step.
            val then = "(?: ?[,.;:]| and| then| to)+ (?=\\S)"
            val shapes = listOf(
                "^(?:$PHONE,? )?$OPENERS $label(?: $PHONE)?$then",
                "^$PHONE,? in $label$then",
                "^in $label $PHONE$then",
            )
            if (shapes.any { Regex(it).containsMatchIn(low) }) return Hit(app, said)
        }
        return null
    }

    /** Shown when the request is longer than the PC accepts. */
    const val TOO_LONG =
        "That is too long for one screen task. Say it in ${AppControl.WANT_MAX} characters or fewer."

    /** Shown by the Settings box when the sentence names no listed app. */
    const val NAME_AN_APP =
        "Start with one of your listed apps, like \"Open Calculator and press 7\"."

    const val ALREADY_RUNNING =
        "A screen task is already running. Press Stop first. Nothing new was started."

    fun opening(label: String): String =
        "Opening $label to plan one step. An approval card comes first, and Stop is on screen."
}
