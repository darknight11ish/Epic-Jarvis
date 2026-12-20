package com.jarvis.client.data

import com.jarvis.client.localai.PhoneLocalCommands
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.time.ZoneId

/**
 * The phone notification digest (2026-12-13): counts and app names only, the
 * last day only, whole sentences only in chat, and a daily note that is off
 * until the owner turns it on.
 */
class NotificationDigestTest {

    private val now = 1_800_000_000_000L
    private val hour = 60L * 60L * 1000L

    private fun n(pkg: String, label: String, agoMs: Long, text: String = "secret words") =
        CapturedNotification("$pkg-$agoMs", pkg, label, "title", text, now - agoMs)

    @Test
    fun groupsTheLastDayByAppMostFirst() {
        val groups = NotificationDigest.group(
            listOf(
                n("com.mail", "Mail", 1 * hour),
                n("com.mail", "Mail", 2 * hour),
                n("com.chat", "Chat", 3 * hour),
                n("com.mail", "Mail", 30 * hour), // older than a day: left out
            ),
            now,
        )
        assertEquals(listOf("Mail" to 2, "Chat" to 1), groups.map { it.label to it.count })
        assertEquals("3 notifications from 2 apps", NotificationDigest.headline(groups))
    }

    @Test
    fun neverRepeatsWhatANotificationSaid() {
        val groups = NotificationDigest.group(listOf(n("com.mail", "Mail", hour, "my bank code")), now)
        val all = NotificationDigest.chatLine(true, groups) +
            NotificationDigest.noteTitle(groups) + NotificationDigest.noteBody(groups)
        assertFalse(all.contains("my bank code"))
        assertFalse(all.contains("title"))
        assertTrue(all.contains("Mail 1"))
    }

    @Test
    fun namesFourAppsAndCountsTheRest() {
        val items = (1..6).map { n("com.app$it", "App$it", it * hour) }
        val list = NotificationDigest.appList(NotificationDigest.group(items, now))
        assertTrue(list, list.endsWith("and 2 more apps"))
        assertEquals(4, Regex("App\\d").findAll(list).count())
    }

    @Test
    fun offAndEmptySayWhatIsTrue() {
        assertEquals(NotificationDigest.OFF_LINE, NotificationDigest.chatLine(false, emptyList()))
        assertEquals(NotificationDigest.NOTHING_LINE, NotificationDigest.chatLine(true, emptyList()))
    }

    @Test
    fun theNextRunIsAlwaysInTheFuture() {
        val zone = ZoneId.of("America/Los_Angeles")
        for (time in NotificationDigest.Time.entries) {
            val delay = NotificationDigest.delayUntil(time, now, zone)
            assertTrue(delay > 0)
            assertTrue(delay <= 24L * hour)
        }
        assertEquals(NotificationDigest.Time.EVENING, NotificationDigest.Time.fromWire(null))
        assertEquals(NotificationDigest.Time.MORNING, NotificationDigest.Time.fromWire("morning"))
    }

    @Test
    fun chatHearsWholeSentencesOnly() {
        val c = NotificationDigestCommand
        assertEquals(NotificationDigestCommand.Ask.SHOW, c.command("What did I miss on my phone?"))
        assertEquals(NotificationDigestCommand.Ask.SHOW, c.command("hey atlas, show my notification digest"))
        assertEquals(NotificationDigestCommand.Ask.DAILY_ON, c.command("Turn on the daily digest please"))
        assertEquals(NotificationDigestCommand.Ask.DAILY_OFF, c.command("can you turn off the daily digest"))
        assertEquals(NotificationDigestCommand.Ask.DAILY_STATE, c.command("is the daily digest on?"))
        assertEquals(NotificationDigestCommand.Ask.MORNING, c.command("send the daily digest in the morning"))
        assertEquals(NotificationDigestCommand.Ask.EVENING, c.command("move my daily digest to the evening"))
        for (q in listOf(
            "what did I miss in the meeting",
            "turn on notifications",
            "summarize my email",
            "tell me about the daily digest feature in other apps",
            "",
        )) assertNull(q, c.command(q))
    }

    @Test
    fun thePhoneAnswersTheseSoTheyWorkWithThePcOff() {
        assertTrue(PhoneLocalCommands.matches("what did I miss on my phone"))
        assertTrue(PhoneLocalCommands.matches("turn on the daily digest"))
    }

    @Test
    fun theWorkerReadsTheSameSwitchClientSettingsKeeps() {
        val src = File("src/main/java/com/jarvis/client/data/ClientSettings.kt").readText()
        assertTrue(src.contains("const val PREFS = \"jarvis_client\""))
        assertTrue(src.contains("const val KEY_PHONE_NOTIFICATIONS = \"phone_notifications\""))
        val note = File("src/main/java/com/jarvis/client/service/NotificationDigestNote.kt").readText()
        assertTrue(note.contains("CLIENT_PREFS = \"jarvis_client\""))
        assertTrue(note.contains("KEY_PHONE_NOTIFICATIONS = \"phone_notifications\""))
        // Off by default, never mirrored to a watch, never an exact alarm.
        assertTrue(note.contains("getBoolean(KEY_ON, false)"))
        assertFalse(note.contains("setLocalOnly(false)"))
        assertFalse(note.contains("setExact"))
    }
}
