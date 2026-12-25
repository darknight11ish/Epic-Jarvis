package com.jarvis.client

import com.jarvis.client.face.FaceExtras
import com.jarvis.client.face.MusicBeat
import com.jarvis.client.face.MusicFeed
import com.jarvis.client.face.MusicMoves
import com.jarvis.client.face.MusicNow
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import kotlin.math.PI
import kotlin.math.exp
import kotlin.math.floor
import kotlin.math.sin

/**
 * Finding the beat on the phone, held to what the desktop's beat.rs found in
 * the same made loudness (music-beat-cases.json); and when a face may move to
 * it: the desktop's musicMay(), rule for rule.
 */
class MusicBeatTest {
    @Before fun clean() = MusicNow.resetForTest()
    @After fun tidy() = MusicNow.resetForTest()

    /** beat.rs's own test's drums and talk. */
    private class Made(val fps: Double, val bpm: Double, val at: Double, val second: Double, var seed: Int) {
        private var left = 0
        private var level = 0.0
        private fun next(): Double { seed = seed * 1_103_515_245 + 12_345; return ((seed ushr 16) and 0x7fff) / 32_768.0 }
        fun hop(n: Int): FloatArray {
            val r = next()
            return if (bpm > 0) {
                val b = (n / fps - at) * bpm / 60
                fun near(x: Double, k: Double) = exp(-(x - floor(x)) * k)
                val amp = if (Math.floorMod(floor(b).toInt(), 2) == 1) second else 1.0
                doubleArrayOf(0.004 + 0.22 * amp * near(b, 8.0) + 0.004 * r, 0.02 + 0.08 * near(2 * b, 9.0), 0.01 + 0.03 * near(2 * b, 14.0))
            } else {
                if (left == 0) { left = 4 + (next() * 17).toInt(); level = next() * 0.15 }
                left--
                doubleArrayOf(0.3 * level, level * (0.7 + 0.3 * r) + 0.003, 0.2 * level)
            }.let { v -> FloatArray(3) { v[it].toFloat() } }
        }
    }

    @Test fun `it finds what the desktop finds, and no beat in talk`() {
        val text = checkNotNull(javaClass.classLoader?.getResourceAsStream("music-beat-cases.json")).use { it.readBytes().decodeToString() }
        val cases = Json.parseToJsonElement(text).jsonObject.getValue("cases").jsonArray.map { it.jsonObject }
        assertTrue(cases.size >= 9)
        fun JsonObject.d(k: String) = getValue(k).jsonPrimitive.content.toDouble()
        for (c in cases) {
            val name = c.getValue("name").jsonPrimitive.content
            val made = Made(c.d("fps"), c.d("bpm"), c.d("at"), c.d("second"), c.d("seed").toInt())
            val beat = MusicBeat(c.d("fps").toFloat())
            for (n in 0 until (c.d("secs") * c.d("fps")).toInt()) beat.push(made.hop(n))
            val got = beat.beat()
            if (c.d("bpm") == 0.0) { assertNull(name, got); continue }
            assertNotNull(name, got); got!!
            val want = c.getValue("got").jsonObject
            assertEquals("$name speed", want.d("bpm"), got.bpm.toDouble(), 0.3)
            assertEquals("$name ago", want.d("ago"), got.ago.toDouble(), 0.006)
            assertEquals("$name energy", want.d("energy"), got.energy.toDouble(), 0.02)
        }
    }

    @Test fun `eight-bit sound becomes three bands, and silence nothing`() {
        val out = FloatArray(3)
        for ((hz, band) in listOf(60 to 0, 700 to 1, 9_000 to 2)) {
            MusicBeat.bands(ByteArray(1024) { (128 + 100 * sin(2 * PI * hz * it / 48_000)).toInt().toByte() }, 48_000, out)
            assertTrue("$hz Hz: ${out.toList()}", (0..2).all { it == band || out[band] > out[it] })
        }
        MusicBeat.bands(ByteArray(1024) { 128.toByte() }, 48_000, out)
        assertTrue(out.all { it == 0f })
        val b = MusicBeat()
        repeat(1000) { assertFalse(b.push(out)) }
        assertNull(b.beat())
    }

    private fun doc(more: String = "") = FaceExtras.of(
        Json.parseToJsonElement("""{"v":{"music_phone":true,"music_do":"dance","music_late":"none","movement":"full"$more},"now":{"place":"","item":"","why":""}}""").jsonObject,
    )!!

    /** Six seconds of a song at 120, [sec] into which it is asked how it stands. */
    private fun play(
        x: FaceExtras, id: String = "headliner", state: FaceState = FaceState.IDLE, quiet: Boolean = false, held: Boolean = false,
        focus: Boolean = false, ready: Boolean = true, feed: MusicFeed = MusicFeed(), from: Double = 100.0, sec: Double = 3.0, song: Boolean = true,
    ): MusicFeed {
        var t = from
        while (t < from + sec) {
            if (song) MusicNow.heard = MusicMoves.Heard(120f, t - (t % 0.5), 0.8f, t)
            feed.step(x, id, state, quiet, held, focus, (t * 1e9).toLong()) { ready }
            t += 1 / 60.0
        }
        return feed
    }

    @Test fun `it dances to a song, on the beat, and stops when the song does`() {
        var woke = 0
        MusicNow.wake = { woke++ }
        val feed = play(doc())
        assertEquals(1f, feed.groove!!.moves.dance, 0.001f)
        assertTrue("the ear is woken, and not every frame", woke in 1..3)
        // (The last frame before 103 s; the clock eases onto a beat, it never jumps.)
        val off = ((102.99 * 2) - feed.groove!!.beat.b).let { it - Math.round(it) }
        assertEquals("on the beat", 0.0, off, 0.03)
        play(doc(), feed = feed, from = 103.0, sec = 9.0, song = false)
        assertNull("six seconds without news is no song", feed.groove)
    }

    @Test fun `it rests, and asks for nothing, whenever it should`() {
        MusicNow.wake = { throw AssertionError("it asked to hear") }
        val on = doc()
        for (state in listOf(FaceState.APPROVAL, FaceState.ERROR, FaceState.STANDBY, FaceState.BANKED)) assertNull("$state", play(on, state = state).groove)
        assertNull("kept still, serious, watching or saving battery", play(on, quiet = true).groove)
        assertNull("the switch is off", play(doc(""","music_phone":false""")).groove)
        assertNull("an animal", play(on, id = "redpanda").groove)
        MusicNow.video = true
        assertNull("a video watched together", play(on).groove)
        MusicNow.video = false; MusicNow.allowed = false
        assertNull("Android has not allowed it", play(on).groove)
    }

    @Test fun `busy or in a focus session only a foot keeps time, and a trick comes first`() {
        for (s in listOf(FaceState.LISTENING, FaceState.THINKING, FaceState.SPEAKING)) {
            val g = play(doc(), state = s).groove!!.moves
            assertTrue("$s", g.tap == 1f && g.dance == 0f)
        }
        assertEquals(1f, play(doc(), focus = true).groove!!.moves.tap, 0.001f)
        assertNull(play(doc(), held = true).groove)
        // An instrument is not played before it can be drawn; one they already hold is.
        val x = doc(""","music_do":"play"""")
        assertEquals(1f, play(x, id = "steward", ready = false).groove!!.moves.tap, 0.001f)
        assertEquals(1f, play(x, id = "steward").groove!!.moves.play, 0.001f)
        assertEquals(1f, play(x, id = "headliner", ready = false).groove!!.moves.play, 0.001f)
        assertTrue("Gentle takes smaller steps", play(doc(""","movement":"gentle"""")).groove!!.size < 1f)
    }

    @Test fun `waiting for the sound puts the beat later`() {
        val a = play(doc()).groove!!.beat.b
        val b = play(doc(""","music_late":"more"""")).groove!!.beat.b
        assertEquals(-0.48, (b - a).let { it - Math.round(it) }.let { if (it > 0) it - 1 else it }.toDouble(), 0.05)
    }
}
