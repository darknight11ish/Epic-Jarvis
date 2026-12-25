package com.jarvis.client

import com.jarvis.client.face.Council
import com.jarvis.client.face.CritterPose
import com.jarvis.client.face.MusicMoves
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.math.abs

/**
 * Moving to music on the phone, held to the desktop's critter-music.js
 * (tools/gen_music_golden.py), and the two promises: a foot is down on the
 * beat, and with no music nothing about the pose changes.
 */
class MusicMovesTest {
    private val golden: List<JsonObject> by lazy {
        val text = checkNotNull(javaClass.classLoader?.getResourceAsStream("music-golden.json")) { "music-golden.json is missing - run tools/gen_music_golden.py" }
            .use { it.readBytes().decodeToString() }
        Json.parseToJsonElement(text).jsonArray.map { it.jsonObject }
    }
    private fun JsonObject.s(k: String) = getValue(k).jsonPrimitive.content
    private fun JsonObject.f(k: String) = s(k).toFloat()
    private fun of(kind: String) = golden.filter { it.s("kind") == kind }

    private fun rest(id: String, t: Float, music: Float) =
        Council.all.getValue(id).pose(FaceState.IDLE, FaceState.IDLE, 60f, t, 0f, opts = CritterPose.Opts(music = music))

    @Test fun `every character moves as on the desktop`() {
        val poses = of("pose")
        assertEquals(15, poses.map { it.s("id") }.distinct().size)
        val bad = ArrayList<String>()
        for (o in poses) {
            val id = o.s("id")
            val w = MusicMoves.Moves(o.f("tap"), o.f("play"), o.f("dance"), o.f("turn"), o.f("notch"))
            val m = MusicMoves.beat(o.s("b").toDouble(), o.f("bpm"), o.f("e"))
            val got = Council.all.getValue(id).uniforms(MusicMoves.groove(id, rest(id, o.f("t"), o.f("music")), w, m, o.f("size")))
            for ((k, v) in o.getValue("uniforms").jsonObject) v.jsonArray.forEachIndexed { i, x ->
                val want = x.jsonPrimitive.content.toFloat()
                val g = got.getValue(k)[i]
                if (abs(g - want) > 0.003f * maxOf(1f, abs(want))) bad += "$id ${o.s("b")} $k[$i]: $g, the desktop $want"
            }
            assertEquals("$id away", o.f("away"), got.getValue("uAway")[0], 0.001f)
        }
        assertTrue("${bad.size} differ: " + bad.take(12).joinToString("\n"), bad.isEmpty())
    }

    @Test fun `the clock follows the song as on the desktop`() {
        var c = MusicMoves.Clock()
        var r: MusicMoves.Heard? = null
        val want = of("clock").associateBy { it.s("i").toInt() }
        for (i in 0 until 260) {
            val now = 100.0 + i * 0.05
            if (i % 20 == 5 && i < 120) r = MusicMoves.Heard(118f + i % 3, now - 0.31 + 0.02 * (i % 7), 0.2f + i / 200f, now)
            val was = c
            c = MusicMoves.clockStep(c, r, now, 0.05f, i < 40)
            if (i >= 40) assertTrue("it jumped at $i", c.b - was.b in 0.0..0.2)
            want[i]?.let {
                assertEquals("b at $i", it.f("b"), c.b.toFloat(), 0.004f); assertEquals("bpm at $i", it.f("bpm"), c.bpm, 0.01f)
                assertEquals("e at $i", it.f("e"), c.e, 0.002f); assertEquals("on at $i", it.s("on"), c.on.toString())
            }
        }
        assertTrue("the song stopped, so the clock says so", !c.on)
    }

    @Test fun `going in and out of it, and which way, as on the desktop`() {
        val want = of("moves").associateBy { it.s("id") + it.s("i") }
        for (id in listOf("navigator", "prism", "moonherald", "vanguard", "steward")) {
            var s = MusicMoves.Moves()
            for (i in 0 until 700) {
                val go = if (i < 40) "" else if (i < 420) "dance" else if (i < 560) "play" else if (i < 640) "tap" else ""
                s = MusicMoves.movesStep(s, id, MusicMoves.beat(i * 0.04, 120f, 0.5f), 0.02f, go, 0.6f)
                want[id + i]?.let {
                    for ((k, v) in mapOf("tap" to s.tap, "play" to s.play, "dance" to s.dance, "turn" to s.turn, "notch" to s.notch)) assertEquals("$id $i $k", it.f(k), v, 0.004f)
                }
            }
        }
        for (o in of("choose")) {
            val at = listOf(0.0, 17.0, 40.0, 90.0, 200.0, 333.0)
            assertEquals(o.s("id"), o.getValue("picks").jsonArray.map { it.jsonPrimitive.content }, at.mapIndexed { i, b -> MusicMoves.choose(o.s("id"), b, 0.15f * (i + 1)) })
        }
    }

    @Test fun `a foot that was up is down on the beat, and no music changes nothing`() {
        for (id in MusicMoves.HOW.keys) {
            val p = rest(id, 50f, 0f)
            assertTrue(id, MusicMoves.groove(id, p, MusicMoves.Moves(), MusicMoves.beat(3.3, 120f, 0.5f), 1f) === p)
            val w = MusicMoves.Moves(dance = 1f)
            for (n in 0..7) {
                val u = Council.all.getValue(id).uniforms(MusicMoves.groove(id, p, w, MusicMoves.beat(n.toDouble(), 120f, 0.5f), 1f))
                // (The slow ones step on every other beat, and the Diver's feet drift: it is under water.)
                if (id != "diver" && (n % 2 == 0 || id !in setOf("archivist", "oracle", "keystone"))) for (f in listOf("uFootL", "uFootR")) assertTrue("$id $f is ${u.getValue(f)[1]} up on beat $n", u.getValue(f)[1] < 0.02f)
            }
        }
    }

    @Test fun `it can go on for hours`() {
        val m = MusicMoves.beat(20_000.25, 120f, 0.5f)
        assertEquals(0.25f, m.p, 0.001f)
        assertTrue(m.b < 4096f)
    }
}
