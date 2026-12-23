package com.jarvis.client.widget

import com.jarvis.client.net.JarvisWidgets

/**
 * What fits in a home-screen widget of a given size. A launcher cuts off
 * whatever does not fit - half a row, or the buttons - so each widget asks
 * here first. Pure numbers in dp; [fontScale] is the phone's text size.
 */
object WidgetFit {

    private const val LINE = 17f
    private const val SMALL_LINE = 15f
    private const val HEADER = 26f
    private const val HABIT_ROW = 32f
    private const val EVENT_ROW = 19f
    private const val BUTTON_ROW = 36f

    /** A short widget gives up some of its edge instead of a row. */
    fun paddingDp(heightDp: Float): Int = if (heightDp < 130f) 8 else 12

    /** The height left inside the padding, in "normal text size" dp. */
    private fun room(heightDp: Float, fontScale: Float): Float =
        ((heightDp - 2 * paddingDp(heightDp)) / fontScale.coerceAtLeast(1f)).coerceAtLeast(0f)

    /** Lines of detail under the approval headline: the buttons come first. */
    fun approvalDetailLines(heightDp: Float, fontScale: Float, hasMore: Boolean): Int {
        // Label, headline and the button row are always drawn.
        val fixed = SMALL_LINE + 4f + LINE + 2f + BUTTON_ROW + if (hasMore) SMALL_LINE else 0f
        return ((room(heightDp, fontScale) - fixed) / SMALL_LINE).toInt().coerceIn(0, 4)
    }

    /**
     * How many of [total] rows to draw, keeping a line for "+N more" when some
     * are left out. Never less than one.
     */
    private fun rows(total: Int, roomDp: Float, rowDp: Float): Int {
        val all = (roomDp / rowDp).toInt()
        if (total <= all) return total
        return ((roomDp - SMALL_LINE) / rowDp).toInt().coerceAtLeast(1).coerceAtMost(total)
    }

    fun habitRows(total: Int, heightDp: Float, fontScale: Float): Int =
        rows(total, room(heightDp, fontScale) - HEADER, HABIT_ROW)

    fun eventRows(total: Int, heightDp: Float, fontScale: Float): Int =
        rows(total, room(heightDp, fontScale) - HEADER, EVENT_ROW)

    /**
     * A custom widget cut to what its height holds. Buttons are kept first (two
     * to a row), with "Stop everything" never the one dropped; then blocks in
     * order, a list losing items into its "more" count before it is dropped.
     */
    fun board(board: JarvisWidgets.Board, heightDp: Float, fontScale: Float, named: Boolean): JarvisWidgets.Board {
        var left = room(heightDp, fontScale)
        val buttonRows = (board.buttons.size + 1) / 2
        // Leave room above the buttons for a list's heading and one item, when
        // there is anything to show there at all.
        val content = if (named || board.big != null || board.blocks.isNotEmpty()) 2 * SMALL_LINE else 0f
        val keptRows = ((left - content) / BUTTON_ROW).toInt().coerceIn(minOf(1, buttonRows), buttonRows)
        val buttons = if (keptRows >= buttonRows) {
            board.buttons
        } else {
            board.buttons
                .sortedByDescending { it.action.wire == "stop_everything" }
                .take(keptRows * 2)
        }
        left -= keptRows * BUTTON_ROW
        if (named) left -= LINE + 3f
        var big = board.big
        if (big != null) {
            val need = SMALL_LINE + 37f + if (big.note.isNotEmpty()) SMALL_LINE else 0f
            if (left < SMALL_LINE + 37f) big = null else left -= need
        }
        val kept = mutableListOf<JarvisWidgets.Block>()
        for (block in board.blocks) {
            val fitted = fit(block, left) ?: break
            kept += fitted
            left -= height(fitted) + 3f
        }
        return JarvisWidgets.Board(big, kept, buttons)
    }

    private fun height(b: JarvisWidgets.Block): Float {
        fun note(text: String) = if (text.isNotEmpty()) SMALL_LINE else 0f
        return when (b) {
            is JarvisWidgets.Block.Title -> LINE
            is JarvisWidgets.Block.Count -> LINE + note(b.note)
            is JarvisWidgets.Block.Items ->
                SMALL_LINE + b.items.size * SMALL_LINE + (if (b.more > 0) SMALL_LINE else 0f) +
                    (if (b.items.isEmpty() && b.note.isEmpty()) note(b.empty) else 0f) + note(b.note)
            is JarvisWidgets.Block.Progress -> SMALL_LINE + 4f + note(b.note)
            is JarvisWidgets.Block.Button -> 0f
        }
    }

    /** [b] if it fits in [left], a shorter list if that does, else null. */
    private fun fit(b: JarvisWidgets.Block, left: Float): JarvisWidgets.Block? {
        if (height(b) <= left) return b
        if (b !is JarvisWidgets.Block.Items) return null
        for (keep in b.items.size - 1 downTo 1) {
            val shorter = b.copy(items = b.items.take(keep), more = b.more + b.items.size - keep)
            if (height(shorter) <= left) return shorter
        }
        return null
    }
}
