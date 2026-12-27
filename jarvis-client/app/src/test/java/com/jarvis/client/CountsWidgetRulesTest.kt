package com.jarvis.client

import com.jarvis.client.widget.CountsWidgetRules
import com.jarvis.client.widget.WidgetStates.Approval
import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class CountsWidgetRulesTest {

    @Test
    fun `the waiting line is a number, and unknown is not nothing`() {
        assertEquals("1 waiting for your yes", CountsWidgetRules.waiting(Approval.CARD, 1))
        assertEquals("3 waiting for your yes", CountsWidgetRules.waiting(Approval.CARD, 3))
        assertEquals("Nothing waiting", CountsWidgetRules.waiting(Approval.EMPTY, 0))
        assertEquals("Open Atlas to check", CountsWidgetRules.waiting(Approval.NOT_STARTED, 0))
    }

    @Test
    fun `the day's count is left out when hidden or unknown`() {
        assertNull(CountsWidgetRules.events(3, hidden = true))
        assertNull(CountsWidgetRules.events(null, hidden = false))
        assertEquals("No events today", CountsWidgetRules.events(0, hidden = false))
        assertEquals("2 events today", CountsWidgetRules.events(2, hidden = false))
    }

    @Test
    fun `only the counts widget may go on the lock screen`() {
        val res = listOf("src/main/res", "app/src/main/res", "jarvis-client/app/src/main/res")
            .map(::File).first { File(it, "xml").isDirectory }
        val infos = File(res, "xml").listFiles().orEmpty()
            .filter { it.name.startsWith("widget_") && it.name != "widget_counts_info.xml" }
        assertTrue("the widgets were not found", infos.size >= 10)
        val comment = Regex("<!--.*?-->", RegexOption.DOT_MATCHES_ALL)
        fun body(file: File) = file.readText().replace(comment, "").replace(Regex("\\s+"), " ").trim()
        for (info in infos) {
            val v36 = File(res, "xml-v36/${info.name}")
            assertTrue("${info.name} has no Android 16 copy that keeps it off the lock screen", v36.isFile)
            assertEquals(
                "${info.name}: the two copies must differ only in the lock screen",
                body(info).replace("\"home_screen\"", "\"home_screen|not_keyguard\""),
                body(v36),
            )
        }
    }
}
