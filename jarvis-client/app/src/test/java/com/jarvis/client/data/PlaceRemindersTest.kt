package com.jarvis.client.data

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * Place reminders (2026-12-12): saved on this phone, read back safely, and
 * gone off only on the crossing the owner chose. Nothing here talks to the PC.
 */
class PlaceRemindersTest {

    private fun shop(repeat: Boolean = false, onArrive: Boolean = true) = PlaceReminder(
        id = "a1", what = "buy milk", place = "the grocery store",
        lat = 47.6097, lon = -122.3422, radiusM = 250, onArrive = onArrive, repeat = repeat,
    )

    @Test
    fun a_saved_list_reads_back_the_same() {
        val list = listOf(shop(), shop(repeat = true, onArrive = false).copy(id = "b2"))
        assertEquals(list, PlaceReminders.decode(PlaceReminders.encode(list)))
    }

    @Test
    fun a_list_that_cannot_be_read_is_empty_and_bad_rows_are_dropped() {
        assertTrue(PlaceReminders.decode(null).isEmpty())
        assertTrue(PlaceReminders.decode("not json").isEmpty())
        val odd = PlaceReminders.encode(listOf(shop(), shop().copy(id = "x", lat = 123.0), shop().copy(id = "y", radiusM = 7)))
        assertEquals(listOf("a1"), PlaceReminders.decode(odd).map { it.id })
    }

    @Test
    fun the_problems_are_said_in_plain_words() {
        assertNull(PlaceReminders.problem("buy milk", "store", 47.0, -122.0, 250))
        assertNotNull(PlaceReminders.problem(" ", "store", 47.0, -122.0, 250))
        assertNotNull(PlaceReminders.problem("buy milk", "", 47.0, -122.0, 250))
        assertNotNull(PlaceReminders.problem("x".repeat(PlaceReminders.MAX_WHAT + 1), "store", 47.0, -122.0, 250))
        assertNotNull(PlaceReminders.problem("buy milk", "store", Double.NaN, -122.0, 250))
        assertNotNull(PlaceReminders.problem("buy milk", "store", 47.0, -122.0, 50))
    }

    @Test
    fun the_distance_is_right_to_within_a_few_metres() {
        // One degree of latitude is about 111.2 km everywhere.
        val d = PlaceReminders.distanceM(47.0, -122.0, 48.0, -122.0)
        assertTrue("got $d", d in 111_000.0..111_400.0)
        assertEquals(0.0, PlaceReminders.distanceM(47.6, -122.3, 47.6, -122.3), 0.001)
    }

    @Test
    fun it_goes_off_only_on_the_crossing_the_owner_chose() {
        assertTrue(PlaceReminders.goesOff(shop(onArrive = true), entering = true))
        assertFalse(PlaceReminders.goesOff(shop(onArrive = true), entering = false))
        assertTrue(PlaceReminders.goesOff(shop(onArrive = false), entering = false))
        assertFalse(PlaceReminders.goesOff(shop(onArrive = false), entering = true))
    }

    @Test
    fun a_one_time_reminder_is_removed_after_it_goes_off_and_a_repeating_one_is_kept() {
        assertTrue(PlaceReminders.afterGoingOff(listOf(shop()), shop()).isEmpty())
        assertEquals(1, PlaceReminders.afterGoingOff(listOf(shop(repeat = true)), shop(repeat = true)).size)
    }

    @Test
    fun the_phone_keeps_at_most_twenty() {
        var list = emptyList<PlaceReminder>()
        repeat(PlaceReminders.MAX) { i -> list = PlaceReminders.add(list, shop().copy(id = "r$i"))!! }
        assertNull(PlaceReminders.add(list, shop().copy(id = "one more")))
    }

    @Test
    fun the_words_name_the_place_and_never_a_spot() {
        val s = PlaceReminders.summary(shop())
        assertTrue(s.contains("the grocery store") && s.contains("buy milk"))
        assertFalse(s.contains("47.6"))
        assertEquals("You're at the grocery store", PlaceReminders.title(shop()))
        assertEquals("You left the grocery store", PlaceReminders.title(shop(onArrive = false)))
    }

    @Test
    fun the_place_code_sends_nothing_to_the_pc() {
        // The Android half must not reach the network or the PC's client: the
        // spot stays on this phone (docs/ARCHITECTURE.md section 8).
        val root = generateSequence(File("").absoluteFile) { it.parentFile }
            .first { File(it, "app/src/main").isDirectory }
        val files = listOf(
            "app/src/main/java/com/jarvis/client/service/PlaceAlerts.kt",
            "app/src/main/java/com/jarvis/client/service/PlaceAlertReceiver.kt",
            "app/src/main/java/com/jarvis/client/data/PlaceReminderStore.kt",
            "app/src/main/java/com/jarvis/client/ui/screens/PlaceRemindersPlate.kt",
        )
        for (f in files) {
            val text = File(root, f).readText()
            for (bad in listOf("JarvisRuntime", "JarvisApi", "HttpURLConnection", "OkHttp", "Socket(")) {
                assertFalse("$f must not use $bad", text.contains(bad))
            }
        }
    }
}
