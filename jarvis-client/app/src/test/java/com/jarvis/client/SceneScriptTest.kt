package com.jarvis.client

import com.jarvis.client.face.SceneCanvas
import com.jarvis.client.face.SceneGradient
import com.jarvis.client.face.SceneScript
import java.io.File
import kotlin.math.abs
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.double
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The phone draws the places, holidays, helpers and the pet from the desktop's
 * own code (SceneScript.kt). This runs that code here and compares every
 * canvas call with what the desktop made (tools/gen_face_scene_cases.mjs).
 */
class SceneScriptTest {
    private val scene = SceneScript.read(
        listOf("src/main/assets/face-scene.json", "app/src/main/assets/face-scene.json").map(::File).first { it.exists() }.readText(),
    )
    private val cases: JsonObject =
        Json.parseToJsonElement(javaClass.getResource("/face-scene.json")!!.readText()).jsonObject

    /** The counting canvas of the case file, line for line. */
    private class Counter : SceneCanvas {
        var calls = 0
        var sum = 0.0
        var words = 0L
        private var n = 0
        private val props = HashMap<String, Any?>().apply { put("globalAlpha", 1.0) }

        private fun number(v: Double) { n = (n + 1) % 997; sum += v * (1 + n / 100.0) }
        private fun word(v: String) {
            for (c in v.replace(NUMBER, "")) words = (words * 31 + c.code) % 1000003
            if (!v.startsWith("#")) NUMBER.findAll(v).forEach { number(it.value.toDouble()) }
        }
        private fun count(name: String) { calls++; word(name) }

        override fun set(name: String, value: Any?) {
            props[name] = value
            count(name)
            when (value) {
                is Double -> number(value)
                is String -> word(value)
                is SceneGradient -> Unit
            }
        }
        override fun get(name: String): Any? = props[name]
        override fun call(name: String, a: DoubleArray, n: Int) { count(name); for (i in 0 until n) number(a[i]) }
        override fun made(g: SceneGradient) { count(if (g.at.size == 4) "createLinearGradient" else "createRadialGradient"); g.at.forEach(::number) }
        override fun stop(at: Double, colour: String) { count("stop"); number(at); word(colour) }
    }

    private fun same(what: String, want: JsonElement, draw: (SceneCanvas) -> Unit) {
        val c = Counter()
        draw(c)
        val (calls, sum, words) = want.jsonArray.map { it.jsonPrimitive.double }
        assertEquals("$what: how many calls", calls.toInt(), c.calls)
        assertEquals("$what: which calls and colours", words.toLong(), c.words)
        assertTrue("$what: the numbers, $sum and ${c.sum}", abs(sum - c.sum) <= 1e-7 * maxOf(1.0, abs(sum)))
    }

    private fun part(of: String, id: String, name: String): Any? = ((scene.value(of) as Map<*, *>)[id] as Map<*, *>)[name]

    @Test
    fun `every place is drawn as on the desktop`() {
        val places = cases["places"]!!.jsonObject
        assertEquals((scene.value("P") as Map<*, *>).keys, places.keys)
        for ((id, want) in places) {
            same("$id, the painting", want.jsonArray[0]) { scene.run(part("P", id, "far"), it, 560) }
            same("$id moving", want.jsonArray[1]) { scene.run(part("P", id, "live"), it, 560, 1.3) }
            same("$id later", want.jsonArray[2]) { scene.run(part("P", id, "live"), it, 560, 47.9) }
        }
    }

    @Test
    fun `every holiday is drawn as on the desktop`() {
        val all = cases["holidays"]!!.jsonObject
        assertEquals(12, all.size)
        for ((id, want) in all) {
            for ((i, t) in listOf(1.3, 33.7).withIndex()) {
                same("$id behind at $t", want.jsonArray[2 * i]) { scene.run(part("H", id, "back"), it, 560, t) }
                same("$id in front at $t", want.jsonArray[2 * i + 1]) { scene.run(part("H", id, "front"), it, 560, t) }
            }
        }
    }

    @Test
    fun `the lens, the clock and what flies off a trick`() {
        for ((i, p) in listOf(1.0 to 0.0, 1.0 to 0.42, 0.6 to 0.8).withIndex()) {
            same("lens $i", cases["lens"]!!.jsonArray[i]) { scene.call("lens", it, 100, 120, 14, p.first, p.second, 3.1) }
        }
        same("clock", cases["minutes"]!!) { scene.call("minutes", it, 300, 0.8, 5.5) }
        val head = com.jarvis.client.face.SceneScript.function { arrayListOf(0.52, 0.31) }
        for ((name, want) in cases["over"]!!.jsonObject) {
            val w = name.split(" ")
            val trick = if (w.size == 3) listOf(w[1].toDouble(), w[2].toDouble()) else null
            same("over $name", want) { scene.call("over", it, w[0], trick, mapOf("head" to head, "hot" to "#ffb070"), 300, 2.7) }
        }
    }

    @Test
    fun `where the orb is, and which day is a holiday`() {
        for ((face, want) in cases["project"]!!.jsonObject) near("orb of $face", want, scene.call("project", face, listOf(0.21, -0.33, -0.4), 0.3, -0.1, 0.9))
        val ids = scene.value("HOLIDAYS") as List<*>
        for ((y, want) in cases["dates"]!!.jsonObject) near("holidays of $y", want, ids.mapTo(ArrayList<Any?>()) { scene.call("dateOf", it, y.toInt()) })
        for (d in cases["today"]!!.jsonArray) {
            val (y, m, day, id) = d.jsonArray.map { it.jsonPrimitive }
            assertEquals(id.content, scene.call("holiday", y.double, m.double, day.double, emptyMap<String, Any?>()))
        }
        assertEquals("", scene.call("holiday", 2026, 12, 25, mapOf("christmas" to false)))
    }

    private fun near(what: String, want: JsonElement, got: Any?) {
        when (want) {
            is JsonNull -> assertEquals(what, null, got)
            is JsonArray -> { assertEquals(what, want.size, (got as List<*>).size); want.forEachIndexed { i, w -> near(what, w, got[i]) } }
            is JsonPrimitive -> assertEquals(what, want.double, got as Double, 1e-9)
            else -> error("not here")
        }
    }

    @Test
    fun `the helpers and the pet are the same pictures`() {
        val pose = mapOf("t" to 2.3, "walk" to 1, "dir" to -1, "eye" to 1, "lx" to .4, "ly" to 0, "hand" to "both", "carry" to "", "happy" to false)
        val pet = mapOf("t" to 1.7, "push" to 0.3, "sleep" to 0.4, "lx" to -0.9, "ly" to 0.3, "eye" to 1, "happy" to true)
        val tint = scene.value("TINT") as Map<*, *>
        for ((name, want) in cases["svg"]!!.jsonObject) {
            val (what, who) = (name.split(" ") + "").take(2)
            val got = when (what) {
                "helper" -> scene.call("helper", who, tint[who], pose)
                "wrap" -> scene.call("wrap", who, pet)
                "hug" -> scene.call("hug", who, 46, 46, 12, pet)
                "agents" -> agents(who)
                else -> scene.call("crew", 9.2, 3, "mix", true, 2, false)
            } as String
            val text = want.jsonPrimitive.content
            assertEquals(name, text.replace(NUMBER, "#"), got.replace(NUMBER, "#"))
            NUMBER.findAll(text).zip(NUMBER.findAll(got)).forEach { (a, b) -> assertEquals(name, a.value.toDouble(), b.value.toDouble(), 1e-6) }
        }
    }

    /** The mini agents, one state at a time and a few together, as tools/gen_face_scene_cases.mjs drew them. */
    private fun agents(which: String): Any? {
        val states = listOf("waiting", "working", "needs_you", "stuck", "done", "failed", "stopped")
        val looks = listOf("fox", "moth", "sprout", "box", "drop")
        fun one(i: Int, state: String) = mapOf("look" to looks[i], "state" to state)
        return when (which) {
            "five" -> scene.call("agents", 3.4, ArrayList(looks.indices.map { one(it, states[it]) }), false)
            "still" -> scene.call("agents", 3.4, ArrayList((0..2).map { one(it, states[it + 1]) }), true)
            else -> scene.call("agents", 9.2, arrayListOf(one(states.indexOf(which) % 5, which)), false)
        }
    }

    private companion object { val NUMBER = Regex("[0-9.]+") }
}
