package com.jarvis.client.widget

/**
 * The words on the "Atlas counts" widget, the one Atlas widget allowed on the
 * lock screen (the owner's pick of 2026-12-27: how many things wait, never the
 * words). Pure, so `CountsWidgetRulesTest` runs it on a plain JVM.
 */
object CountsWidgetRules {

    /** The waiting line. [state] is the approvals widget's own reading of the queue. */
    fun waiting(state: WidgetStates.Approval, count: Int): String = when (state) {
        WidgetStates.Approval.CARD ->
            if (count == 1) "1 waiting for your yes" else "$count waiting for your yes"
        WidgetStates.Approval.EMPTY -> "Nothing waiting"
        // Not known is never "nothing".
        else -> "Open Atlas to check"
    }

    /**
     * Today's event count, or null to leave the line out: not known, or App
     * lock or hidden lists are on (the calendar widget's own rule - a count
     * still tells someone about the day).
     */
    fun events(count: Int?, hidden: Boolean): String? = when {
        hidden || count == null -> null
        count == 0 -> "No events today"
        count == 1 -> "1 event today"
        else -> "$count events today"
    }
}
