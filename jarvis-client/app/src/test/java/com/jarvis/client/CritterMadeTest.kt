package com.jarvis.client

import com.jarvis.client.face.CritterPose
import com.jarvis.client.face.Look
import com.jarvis.client.face.MadeMix
import com.jarvis.client.face.MadeParts
import com.jarvis.client.face.MadePose
import java.io.File
import kotlin.math.abs
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.float
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The owner's own character is the same one on the phone as on the PC: its
 * parts are joined into the same drawing, letter for letter, and it stands and
 * moves the same way. `tools/gen_critters.py` runs the desktop's
 * critter-made.js on the ten ready-made ones and saves the answers in
 * critter-made-golden.json.
 */
class CritterMadeTest {
    private fun asset(name: String) = listOf("src/main/assets/$name", "app/src/main/assets/$name", "jarvis-client/app/src/main/assets/$name")
        .map(::File).first { it.exists() }.readText()
    private val parts = MadeParts(asset("critter-made.json"))
    private val main = Json.parseToJsonElement(asset("critter-made.json")).jsonObject["main"]!!.jsonPrimitive.content
    private val beanie = Json.parseToJsonElement(asset("critter-wear.json")).jsonObject["item"]!!.jsonObject["beanie"]!!.jsonPrimitive.content
    private val cases = Json.parseToJsonElement(checkNotNull(javaClass.getResource("/critter-made-golden.json")).readText()).jsonArray.map { it.jsonObject }
    private fun mix(c: JsonObject) = checkNotNull(MadeMix.of(c["drawing"]))
    private fun sum(s: String) = listOf(s.length, s.fold(7) { h, c -> h * 31 + c.code })

    @Test
    fun `the parts are joined as the desktop joins them`() {
        assertEquals(10, cases.size)
        for (c in cases) {
            val d = mix(c)
            assertTrue("${d.name}: a part this app does not have", parts.knows(d))
            val whole = parts.source(d)
            assertTrue(whole.endsWith(main) && main.contains("critter(p)"))
            assertEquals("${d.name}: its drawing", c["source"]!!.jsonArray.map { it.jsonPrimitive.int }, sum(whole.removeSuffix(main)))
            assertEquals("${d.name}: with a beanie on", c["worn"]!!.jsonArray.map { it.jsonPrimitive.int }, sum(parts.wearing(d, beanie, "")))
            for ((dp, f) in listOf(44f, 96f, 200f, 600f).zip(c["frames"]!!.jsonArray)) {
                val got = d.framing(dp)
                f.jsonArray.forEachIndexed { i, w -> assertEquals("${d.name}: framed at $dp", w.jsonPrimitive.float, got[i], 1e-3f) }
            }
        }
        // The same drawing for the same key, and another for another.
        val keys = cases.map { mix(it).key to parts.source(mix(it)) }
        for ((a, s) in keys) for ((b, t) in keys) assertEquals(a == b, s == t)
    }

    @Test
    fun `it stands and moves as the desktop's does`() {
        for (c in cases) {
            val d = mix(c)
            val pose = MadePose(d)
            for (e in c["poses"]!!.jsonArray.map { it.jsonObject }) {
                val o = e["opts"]!!.jsonObject
                val trick = o["trick"]?.jsonArray?.map { it.jsonPrimitive.float }
                val st = FaceState.valueOf(e["state"]!!.jsonPrimitive.content.uppercase())
                val p = pose.pose(
                    st, st, 9f, e["t"]!!.jsonPrimitive.float, if (st == FaceState.SPEAKING) 0.4f else 0f,
                    opts = CritterPose.Opts(orb = o["orb"]?.jsonPrimitive?.float ?: 0f).let { if (trick == null) it else it.copy(trick = trick[0].toInt(), trickAgo = trick[1]) },
                )
                val got = pose.uniforms(p, null)
                val want = e["U"]!!.jsonObject
                assertEquals(want.keys, got.keys)
                for ((name, arr) in want) arr.jsonArray.forEachIndexed { i, w ->
                    // (As CritterPoseTest: a bone's "one over its length squared" is held to a share of itself.)
                    val near = if (i == 3 && Regex("u(Fore|Up|Thumb|Tip).").matches(name)) maxOf(4e-3f, abs(w.jsonPrimitive.float) * 5e-3f) else 4e-3f
                    assertEquals("${d.name} $st $o: $name[$i]", w.jsonPrimitive.float, got.getValue(name)[i], near)
                }
            }
        }
    }

    @Test
    fun `its own three moves come first, and every move can be asked for by name`() {
        val d = parts.first
        val pose = MadePose(d)
        assertEquals(d.moves.size + MadePose.MOVES.size, pose.lens.size)
        d.moves.forEachIndexed { i, m -> assertEquals(MadePose.MOVES.getValue(m).sec, pose.lens[i], 0f) }
        MadePose.MOVES.values.forEachIndexed { i, m -> assertEquals(m.sec, pose.lens[d.moves.size + i], 0f) }
        for (i in pose.lens.indices) assertTrue(pose.busy(FaceState.IDLE, 40f, 9f, CritterPose.Opts(trick = i, trickAgo = pose.lens[i] / 2)))
    }

    @Test
    fun `no move snaps`() {
        val pose = MadePose(parts.first)
        fun hands(ago: Float) = pose.uniforms(pose.pose(FaceState.IDLE, FaceState.IDLE, 60f, 40f + ago, 0f, opts = CritterPose.Opts(trick = at, trickAgo = ago)))
            .let { u -> listOf("uHandL", "uHandR", "uNeck", "uBodyPos").flatMap { n -> u.getValue(n).take(3) } }
        for (i in pose.lens.indices) {
            at = i
            var last = hands(0f)
            for (k in 1..(pose.lens[i] * 60).toInt() + 6) {
                val now = hands(k / 60f)
                now.zip(last).forEach { (a, b) -> assertTrue("move $i at ${k / 60f} s jumps by ${abs(a - b)}", abs(a - b) < 0.09f) }
                last = now
            }
        }
    }
    private var at = 0

    @Test
    fun `a mix this version cannot draw is set aside, never half drawn`() {
        val good = cases[0]["drawing"]!!.jsonObject
        fun with(k: String, v: JsonPrimitive) = JsonObject(good + (k to v))
        assertNotNull(MadeMix.of(good))
        assertNull(MadeMix.of(null))
        assertNull(MadeMix.of(with("stance", JsonPrimitive("headstand"))))
        assertNull(MadeMix.of(JsonObject(good - "build")))
        assertNull(MadeMix.of(JsonObject(good + ("moves" to Json.parseToJsonElement("""["wave","moonwalk","nod"]""")))))
        val hat = JsonObject(good["parts"]!!.jsonObject + ("hair" to JsonPrimitive("from the future")))
        assertFalse(parts.knows(checkNotNull(MadeMix.of(JsonObject(good + ("parts" to hat))))))
        val more = JsonObject(good["u"]!!.jsonObject + ("uTomorrow" to Json.parseToJsonElement("[1, 2]")))
        assertFalse(parts.knows(checkNotNull(MadeMix.of(JsonObject(good + ("u" to more))))))
    }

    @Test
    fun `the PC's own answer is one this phone can draw, and dresses it`() {
        val x = checkNotNull(com.jarvis.client.face.FaceExtras.of(Json.parseToJsonElement(checkNotNull(javaClass.getResource("/face-extras.json")).readText()).jsonObject["view"]!!.jsonObject["extras"]!!.jsonObject))
        val d = checkNotNull(x.made)
        assertTrue(parts.knows(d))
        val facts = com.jarvis.client.face.SceneFacts(setOf("beach", d.home), emptyMap(), mapOf("snow" to "beanie", "party" to "party"), emptyMap(), emptySet())
        fun look(m: MadeMix, place: String, day: String?) =
            com.jarvis.client.face.lookFor(x.copy(made = m, place = place, coming = if (day == null) emptyMap() else mapOf("2026-12-25" to day)), "made", "2026-12-25", facts)
        assertEquals(Look("beach", "", ""), look(d.copy(wear = "none"), "beach", null))
        assertEquals("home is the character's own", Look(d.home, "scarf", ""), look(d.copy(wear = "scarf"), "home", null))
        assertEquals("a holiday dresses it", Look("beach", "beanie", "snow"), look(d.copy(wear = "none", cannot = emptySet()), "beach", "snow"))
        assertEquals("but not over a hood", Look("beach", "", "snow"), look(d.copy(wear = "none", cannot = setOf("beanie")), "beach", "snow"))
        assertEquals("and never over what the owner picked", Look("beach", "scarf", "snow"), look(d.copy(wear = "scarf"), "beach", "snow"))
        assertEquals("an older PC", Look("beach", "", ""), com.jarvis.client.face.lookFor(x.copy(made = null, place = "beach", coming = emptyMap()), "made", "2026-12-25", facts))
    }
}
