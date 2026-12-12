package com.jarvis.client

import com.jarvis.client.ui.screens.MoreMenuWords
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * "Chat only" (the owner's ask of 2026-12-11): full-screen chat that keeps the
 * box and the More menu and hides the face, tabs and cards. Source pins, because
 * the screen itself needs a device: they hold the two things that must not move -
 * the safety pieces stay, and there is always a way back.
 */
class ChatOnlyModeTest {
    private val home by lazy {
        SourceFile.read("jarvis-client/app/src/main/java/com/jarvis/client/ui/screens/HomeScreen.kt")
    }

    @Test fun theWordsSayWhatStaysAndHowToGetBack() {
        assertTrue(MoreMenuWords.CHAT_ONLY_DETAIL.contains("status line"))
        assertTrue(MoreMenuWords.CHAT_ONLY_DETAIL.contains("approvals"))
        assertTrue(MoreMenuWords.CHAT_ONLY_EXIT.isNotBlank())
    }

    @Test fun theMoreMenuOffersItAndTheWayBackIsDrawn() {
        assertTrue(home.contains("MoreMenuWords.CHAT_ONLY,"))
        assertTrue(home.contains("MoreMenuWords.CHAT_ONLY_EXIT"))
        assertTrue(home.contains("var chatOnly by rememberSaveable"))
    }

    @Test fun theStatusLineIsNeverHiddenByIt() {
        val statusCall = home.substringAfter("        StatusLine(\n").substringBefore(")\n")
        assertTrue(!statusCall.contains("chatOnly"))
    }
}
