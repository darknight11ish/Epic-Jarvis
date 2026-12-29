package com.jarvis.client.widget

import com.jarvis.client.net.LifeLog

/**
 * What the one-tap Habits home-screen widget draws (2026-12-11, Streak step 2),
 * as plain decisions with no Android types so they can be tested on the JVM.
 *
 * The rules, and why:
 *  - **The home screen is public.** Under App lock or "Hide memory lists and chat history" the
 *    widget draws one sentence and no habit names, no count and no buttons - a bystander must not
 *    read the owner's habits, and must not be able to tick them either.
 *  - **Buttons only on a live link.** A tick changes the PC's list, so (rule 4) it is held while
 *    the event stream is stale or the link is down; the widget then says so and offers the app.
 *  - **It shows the habits still to do**, at most [MAX_ROWS], each with one Done button. A done
 *    habit has no button, so a second tap cannot happen from here.
 *  - A count of ticked habits, never a verdict.
 */
internal object HabitsWidgetRules {

    const val MAX_ROWS = 3
    const val TITLE = "Habits"

    enum class State { NOT_STARTED, NOT_PAIRED, HIDDEN, STALE, TIMED_OUT, FAILED, OFF, EMPTY, CONTENT }

    data class Row(val id: String, val text: String)

    /** [done] of [total] active habits are ticked today; [rows] are the ones still to do. */
    data class Plan(val state: State, val done: Int, val total: Int, val rows: List<Row>)

    fun plan(
        ready: Boolean,
        paired: Boolean,
        hidden: Boolean,
        live: Boolean,
        read: WidgetStates.Read,
        missing: Boolean,
        view: LifeLog.HabitsView?,
        today: String,
    ): Plan {
        val state = when {
            !ready -> State.NOT_STARTED
            !paired -> State.NOT_PAIRED
            hidden -> State.HIDDEN
            !live -> State.STALE
            read == WidgetStates.Read.TIMED_OUT -> State.TIMED_OUT
            missing -> State.OFF
            read != WidgetStates.Read.CONTENT || view == null -> State.FAILED
            view.habits.none { it.active } -> State.EMPTY
            else -> State.CONTENT
        }
        if (state != State.CONTENT || view == null) return Plan(state, 0, 0, emptyList())
        val active = view.habits.filter { it.active }
        val todo = active.filter { today !in it.doneDays }
        return Plan(
            state = state,
            done = active.size - todo.size,
            total = active.size,
            rows = todo.take(MAX_ROWS).map { Row(it.id, it.text) },
        )
    }

    /** The two lines a state with no list says: what is wrong, then what to do. */
    fun words(state: State, justPhone: Boolean = false): Pair<String, String> = when (state) {
        State.NOT_STARTED -> "Atlas could not start" to "Tap to open the app."
        State.NOT_PAIRED -> if (justPhone) {
            com.jarvis.client.offline.PhoneOnlyWords.WIDGET_NEEDS_PC to com.jarvis.client.offline.PhoneOnlyWords.WIDGET_TAP
        } else {
            "Not paired yet" to "Tap to set up Atlas."
        }
        State.HIDDEN -> "Habits are hidden" to "Open Atlas to see them."
        State.STALE -> "Not up to date" to "Open Atlas to catch up."
        State.TIMED_OUT -> "Could not reach your PC" to "Tap to open Atlas."
        State.FAILED -> "Could not read your habits" to "Tap to open Atlas."
        State.OFF -> "Your PC has no habit check-ins yet" to "Update the backend on the PC."
        State.EMPTY -> "No habits yet" to "Add one in Atlas."
        State.CONTENT -> "" to ""
    }

    /**
     * How many habits still to do are not on screen when [shown] rows are drawn.
     * Counted from all of them, not from [Plan.rows], which holds [MAX_ROWS] at most.
     */
    fun more(plan: Plan, shown: Int): Int = (plan.total - plan.done - shown).coerceAtLeast(0)

    fun countLine(done: Int, total: Int): String = "$done of $total done today"

    const val ALL_DONE = "All done today."
}
