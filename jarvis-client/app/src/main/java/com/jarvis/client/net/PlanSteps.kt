package com.jarvis.client.net

/**
 * The plan preview's step splitter (2026-12-12, the owner's "plan preview"
 * idea): when one typed message asks for several things in order, Home shows
 * the steps first, so the owner can change, reorder or remove them before
 * Atlas starts.
 *
 * The same rule as the desktop's (jarvis_hud.html `planSteps`): it reads only
 * the owner's own words and never calls a model. `contract/plan-steps-cases.json`
 * holds the cases both apps must agree on, and PlanStepsTest reads them.
 *
 * Running the plan sends ONE ordinary typed message ([runText]), so every step
 * that acts still raises its own approval card. Nothing here acts.
 */
object PlanSteps {
    const val RUN_INTRO = "Please do these steps in order, one at a time. Stop and tell me if one fails."
    const val MAX_STEPS = 8
    const val MAX_CHARS = 600

    private val PREFIX = Regex("^(?:plan first|plan it|make a plan|plan)\\s*:\\s*", RegexOption.IGNORE_CASE)
    private val FORCED_SEPS = Regex(
        "\\s*(?:;|\\n|,\\s*and then\\s+|,\\s*then\\s+|\\s+and then\\s+|,\\s*after that,?\\s+|,\\s*and finally\\s+|\\.\\s+|,\\s+)\\s*",
        RegexOption.IGNORE_CASE,
    )
    private val SEPS = Regex(
        "\\s*(?:;|\\n|,\\s*and then\\s+|,\\s*then\\s+|\\s+and then\\s+|\\.\\s+then\\s+|\\.\\s+next,?\\s+|,\\s*after that,?\\s+|\\.\\s+after that,?\\s+|,\\s*and finally\\s+|\\.\\s+finally,?\\s+)\\s*",
        RegexOption.IGNORE_CASE,
    )
    private val NUMBER = Regex("^\\d+[.)]\\s*")
    private val LEAD = Regex("^(?:and then|and|then|after that,?|next,?|finally,?|first,?)\\s+", RegexOption.IGNORE_CASE)
    private val TAIL = Regex("[\\s.,;!]+$")
    private val UNFINISHED = Regex("(?:,|;)\\s*(?:and\\s+)?then\\s*[.!]?$", RegexOption.IGNORE_CASE)
    private val QUESTION = Regex("\\?\\s*$")

    /** The steps in [text], or null for "not a plan, send it as it is". */
    fun steps(text: String?): List<String>? {
        var t = text.orEmpty().trim()
        if (t.isEmpty() || t.length > MAX_CHARS || t.contains("```")) return null
        var forced = false
        PREFIX.find(t)?.let { forced = true; t = t.substring(it.value.length).trim() }
        if (!forced && QUESTION.containsMatchIn(t)) return null
        val parts = t.split(if (forced) FORCED_SEPS else SEPS)
        val out = mutableListOf<String>()
        for (raw in parts) {
            var s = raw.trim()
            s = s.replaceFirst(NUMBER, "")
            s = s.replaceFirst(LEAD, "")
            s = s.replace(TAIL, "").trim()
            if (s.isEmpty()) continue
            out += s.substring(0, 1).uppercase() + s.substring(1)
        }
        if (UNFINISHED.containsMatchIn(t)) return null
        if (out.size < 2 || out.size > MAX_STEPS) return null
        return out
    }

    /** The one typed message the Run button sends. */
    fun runText(steps: List<String>): String {
        val kept = steps.map { it.trim() }.filter { it.isNotEmpty() }
        return RUN_INTRO + "\n" + kept.mapIndexed { i, s -> "${i + 1}. $s" }.joinToString("\n")
    }
}
