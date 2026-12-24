package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull

/**
 * The Face studio's document, `/api/face-extras` (the owner, 2026-12-22:
 * "a reworked easy to navigate UI screen on both"; "make sure I can change any
 * settings, remove any extra details, and more both through chat with atlas
 * and in settings").
 *
 * Every option, word and choice comes from the PC (jarvis_face_extras.py), as
 * the desktop's face-studio.js reads it: nothing is listed twice, so an option
 * added there appears here. Pure Kotlin - FaceStudioTest holds it.
 */
object FaceStudio {
    const val PATH = "/api/face-extras"
    const val TITLE = "Face studio"
    const val MISSING = "Your PC's Atlas is older than this app, so it has none of this yet. Update Atlas on " +
        "the PC, then open this screen again."

    /** A tab: the PC's sections (and single options) it shows. The desktop's TABS, one for one. */
    data class Tab(val id: String, val label: String, val sections: List<String> = emptyList(), val pictures: String? = null, val also: List<String> = emptyList(), val say: String = "")

    /** The builder's tab: its parts are the PC's own list ([Maker.sections]). */
    const val MAKE = "make"

    val TABS = listOf(
        Tab("face", "Face"),
        Tab(MAKE, "Build your own"),
        Tab("person", "Orb and skin", listOf("person"), say = "\"Hold your orb\", \"put the orb away\", \"make your skin darker\", \"change the steward's skin tone to deep warm\"."),
        Tab("wear", "Wear", pictures = "item", say = "\"Put on a beanie\", \"take off the hat\", \"wear your own thing\"."),
        Tab("place", "Place", pictures = "place", also = listOf("place_moves"), say = "\"Change the background to the beach\", \"go to your home\", \"remove the background\"."),
        Tab("choose", "Let Atlas choose", listOf("choose"), say = "\"You choose the outfit\", \"you choose the background\", \"why are you wearing that?\"."),
        Tab("holidays", "Holidays", listOf("holidays"), say = "\"Turn off the Halloween look\", \"turn off holiday looks\"."),
        Tab("moving", "Moving about", listOf("moves", "hang"), say = "\"Move more gently\", \"move more\", \"hang out on my screen\", \"stay in your corner\", \"go away for an hour\", \"come back\"."),
        Tab("extras", "Little extras", listOf("helpers", "touches"), say = "\"Show two helpers\", \"do a trick\", \"turn off all the extras\"."),
    )

    data class Section(val id: String, val title: String, val detail: String)
    /** [swatch]: "#rrggbb", for a choice that is a colour. */
    data class Choice(val id: String, val label: String, val swatch: String? = null, /** Why this one can't be had just now; null: it can. */ val off: String? = null)

    /** One option as it stands: [value] is a true/false, a choice's id, "MM-DD" for a day, "#rrggbb" for a colour, or 0..1 for a slider. */
    data class Option(val id: String, val section: String, val label: String, val detail: String, val kind: String, val value: Any, val choices: List<Choice>, /** The faces it is for; null: every face. */ val faces: List<String>? = null,
        /** The strip its choices' pictures are on (assets/made), in their order; and a slider's two ends. */
        val pics: String? = null, val low: String = "", val high: String = "") {
        val on: Boolean get() = value == true
        val picked: String get() = value as? String ?: ""
        val amount: Float get() = (value as? Double ?: 0.0).toFloat()
        fun suits(face: String): Boolean = faces == null || face in faces
    }

    /** "Build your own" (the owner, 2026-12-24), as jarvis_face_made.panel() says it stands. */
    data class Maker(
        val name: String, val about: String, val sections: List<Part>, val ready: List<String>, val sets: List<List<String>>,
        val saved: List<Kept>, val back: Boolean, val again: Boolean,
    ) {
        data class Part(val id: String, val title: String, val detail: String, val say: String)
        data class Kept(val id: String, val name: String, val about: String, val colors: List<String>, val open: Boolean)
    }

    data class View(
        val intro: String,
        val sections: List<Section>,
        val options: List<Option>,
        /** Animal to what its own special thing is called. */
        val own: Map<String, String>,
        /** The part every face reads (FaceExtras), handed on whole. */
        val extras: JsonObject,
        /** The builder; null from an older PC. */
        val maker: Maker? = null,
    ) {
        fun option(id: String): Option? = options.firstOrNull { it.id == id }
        fun of(section: String): List<Option> = options.filter { it.section == section }

        /**
         * The tabs with something in them for this face: "Orb and skin" is the
         * characters' alone, and what the owner's own one wears is part of it,
         * so it is picked in the builder.
         */
        fun tabs(face: String): List<Tab> = TABS.filter { t ->
            when (t.id) {
                "person" -> of("person").any { it.suits(face) }
                "wear" -> face != "made"
                MAKE -> maker != null
                else -> true
            }
        }
    }

    private fun JsonObject.text(k: String): String? = (this[k] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull
    private fun JsonObject.list(k: String): List<JsonObject> = (this[k] as? JsonArray)?.mapNotNull { it as? JsonObject } ?: emptyList()

    private val SWATCH = Regex("#[0-9a-fA-F]{6}")
    private val PICS = Regex("[a-z]+")

    /** Null when it is not one (an older PC). An option this version cannot draw is left out, never guessed. */
    fun parse(body: JsonObject): View? {
        val extras = body["extras"] as? JsonObject ?: return null
        val options = body.list("options").mapNotNull { o ->
            val kind = o.text("kind") ?: return@mapNotNull null
            val raw = o["value"] as? JsonPrimitive ?: return@mapNotNull null
            val value: Any = when (kind) {
                "switch" -> raw.takeIf { !it.isString }?.booleanOrNull
                "choice", "day" -> raw.takeIf { it.isString }?.content
                "color" -> raw.takeIf { it.isString }?.content?.takeIf(SWATCH::matches)
                "slider" -> raw.takeIf { !it.isString }?.doubleOrNull
                else -> null
            } ?: return@mapNotNull null
            val choices = o.list("choices").mapNotNull { c -> Choice(c.text("id") ?: return@mapNotNull null, c.text("label") ?: return@mapNotNull null, c.text("swatch")?.takeIf(SWATCH::matches), c.text("off")) }
            if (kind == "choice" && choices.isEmpty()) return@mapNotNull null
            Option(o.text("id") ?: return@mapNotNull null, o.text("section") ?: return@mapNotNull null, o.text("label") ?: return@mapNotNull null, o.text("detail") ?: "", kind, value, choices,
                (o["faces"] as? JsonArray)?.mapNotNull { (it as? JsonPrimitive)?.contentOrNull },
                pics = o.text("pics")?.takeIf(PICS::matches), low = o.text("low") ?: "", high = o.text("high") ?: "")
        }
        if (options.isEmpty()) return null
        return View(
            intro = body.text("intro") ?: "",
            sections = body.list("sections").mapNotNull { s -> Section(s.text("id") ?: return@mapNotNull null, s.text("title") ?: "", s.text("detail") ?: "") },
            options = options,
            own = (body["own"] as? JsonObject)?.mapNotNull { (k, v) -> (v as? JsonObject)?.text("label")?.let { k to it } }?.toMap() ?: emptyMap(),
            extras = extras,
            maker = (body["maker"] as? JsonObject)?.let(::maker),
        )
    }

    private fun maker(m: JsonObject): Maker? {
        fun words(e: JsonElement?) = (e as? JsonArray)?.mapNotNull { (it as? JsonPrimitive)?.contentOrNull } ?: emptyList()
        fun yes(o: JsonObject, k: String) = (o[k] as? JsonPrimitive)?.booleanOrNull == true
        return Maker(
            name = m.text("name") ?: "", about = m.text("about") ?: "",
            sections = m.list("sections").mapNotNull { Maker.Part(it.text("id") ?: return@mapNotNull null, it.text("title") ?: "", it.text("detail") ?: "", it.text("say") ?: "") },
            ready = words(m["ready"]), sets = (m["sets"] as? JsonArray)?.map { s -> words(s).filter(SWATCH::matches) } ?: emptyList(),
            saved = m.list("saved").mapNotNull { Maker.Kept(it.text("id") ?: return@mapNotNull null, it.text("name") ?: "", it.text("about") ?: "", words(it["colors"]).filter(SWATCH::matches), yes(it, "open")) },
            back = yes(m, "back"), again = yes(m, "again"),
        ).takeIf { it.sections.isNotEmpty() }
    }

    /** "#rrggbb" as [hue 0..360, how strong 0..1, how light 0..1], and back: the phone has no colour picker of its own. */
    fun hsv(hex: String): FloatArray {
        val c = hex.drop(1).toInt(16)
        val r = (c shr 16 and 255) / 255f
        val g = (c shr 8 and 255) / 255f
        val b = (c and 255) / 255f
        val hi = maxOf(r, g, b)
        val d = hi - minOf(r, g, b)
        val h = when {
            d == 0f -> 0f
            hi == r -> 60f * (((g - b) / d + 6f) % 6f)
            hi == g -> 60f * ((b - r) / d + 2f)
            else -> 60f * ((r - g) / d + 4f)
        }
        return floatArrayOf(h, if (hi == 0f) 0f else d / hi, hi)
    }

    fun hex(h: Float, s: Float, v: Float): String {
        fun part(n: Int): Int {
            val k = (n + h / 60f) % 6f
            return Math.round(255f * (v - v * s * minOf(k, 4f - k).coerceIn(0f, 1f)))
        }
        return "#%02x%02x%02x".format(java.util.Locale.ROOT, part(5), part(3), part(1))
    }

    /** ONE change, as the PC takes it: `{"<option id>": value}`. */
    fun body(id: String, value: Any): String = JsonObject(
        mapOf(id to (when (value) { is Boolean -> JsonPrimitive(value); is Int -> JsonPrimitive(value); is Double -> JsonPrimitive(value); else -> JsonPrimitive(value.toString()) } as JsonElement)),
    ).toString()

    /**
     * Turning something off, sending it away or clearing it all always goes
     * out; anything else waits for a live link (rule 4), like every other
     * switch on this phone.
     */
    fun waitsForLink(id: String, value: Any): Boolean = !(value == false || value == "none" || (id == "away_minutes" && value != 0) || (id == "reset" && value == "plain"))

    /** What a choice is called on THIS animal. */
    fun choiceLabel(view: View, option: Option, choice: Choice, animal: String): String {
        val own = view.own[animal]
        return if (option.id == "item" && choice.id == "own" && own != null) "$own (only this one has it)" else choice.label
    }

    /** The line under the picture: today's holiday, or why it looks as it does. */
    fun whyLine(view: View): String {
        val now = view.extras["now"] as? JsonObject ?: return ""
        val day = now.text("holiday")?.takeIf { it.isNotEmpty() }?.let { view.option("hol_$it")?.label }
        if (day != null) return "Dressed up for $day."
        return now.text("why")?.takeIf { it.isNotBlank() }?.let { it.replaceFirstChar(Char::uppercase) + "." } ?: ""
    }

    /** "YYYY-MM-DD" of this holiday's next day, or null when it is off or not known. */
    fun nextDay(view: View, holiday: String): String? =
        (view.extras["coming"] as? JsonObject)?.entries?.filter { (it.value as? JsonPrimitive)?.contentOrNull == holiday }?.minOfOrNull { it.key }

    val MONTHS = listOf("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
    private val DAYS = listOf(31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)

    fun daysIn(month: Int): Int = DAYS.getOrElse(month - 1) { 31 }
    fun day(month: Int, day: Int): String = "%02d-%02d".format(java.util.Locale.ROOT, month, day)

    /** "03-09" as "March 9"; "" when it is not a day. */
    fun dayWords(value: String): String {
        val (m, d) = value.split("-").mapNotNull { it.toIntOrNull() }.takeIf { it.size == 2 } ?: return ""
        return if (m in 1..12 && d in 1..daysIn(m)) "${MONTHS[m - 1]} $d" else ""
    }

    /** What to say after a change: the PC's sentence, or the plain words of the failure. */
    fun replyLine(result: ApiResult<JsonObject>): String = when (result) {
        is ApiResult.Ok -> result.value.text("said") ?: result.value.text("error") ?: "Done."
        is ApiResult.Failed -> if (AnimalOptions.missing(result.error)) MISSING else PlainErrors.forApiError(result.error).text
    }
}
