package com.jarvis.client.face

import com.jarvis.client.face.CritterPose.clamp
import java.math.BigDecimal
import kotlin.math.max
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

/**
 * The owner's own character (the owner, 2026-12-24, "Build it into Atlas"),
 * as the PC describes it: which parts, what numbers, how it stands, which
 * moves (backend/jarvis_face_made.py drawing()). It rides in the animal
 * options as `extras.made`.
 *
 * The PC does the arithmetic so that both screens cannot disagree about it;
 * this only joins the parts and stands the character up ([MadePose]). The
 * desktop's half is critter-made.js, and critter-made-golden.json holds the
 * two together. Pure Kotlin; the drawing is [Made].
 */
data class MadeMix(
    val name: String,
    val parts: Map<String, String>,
    val steps: Int,
    val span: List<Double>,
    val shadow: Double,
    val glove: Double,
    /** The numbers only this drawing has: its colours, sizes and patterns, by uniform. */
    val u: Map<String, FloatArray>,
    val build: FloatArray,
    val out: Float,
    val stance: String,
    val moves: List<String>,
    val frame: FloatArray,
    /** What it wears, and what its hood or helmet has no room for. */
    val wear: String,
    val cannot: Set<String>,
    val home: String,
    /** Its small flat figure's colours, for the one that curls round Send. */
    val flat: Map<String, String>,
) {
    /** Two mixes with the same key are the same drawing with other numbers. */
    val key: String = (parts.values + span + shadow).joinToString("-")

    /** [CouncilPose.frame], pulled back or in so that a tall or a short one still fills it, and following the head up. */
    fun framing(dp: Float): FloatArray {
        val (z, up) = CouncilPose.frame(dp)
        val k = (z - 1f) / 1.6f
        return floatArrayOf(z * frame[0], (1f - k) * frame[1] * 0.9f + k * (up + 0.6f * (build[2] - 1f) + 0.10f * (build[3] - 1f)))
    }

    override fun equals(other: Any?) = this === other
    override fun hashCode() = System.identityHashCode(this)

    companion object {
        /** Null when it is none, or names a move or a way to stand this version does not have. */
        fun of(e: JsonElement?): MadeMix? = runCatching {
            val o = (e as? JsonObject) ?: return null
            fun nums(k: String) = o.getValue(k).jsonArray.map { it.jsonPrimitive.doubleOrNull!! }
            fun floats(k: String) = nums(k).map { it.toFloat() }.toFloatArray()
            fun num(k: String) = o.getValue(k).jsonPrimitive.doubleOrNull!!
            fun text(k: String) = (o[k] as? JsonPrimitive)?.contentOrNull ?: ""
            fun texts(k: String) = o.getValue(k).jsonObject.mapValues { it.value.jsonPrimitive.content }
            val mix = MadeMix(
                name = text("name"), parts = texts("parts"), steps = num("steps").toInt(), span = nums("span"),
                shadow = num("shadow"), glove = num("glove"),
                u = o.getValue("u").jsonObject.mapValues { (_, v) -> v.jsonArray.map { it.jsonPrimitive.doubleOrNull!!.toFloat() }.toFloatArray() },
                build = floats("build"), out = num("out").toFloat(), stance = text("stance"),
                moves = o.getValue("moves").jsonArray.map { it.jsonPrimitive.content }, frame = floats("frame"),
                wear = text("wear").ifEmpty { "none" },
                cannot = (o["cannot"] as? JsonArray)?.map { it.jsonPrimitive.content }?.toSet() ?: emptySet(),
                home = text("home"), flat = texts("flat"),
            )
            mix.takeIf {
                it.span.size == 4 && it.build.size == 4 && it.frame.size == 2 && it.stance in MadePose.STANCES &&
                    it.moves.size >= 3 && it.moves.all(MadePose.MOVES::containsKey)
            }
        }.getOrNull()
    }
}

/**
 * The drawing of every part (`critter-made.json`, from
 * jarvis-desktop/critters/made/kit.sksl by tools/gen_critters.py), and how the
 * chosen ones are joined into one.
 */
class MadeParts(text: String) {
    private val all = Json.parseToJsonElement(text).jsonObject
    private val parts = all.getValue("parts").jsonObject.mapValues { it.value.jsonPrimitive.content }
    private fun of(k: String) = all.getValue(k).jsonPrimitive.content

    /** The first of the ten ready-made ones: what there is to draw before the PC has been heard. */
    val first: MadeMix = checkNotNull(MadeMix.of(all["first"])) { "the first made character" }

    /** Whether this version has every part it names, and a place for every number it brings. */
    fun knows(d: MadeMix): Boolean {
        val s = runCatching { body(d, 0, d.parts) }.getOrNull() ?: return false
        return d.u.all { (name, v) -> "uniform float${v.size.takeIf { it > 1 } ?: ""} $name;" in s }
    }

    /** The chosen parts as one drawing, without the end both kinds add. */
    private fun body(d: MadeMix, steps: Int, q: Map<String, String>): String {
        fun p(k: String) = parts.getValue(k)
        fun pick(k: String) = p("$k ${q.getValue(k)}")
        return of("head") + (if (steps > 0) "const int MARCH_STEPS = $steps;\n" else "") +
            "const float4 SPAN = float4(${d.span.joinToString(", ", transform = ::num)});\nconst float SHADOW = ${num(d.shadow)};\nconst float GLOVE = ${num(d.glove)};\n" +
            of("frame") + of("toon") + (if (q["head"] == "person") of("human") else "") + p("frame") + p("paint") + pick("hair") + pick("hairpaint") + pick("whiskers") +
            pick("head") + pick("top") + pick("low") + pick("back") + pick("backpaint") + p("join")
    }

    /** Its whole drawing. */
    fun source(d: MadeMix): String = body(d, d.steps, d.parts) + of("tail") + of("main")

    /**
     * What it wears, laid over the first drawing: [item] is the thing's own
     * text and [main] the wardrobe's (critter-wear.json). Its legs and back are
     * left out: nothing worn is near them, and it keeps this one inside
     * Android's limit too.
     */
    fun wearing(d: MadeMix, item: String, main: String): String =
        body(d, 0, d.parts + mapOf("low" to "none", "back" to "none", "backpaint" to "cloth")) +
            parts.getValue("wear ${d.parts["head"]}") + parts.getValue("wear shared") + item + of("wearTail") + main

    /** A number as the desktop writes it: up to four places, and always a point. */
    private fun num(v: Double): String {
        val s = BigDecimal.valueOf(Math.round(v * 1e4), 4).stripTrailingZeros().toPlainString()
        return if ('.' in s) s else "$s.0"
    }
}
