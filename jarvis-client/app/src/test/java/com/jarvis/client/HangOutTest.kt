package com.jarvis.client

import com.jarvis.client.data.HangOut
import com.jarvis.client.data.HangOut.Room
import com.jarvis.client.face.FaceExtras
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** The same rules, and the same room, as the desktop's hangout.rs tests. */
class HangOutTest {
    private val room = Room(0.0, 0.0, 1000.0, 600.0)

    private fun doc(hang: Boolean, away: Int = 0) = FaceExtras.of(
        Json.parseToJsonElement("""{"v":{"hang":$hang},"now":{"place":"none","item":"none","why":""},"away_until":$away}""").jsonObject,
    )

    @Test
    fun it_only_comes_out_when_asked_and_not_while_sent_away() {
        assertTrue(HangOut.wanted(doc(true), false, 100_000))
        assertFalse(HangOut.wanted(doc(true, 200), false, 100_000))
        assertFalse(HangOut.wanted(doc(false), false, 100_000))
        // Turned off on this phone's own notification; or an older PC.
        assertFalse(HangOut.wanted(doc(true), true, 100_000))
        assertFalse(HangOut.wanted(null, false, 100_000))
    }

    @Test
    fun each_corner_is_its_corner() {
        assertEquals(1000.0 to 600.0, HangOut.cornerSpot("br", room))
        assertEquals(0.0 to 0.0, HangOut.cornerSpot("tl", room))
        assertEquals(0.0 to 600.0, HangOut.cornerSpot("bl", room))
        assertEquals(1000.0 to 0.0, HangOut.cornerSpot("tr", room))
        assertEquals(1000.0 to 600.0, HangOut.cornerSpot("nonsense", room))
    }

    @Test
    fun a_walk_stays_in_the_room_and_edges_keep_to_the_edges() {
        for (i in 0..20) for (j in 0..20) for (place in listOf("edges", "wander")) {
            val from = HangOut.cornerSpot(if (i % 2 == 0) "br" else "bl", room)
            for ((x, y) in HangOut.walk(place, from, room, i / 20.0, j / 20.0)) {
                assertTrue(x in 0.0..1000.0 && y in 0.0..600.0)
                if (place == "edges") assertTrue("$x $y is not an edge", x < 0.5 || x > 999.5 || y > 599.5)
            }
        }
        assertTrue(HangOut.walk("corner", 0.0 to 0.0, room, 0.5, 0.5).isEmpty())
        // A screen with no room at all: no walk outside it.
        assertEquals(listOf(5.0 to 5.0), HangOut.walk("wander", 5.0 to 5.0, Room(5.0, 5.0, 5.0, 5.0), 0.9, 0.9))
    }

    @Test
    fun a_walk_round_a_corner_goes_through_it() {
        assertTrue(1000.0 to 600.0 in HangOut.walk("edges", 900.0 to 600.0, room, 0.9, 0.0))
    }
}
