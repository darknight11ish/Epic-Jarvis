package com.jarvis.client

import com.jarvis.client.net.PhoneRing
import com.jarvis.client.net.Schedule
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * Timers, alarms and reminders on the phone's own alarms (2026-12-24). The
 * rules run here; Android's alarms themselves cannot, so the last tests read
 * the source and the manifest.
 */
class PhoneRingTest {

    private val a = "s000000000a"
    private val b = "s000000000b"
    private val c = "s000000000c"

    private fun view(jobs: String, now: Long = 1_000_000L, wentOff: String = ""): Schedule.View =
        Schedule.parse(
            Json.parseToJsonElement(
                """{"now":$now,"jobs":[$jobs],"todo":[],"went_off":[$wentOff]}""",
            ) as JsonObject,
        )!!

    private fun job(id: String, kind: String, due: Long?, state: String = "active", more: String = "") =
        """{"id":"$id","kind":"$kind","text":"tea","state":"$state","due":$due$more}"""

    private val nowMs = 1_000_000_000L

    @Test
    fun `only active timers, alarms and reminders still ahead are set`() {
        val v = view(
            listOf(
                job(a, "alarm", 1_000_600),
                job(b, "reminder", 999_000),
                job(c, "timer", 1_000_100, state = "paused"),
                job("s000000000d", "tellme", 1_000_100),
                job("s000000000e", "alarm", 1_000_100, state = "waiting"),
            ).joinToString(","),
        )
        val plan = PhoneRing.plan(v, nowMs, emptyList())
        assertEquals(listOf(a), plan.map { it.jobId })
        assertEquals(1_000_600_000L, plan.single().atMs)
    }

    @Test
    fun `a repeat brings the PC's later times with it`() {
        val v = view(job(a, "alarm", 1_000_600, more = ""","later":[1087000,1173400]"""))
        assertEquals(
            listOf(1_000_600.0, 1_087_000.0, 1_173_400.0),
            PhoneRing.plan(v, nowMs, emptyList()).map { it.due },
        )
    }

    @Test
    fun `a phone clock that disagrees moves the alarm, not the PC's number`() {
        val v = view(job(a, "alarm", 1_000_600))
        val e = PhoneRing.plan(v, nowMs + 60_000L, emptyList()).single()
        assertEquals(1_000_600.0, e.due, 0.0)
        assertEquals(1_000_660_000L, e.atMs)
        assertEquals("a small difference is no difference", 0L, PhoneRing.offsetMs(1_000_000.0, nowMs + 4_000L))
    }

    @Test
    fun `a deleted job is gone, and a snooze made here stays while the PC still lists its job`() {
        val here = PhoneRing.Entry(a, "alarm", 1_000_700.0, 1_000_700_000L, here = true)
        val fired = job(a, "alarm", null, state = "fired")
        assertEquals(listOf(here), PhoneRing.plan(view("", wentOff = fired), nowMs, listOf(here)))
        assertTrue(PhoneRing.plan(view(""), nowMs, listOf(here)).isEmpty())
        val pcSet = here.copy(here = false)
        assertTrue(PhoneRing.plan(view(""), nowMs, listOf(pcSet)).isEmpty())
    }

    @Test
    fun `the same time is never told twice, and the next one still is`() {
        val told = PhoneRing.remember(emptyList(), a, 1_000_600.0)
        assertTrue(PhoneRing.told(told, a, 1_000_600.0, null))
        assertFalse(PhoneRing.told(told, a, 1_087_000.0, null))
        assertFalse(PhoneRing.told(told, b, 1_000_600.0, null))
        // An older PC sends only when it noticed.
        assertTrue(PhoneRing.told(told, a, null, 1_000_605.0))
        assertFalse(PhoneRing.told(told, a, null, 1_087_001.0))
    }

    @Test
    fun `what the PC's event does after this phone already rang`() {
        val post = PhoneRing.PcNotice.POST
        val update = PhoneRing.PcNotice.UPDATE
        val skip = PhoneRing.PcNotice.SKIP
        assertEquals(post, PhoneRing.pcNotice(told = false, stillShowing = false, late = false, rings = true))
        assertEquals(update, PhoneRing.pcNotice(told = true, stillShowing = true, late = false, rings = false))
        // Stopped by the owner, heard late, or ringing: nothing more.
        assertEquals(skip, PhoneRing.pcNotice(told = true, stillShowing = false, late = false, rings = false))
        assertEquals(skip, PhoneRing.pcNotice(told = true, stillShowing = true, late = true, rings = false))
        assertEquals(skip, PhoneRing.pcNotice(told = true, stillShowing = true, late = false, rings = true))
    }

    @Test
    fun `hidden words are never in the notice, and survive storage when they are not`() {
        val v = view(job(a, "reminder", 1_000_600))
        val plan = PhoneRing.plan(v, nowMs, emptyList())
        val words = PhoneRing.decodeWords(PhoneRing.encodeWords(PhoneRing.words(v, emptyMap(), plan)))
        assertEquals("tea", PhoneRing.body(words[a], "reminder", private = false))
        assertEquals("Atlas: a reminder is due.", PhoneRing.body(words[a], "reminder", private = true))
        assertEquals("Atlas: a reminder is due.", PhoneRing.body(null, "reminder", private = false))
    }

    @Test
    fun `the copy reads back as it was written, and rubbish reads as empty`() {
        val entries = listOf(PhoneRing.Entry(a, "alarm", 1_000_600.5, 1_000_600_500L, here = true))
        assertEquals(entries, PhoneRing.decodeEntries(PhoneRing.encodeEntries(entries)))
        val shown = listOf(PhoneRing.Shown(a, 1_000_600.5))
        assertEquals(shown, PhoneRing.decodeShown(PhoneRing.encodeShown(shown)))
        assertTrue(PhoneRing.decodeEntries("nonsense").isEmpty())
        assertTrue(PhoneRing.decodeShown(null).isEmpty())
    }

    @Test
    fun `the times stored for before the first unlock hold no words`() {
        val stored = PhoneRing.encodeEntries(
            PhoneRing.plan(view(job(a, "reminder", 1_000_600)), nowMs, emptyList()),
        )
        assertFalse(stored, stored.contains("tea"))
    }

    private fun read(path: String): String =
        listOf(File(path), File("app/$path")).first { it.isFile }.readText()

    @Test
    fun `the manifest asks for the alarm permission and keeps the receiver closed`() {
        val manifest = read("src/main/AndroidManifest.xml")
        assertTrue(manifest.contains("android.permission.USE_EXACT_ALARM"))
        val receiver = manifest.substringAfter("android:name=\".service.PhoneAlarmReceiver\"")
            .substringBefore("</receiver>")
        assertTrue(receiver, receiver.contains("android:exported=\"false\""))
        assertTrue(receiver, receiver.contains("android:directBootAware=\"true\""))
        assertTrue(receiver, receiver.contains("android.intent.action.LOCKED_BOOT_COMPLETED"))
        // "My day" reminders are clock times, so these move their alarms.
        assertTrue(receiver, receiver.contains("android.intent.action.TIMEZONE_CHANGED"))
        assertTrue(receiver, receiver.contains("android.intent.action.TIME_SET"))
    }

    @Test
    fun `words stay out of the storage that opens before the unlock`() {
        val source = read("src/main/java/com/jarvis/client/service/PhoneAlarms.kt")
        val words = source.substringAfter("private fun words(").substringBefore("private fun unlocked(")
        assertFalse(words, words.contains("createDeviceProtectedStorageContext"))
        assertTrue(source.contains(".setContentText(Schedule.lockScreen(kind))"))
    }
}
