package com.jarvis.client.widget

import com.jarvis.client.data.TileAction
import com.jarvis.client.net.JarvisWidgets
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class WidgetFitTest {
    @Test
    fun aShortApprovalWidgetDropsDetailBeforeButtons() {
        assertEquals(0, WidgetFit.approvalDetailLines(110f, 1f, hasMore = true))
        assertTrue(WidgetFit.approvalDetailLines(200f, 1f, hasMore = true) >= 2)
        // Larger text leaves room for fewer lines.
        assertTrue(
            WidgetFit.approvalDetailLines(170f, 1.3f, hasMore = false) <
                WidgetFit.approvalDetailLines(170f, 1f, hasMore = false),
        )
    }

    @Test
    fun rowsFollowTheHeightAndLeaveRoomForTheMoreLine() {
        assertEquals(1, WidgetFit.habitRows(6, 110f, 1f))
        assertEquals(6, WidgetFit.habitRows(6, 300f, 1f))
        assertEquals(3, WidgetFit.eventRows(3, 130f, 1f))
        assertEquals(1, WidgetFit.eventRows(3, 40f, 1f))
    }

    @Test
    fun aSmallCustomWidgetKeepsStopAndShortensItsList() {
        val buttons = listOf(TileAction.FOCUS, TileAction.TIMER, TileAction.STOP_EVERYTHING)
            .map { JarvisWidgets.Block.Button(it) }
        val list = JarvisWidgets.Block.Items(
            "To do", List(6) { "item $it" to "" }, 0, "", "", private = false, hidden = false,
        )
        val small = WidgetFit.board(JarvisWidgets.Board(null, listOf(list), buttons), 110f, 1f, named = false)
        assertEquals(TileAction.STOP_EVERYTHING, small.buttons.first().action)
        assertEquals(2, small.buttons.size)
        val kept = small.blocks.single() as JarvisWidgets.Block.Items
        assertEquals(6, kept.items.size + kept.more)
        assertTrue(kept.items.size < 6)

        val large = WidgetFit.board(JarvisWidgets.Board(null, listOf(list), buttons), 400f, 1f, named = false)
        assertEquals(buttons, large.buttons)
        assertEquals(listOf<JarvisWidgets.Block>(list), large.blocks)
    }
}
