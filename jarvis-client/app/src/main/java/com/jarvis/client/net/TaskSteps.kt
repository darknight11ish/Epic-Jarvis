package com.jarvis.client.net

/**
 * The step view (the owner's "yes, build the step-by-step progress view in
 * both apps", 2026-12-23): a long task as plain-words steps, with the current
 * one marked, instead of a log of tools.
 *
 * Built only from what already reaches the phone: a `step` event's tool NAME
 * and whether it worked, a device step's number and fixed word, the waiting
 * card's title, and - when something has one - a plan's list of tools. No
 * argument, result, screen content or typed text ever gets here.
 *
 * The same rules as the desktop's `src/task-steps.js`; both run
 * `task-steps-cases.json`. Pure, no Android.
 */
object TaskSteps {

    /** At most this many finished rows; the rest are counted in one line. */
    const val DONE_MOST = 4

    const val UNKNOWN_COUNT = "Number of steps not known yet"
    const val FINISHED = "Finished"
    const val REVIEW = "Review"
    const val DETAILS = "Details"

    enum class Mark(val glyph: String) { DONE("✓"), CURRENT("●"), WAITING("●"), TODO("○") }

    data class Row(val mark: Mark, val text: String, val review: Boolean = false)

    data class View(
        val title: String,
        val count: String,
        val earlier: Int,
        val rows: List<Row>,
        val problem: String?,
        val changed: String?,
    ) {
        /** The step it is on, for a one-line place (the small pill). */
        val now: String? get() = rows.lastOrNull { it.mark == Mark.CURRENT || it.mark == Mark.WAITING }?.text

        val earlierLine: String?
            get() = if (earlier == 0) null else "$earlier earlier " + if (earlier == 1) "step" else "steps"
    }

    /** One log entry: a tool event, or a device step. */
    data class Event(
        val phase: String? = null,
        val tool: String? = null,
        val ok: Boolean = true,
        val device: ActivityPanel.Progress? = null,
    )

    /** A list of tools the PC means to use, and which one it is on (from 0). */
    data class Plan(val tools: List<String>, val at: Int)

    /** [finished, happening now, still to do] for a tool. Never its id. */
    fun words(tool: String): List<String> =
        StepPlain.WORDS[tool] ?: if (tool.startsWith("github_")) StepPlain.GITHUB else StepPlain.OTHER

    private fun cap(s: String) = s.replaceFirstChar { it.uppercaseChar() }

    /** "Plan changed: ..." when the list of steps is not what it was, else null. */
    fun planChange(before: List<String>?, after: List<String>): String? {
        if (before == null || before == after) return null
        fun minus(a: List<String>, b: List<String>): List<String> {
            val left = b.toMutableList()
            return a.filter { !left.remove(it) }
        }
        fun list(tools: List<String>) = tools.joinToString(", ") { words(it)[2] }
        val added = minus(after, before)
        val removed = minus(before, after)
        val parts = listOfNotNull(
            added.takeIf { it.isNotEmpty() }?.let { "added: " + list(it) },
            removed.takeIf { it.isNotEmpty() }?.let { "removed: " + list(it) },
        )
        return "Plan changed: " + parts.joinToString("; ").ifEmpty { "the order is different" }
    }

    private class Call(val tool: String, var done: Boolean)

    private class Folded(
        val calls: List<Call>,
        val failed: Map<String, Int>,
        val refused: Set<String>,
    )

    private fun fold(log: List<Event>): Folded {
        val calls = mutableListOf<Call>()
        val failed = LinkedHashMap<String, Int>()
        val refused = LinkedHashSet<String>()
        for (e in log) {
            val tool = e.tool ?: continue
            val i = calls.indexOfLast { it.tool == tool && !it.done }
            when (e.phase) {
                "tool_started" -> calls += Call(tool, false)
                "tool_finished" -> if (!e.ok) {
                    if (i >= 0) calls.removeAt(i)
                    // A refused tool also reports "finished, not ok": one problem, not two.
                    if (i >= 0 || tool !in refused) failed[tool] = (failed[tool] ?: 0) + 1
                } else {
                    if (i >= 0) calls[i].done = true else calls += Call(tool, true)
                    // It worked in the end, so it is no longer a problem.
                    failed.remove(tool)
                    refused.remove(tool)
                }
                "tool_refused" -> {
                    if (i >= 0) calls.removeAt(i)
                    refused += tool
                }
            }
        }
        return Folded(calls, failed, refused)
    }

    private fun problemLine(f: Folded): String? {
        val parts = f.failed.map { (tool, n) ->
            "couldn't " + words(tool)[2] + if (n > 1) " (tried $n times)" else ""
        } + f.refused.filter { it !in f.failed }.map { "not allowed to " + words(it)[2] }
        return parts.takeIf { it.isNotEmpty() }?.joinToString("; ", prefix = "Problem: ")
    }

    private val RESEARCH =
        setOf("web_search", "read_web", "read_web_page", "read_web_pages", "web_archive", "product_check")

    private fun titleFor(log: List<Event>, device: ActivityPanel.Progress?): String = when {
        log.any { it.tool?.startsWith("github_") == true } -> "GitHub work"
        log.any { it.tool in RESEARCH } -> "Research"
        device != null ->
            if (device.where == ActivityPanel.Where.PHONE) "Working on your phone" else "Working on your PC"
        else -> "Working on your request"
    }

    /**
     * The view, or null when there is nothing with steps to show (a plain chat
     * answer, or a card with no tool run behind it). [card] is the waiting
     * card's title, or null.
     */
    fun view(
        log: List<Event>,
        busy: Boolean,
        paused: Boolean = false,
        card: String? = null,
        title: String? = null,
        plan: Plan? = null,
        before: List<String>? = null,
    ): View? {
        val devices = log.mapNotNull { it.device }
        val device = devices.lastOrNull()
        val live = busy || card != null
        val folded = fold(log)
        var rows = mutableListOf<Row>()
        var count = if (live) UNKNOWN_COUNT else FINISHED
        fun doing(tool: String) =
            Row(Mark.CURRENT, if (paused) "Paused: " + words(tool)[2] else words(tool)[1])
        fun waiting(what: String) = Row(Mark.WAITING, "Waiting for your OK: $what", review = true)

        if (plan != null && plan.tools.isNotEmpty()) {
            val n = plan.tools.size
            val at = plan.at.coerceIn(0, n)
            count = if (at >= n) FINISHED else "Step ${at + 1} of $n"
            plan.tools.forEachIndexed { i, tool ->
                rows += when {
                    i < at -> Row(Mark.DONE, words(tool)[0])
                    i == at -> if (card != null) waiting(words(tool)[2]) else doing(tool)
                    else -> Row(Mark.TODO, cap(words(tool)[2]))
                }
            }
        } else if (device != null) {
            fun said(d: ActivityPanel.Progress) = cap(d.action) + (d.where?.let { " · " + it.label } ?: "")
            devices.dropLast(1).forEach { rows += Row(Mark.DONE, said(it)) }
            count = "Step ${device.step} of ${device.of}"
            rows += when {
                card != null -> waiting(device.action)
                busy -> Row(Mark.CURRENT, (if (paused) "Paused: " else "") + said(device))
                else -> Row(Mark.DONE, said(device))
            }
            val left = device.of - device.step
            if (live && left > 0) rows += Row(Mark.TODO, if (left == 1) "1 more step" else "$left more steps")
        } else {
            if (folded.calls.isEmpty() && folded.failed.isEmpty() && folded.refused.isEmpty()) return null
            // The same thing done several times in a row is one line.
            val done = mutableListOf<Pair<String, Int>>()
            for (c in folded.calls.filter { it.done }) {
                val last = done.lastOrNull()
                if (last != null && last.first == c.tool) done[done.lastIndex] = c.tool to last.second + 1
                else done += c.tool to 1
            }
            done.forEach { (tool, times) ->
                rows += Row(Mark.DONE, words(tool)[0] + if (times > 1) " ($times times)" else "")
            }
            val current = folded.calls.lastOrNull { !it.done }
            when {
                card != null -> rows += waiting(current?.let { words(it.tool)[2] } ?: card)
                busy && current != null -> rows += doing(current.tool)
                busy -> rows += Row(Mark.CURRENT, if (paused) "Paused" else "Working out the next step")
            }
        }

        val earlier = maxOf(0, rows.count { it.mark == Mark.DONE } - DONE_MOST)
        if (earlier > 0) {
            var drop = earlier
            rows = rows.filterNot { it.mark == Mark.DONE && drop-- > 0 }.toMutableList()
        }
        return View(
            title = title ?: titleFor(log, device),
            count = count,
            earlier = earlier,
            rows = rows,
            problem = problemLine(folded),
            changed = plan?.let { planChange(before, it.tools) },
        )
    }

    /**
     * The view from the phone's own activity log: this run's entries only,
     * and only while it runs, a card waits, or it ended a moment ago.
     */
    fun of(
        log: List<ActivityPanel.Entry>,
        run: ActivityPanel.Run?,
        activity: com.jarvis.client.Activity,
        card: String?,
        nowMs: Long,
    ): View? {
        val busy = ActivityPanel.busy(activity)
        if (run == null || (card == null && !busy && !ActivityPanel.pillShown(run, nowMs))) return null
        val events = log.filter { it.atMs >= run.startedMs }.mapNotNull { e ->
            when (e.kind) {
                ActivityPanel.Kind.DEVICE -> e.progress?.let { Event(device = it) }
                ActivityPanel.Kind.TOOL -> Event(e.phase, e.tool, e.ok != false)
                else -> null
            }
        }
        return view(events, busy, activity == com.jarvis.client.Activity.PAUSED, card)
    }

    /** The lines for the panel over other apps; with App lock, the status alone. */
    fun overlayLines(chip: ActivityPanel.Chip, view: View, locked: Boolean): List<String> {
        if (locked) return listOf(chip.text, ActivityPanel.LOCKED_LINE)
        return listOfNotNull(chip.text, view.title + " · " + view.count, view.earlierLine) +
            view.rows.map { it.mark.glyph + " " + it.text } +
            listOfNotNull(view.changed, view.problem)
    }
}
