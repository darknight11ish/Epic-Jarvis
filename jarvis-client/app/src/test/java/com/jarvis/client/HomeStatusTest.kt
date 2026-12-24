package com.jarvis.client

import com.jarvis.client.ui.screens.HomeStatus
import com.jarvis.client.ui.screens.HomeStatus.Kind
import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class HomeStatusTest {
    @Test
    fun theNoticeLeadsAndNothingIsDropped() {
        assertEquals(Kind.entries.toList(), HomeStatus.order(true, true, true, true, true, chatOnly = false, trusted = true))
        assertEquals(
            listOf(Kind.NOTICE, Kind.LOCKDOWN, Kind.APPROVALS_OFF),
            HomeStatus.order(true, true, true, true, true, chatOnly = true),
        )
        assertEquals(emptyList<Kind>(), HomeStatus.order(false, false, false, false, false, false))
        assertEquals("2 more", HomeStatus.more(3, open = false))
        assertEquals("Show less", HomeStatus.more(3, open = true))
    }

    @Test
    fun approvalCardsAndTheStopButtonStayOutOfIt() {
        val screen = File("src/main/java/com/jarvis/client/ui/screens/HomeScreen.kt").readText()
        assertTrue(screen.contains("item(key = \"stop-everything\") { StopEverythingPlate(actions) }"))
        assertTrue(screen.contains("items(state.pending, key = { it.id })"))
        val status = screen.substringAfter("private fun HomeStatusBlock(").substringBefore("\n}\n")
        assertTrue(!status.contains("Approval") || status.contains("ApprovalsOffPlate"))
        assertTrue(!status.contains("StopEverything"))
    }
}
