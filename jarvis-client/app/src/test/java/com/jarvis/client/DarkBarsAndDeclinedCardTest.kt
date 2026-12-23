package com.jarvis.client

import org.junit.Assert.assertTrue
import org.junit.Test

/** Two phone bugs from the field test of 2026-12-22, pinned in the source. */
class DarkBarsAndDeclinedCardTest {

    private val root = "jarvis-client/app/src/main/java/com/jarvis/client/"

    @Test
    fun the_system_bars_are_dark_whatever_the_phone_is_set_to() {
        val main = SourceFile.read(root + "MainActivity.kt")
        assertTrue(main.contains("statusBarStyle = SystemBarStyle.dark("))
        assertTrue(main.contains("navigationBarStyle = SystemBarStyle.dark("))
    }

    @Test
    fun an_answer_that_fails_after_a_no_says_the_card_was_declined() {
        val chat = SourceFile.read(root + "net/ChatSession.kt")
        assertTrue(chat.contains("if (result.word == \"denied\") cardDenied = true"))
        assertTrue(chat.contains("PlainErrors.shown(\"pc_said\", DECLINED_THEN_FAILED"))
    }
}
