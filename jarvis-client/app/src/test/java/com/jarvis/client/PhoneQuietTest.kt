package com.jarvis.client

import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.PhoneQuiet
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** Phone quiet hours: the phone follows the PC's own window (PhoneQuiet). */
class PhoneQuietTest {

    private fun body(on: Boolean, start: String, end: String): JsonObject =
        JarvisJson.parseToJsonElement(
            """{"limits":[
              {"key":"notif_quiet_enabled","title":"Be quiet during quiet hours (on your PC)","kind":"bool",
               "value":$on,"words":"","choices":[],"low":0,"high":0,"unit":"","note":"","app":"both"},
              {"key":"notif_quiet_start","title":"Quiet hours start (on your PC)","kind":"time",
               "value":"$start","words":"","choices":[],"low":0,"high":0,"unit":"","note":"","app":"both"},
              {"key":"notif_quiet_end","title":"Quiet hours end (on your PC)","kind":"time",
               "value":"$end","words":"","choices":[],"low":0,"high":0,"unit":"","note":"","app":"both"}
            ]}""",
        ).jsonObject

    private fun at(h: Int, m: Int = 0) = h * 60 + m

    @Test
    fun the_window_is_read_from_the_pcs_own_rows() {
        assertEquals(PhoneQuiet.Window(true, "22:00", "07:00"), PhoneQuiet.fromLimits(body(true, "22:00", "07:00")))
        assertEquals(PhoneQuiet.Window(false, "22:00", "07:00"), PhoneQuiet.fromLimits(body(false, "22:00", "07:00")))
    }

    @Test
    fun a_missing_or_unreadable_row_gives_no_window_never_a_guess() {
        assertNull(PhoneQuiet.fromLimits(JarvisJson.parseToJsonElement("""{"limits":[]}""").jsonObject))
        assertNull(PhoneQuiet.fromLimits(body(true, "maybe", "07:00")))
        assertNull(PhoneQuiet.fromLimits(body(true, "22:00", "25:00")))
    }

    @Test
    fun a_window_across_midnight_is_quiet_late_and_early() {
        val w = PhoneQuiet.Window(true, "22:00", "07:00")
        assertTrue(PhoneQuiet.inside(w, at(22)))
        assertTrue(PhoneQuiet.inside(w, at(23, 59)))
        assertTrue(PhoneQuiet.inside(w, at(0)))
        assertTrue(PhoneQuiet.inside(w, at(6, 59)))
        assertFalse("the end minute is not quiet", PhoneQuiet.inside(w, at(7)))
        assertFalse(PhoneQuiet.inside(w, at(12)))
        assertFalse(PhoneQuiet.inside(w, at(21, 59)))
    }

    @Test
    fun a_daytime_window_is_quiet_only_inside_it() {
        val w = PhoneQuiet.Window(true, "13:00", "15:30")
        assertTrue(PhoneQuiet.inside(w, at(13)))
        assertTrue(PhoneQuiet.inside(w, at(15, 29)))
        assertFalse(PhoneQuiet.inside(w, at(15, 30)))
        assertFalse(PhoneQuiet.inside(w, at(2)))
    }

    @Test
    fun off_unheard_or_empty_is_never_quiet() {
        assertFalse(PhoneQuiet.inside(PhoneQuiet.Window(false, "22:00", "07:00"), at(23)))
        assertFalse("a phone that never heard the PC is never quiet", PhoneQuiet.inside(null, at(23)))
        // The PC (notifications.rs quiet_window) reads equal ends as empty.
        assertFalse(PhoneQuiet.inside(PhoneQuiet.Window(true, "22:00", "22:00"), at(22)))
    }

    @Test
    fun the_stored_copy_round_trips_and_refuses_anything_else() {
        val w = PhoneQuiet.Window(true, "22:00", "07:00")
        assertEquals(w, PhoneQuiet.decode(PhoneQuiet.encode(w)))
        val off = PhoneQuiet.Window(false, "21:30", "06:15")
        assertEquals(off, PhoneQuiet.decode(PhoneQuiet.encode(off)))
        assertNull(PhoneQuiet.decode(null))
        assertNull(PhoneQuiet.decode(""))
        assertNull(PhoneQuiet.decode("yes|22:00|07:00"))
        assertNull(PhoneQuiet.decode("1|22:00"))
        assertNull(PhoneQuiet.decode("1|22:00|late"))
    }

    private fun src(path: String): String {
        val roots = listOf(File("src/main/java/com/jarvis/client"), File("app/src/main/java/com/jarvis/client"))
        return roots.map { File(it, path) }.first { it.exists() }.readText()
    }

    @Test
    fun a_quiet_time_is_read_and_an_older_pc_has_none() {
        fun ms(json: String) = PhoneQuiet.quietUntilMs(JarvisJson.parseToJsonElement(json).jsonObject)
        assertEquals(1_797_900_000_000L, ms("""{"limits":[],"quiet_until":1797900000}"""))
        assertEquals(0L, ms("""{"limits":[],"quiet_until":null}"""))
        assertEquals(0L, ms("""{"limits":[]}"""))
        assertEquals(0L, ms("""{"limits":[],"quiet_until":"soon"}"""))
    }

    @Test
    fun alarms_and_approvals_never_ask_the_quiet_window() {
        // The PC's promise, kept on the phone: quiet hours never silence an
        // alarm or a decision waiting for the owner.
        assertFalse(src("service/ApprovalNotifier.kt").contains("phoneQuietNow"))
        val schedule = src("service/ScheduleNotifier.kt")
        assertTrue(schedule.contains("kind != \"alarm\" && JarvisRuntime.phoneQuietNow()"))
        // The ringing path (postRinging) is never passed through the window.
        val ringing = schedule.substringAfter("private fun postRinging", "")
        assertTrue("postRinging must exist", ringing.isNotEmpty())
        assertFalse(ringing.substringBefore("\n    fun ").contains("phoneQuietNow"))
    }

    @Test
    fun everyday_notices_follow_the_window() {
        assertTrue(src("service/UpcomingNudge.kt").contains("setSilent(JarvisRuntime.phoneQuietNow())"))
        assertTrue(src("service/HandoffNotifier.kt").contains("phoneQuietNow()"))
        assertTrue(src("ui/screens/PcNotifyPlate.kt").contains("PhoneQuiet.FOLLOWS_LINE"))
    }
}
