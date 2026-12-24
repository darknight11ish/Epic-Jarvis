package com.jarvis.client

import com.jarvis.client.net.FaceStudio
import com.jarvis.client.ui.OpenPlace
import com.jarvis.client.ui.Screen
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** The phone's Face studio, against the PC's own answer (tools/gen_face_extras_cases.py writes the fixture). */
class FaceStudioTest {
    private val body = Json.parseToJsonElement(
        checkNotNull(javaClass.getResource("/face-extras.json")).readText(),
    ).jsonObject["view"]!!.jsonObject
    private val view = FaceStudio.parse(body)!!

    @Test
    fun every_option_the_PC_lists_is_on_exactly_one_tab() {
        val sections = { t: FaceStudio.Tab -> if (t.id == FaceStudio.MAKE) view.maker!!.sections.map { it.id } else t.sections }
        val shown = FaceStudio.TABS.flatMap { t -> listOfNotNull(t.pictures) + t.also + sections(t).flatMap { s -> view.of(s).map { it.id } } }
        assertEquals("an option twice", shown.size, shown.toSet().size)
        assertEquals(view.options.map { it.id }.toSet(), shown.toSet())
        assertEquals("one the phone cannot read", body["options"]!!.let { (it as kotlinx.serialization.json.JsonArray).size }, view.options.size)
        for (t in FaceStudio.TABS.drop(1).filter { it.id != FaceStudio.MAKE }) assertTrue("${t.id} says how to ask", t.say.isNotBlank())
    }

    @Test
    fun orb_and_skin_are_offered_only_for_who_has_them() {
        assertFalse(view.tabs("redpanda").any { it.id == "person" })
        assertTrue(view.tabs("oracle").any { it.id == "person" })
        fun rows(face: String) = view.of("person").filter { it.suits(face) }.map { it.id }
        assertEquals(listOf("orb"), rows("oracle"))
        assertEquals(listOf("orb", "skin_steward"), rows("steward"))
        assertFalse("the orb starts off", view.option("orb")!!.on)
        val tones = view.option("skin_steward")!!.choices.filter { it.swatch != null }
        assertEquals(30, tones.size)
        assertEquals(3, tones.groupBy { it.label.substringAfterLast(", ") }.size)
        // Every one of those fifteen is a face this app draws, and the other way round.
        assertEquals(com.jarvis.client.face.Faces.all.filterIsInstance<com.jarvis.client.face.CouncilFace>().map { it.id }.toSet() + "made", view.option("orb")!!.faces!!.toSet())
    }

    @Test
    fun the_builder_has_every_part_with_a_picture_to_each() {
        val m = view.maker!!
        assertEquals("made_start", m.sections.first().id)
        assertEquals("made_saved", m.sections.last().id)
        for (s in m.sections) assertTrue("${s.id} says how to ask", s.title.isNotBlank() && s.say.isNotBlank())
        for (s in m.sections.drop(1).dropLast(1)) assertTrue("${s.id} is empty", view.of(s.id).isNotEmpty())
        assertEquals(10, m.ready.size)
        assertTrue(m.sets.isNotEmpty() && m.sets.all { it.size == m.sets[0].size })
        assertEquals("made on the fixture's PC", 1, m.saved.size)
        assertTrue(m.back)
        val made = view.options.filter { it.id.startsWith("made_") }
        assertTrue("a colour as itself, and a size as an amount", made.filter { it.kind == "color" }.all { it.picked.startsWith("#") && it.choices.all { c -> c.swatch == c.id } })
        assertTrue(made.filter { it.kind == "slider" }.let { s -> s.isNotEmpty() && s.all { it.amount in 0f..1f && it.low.isNotBlank() && it.high.isNotBlank() } })
        // A strip has one square to each choice, in the PC's own order (tools/gen of the pictures); the header says how wide it is.
        for ((strip, n) in made.filter { it.pics != null }.map { it.pics!! to it.choices.size } + ("ready" to m.ready.size)) {
            val f = listOf("src/main/assets/made/$strip.webp", "app/src/main/assets/made/$strip.webp").map { java.io.File(it) }.first { it.exists() }
            val (w, h) = webpSize(f.readBytes())
            assertEquals("$strip has $n pictures", n, w / h)
            assertEquals(0, w % h)
        }
        assertFalse("what it wears is part of it", view.tabs("made").any { it.id == "wear" })
        assertTrue(view.tabs("redpanda").any { it.id == "wear" })
        assertTrue(view.tabs("redpanda").any { it.id == FaceStudio.MAKE })
        assertFalse("an older PC has no builder", view.copy(maker = null).tabs("made").any { it.id == FaceStudio.MAKE })
    }

    /** Width and height out of a WebP's first bytes (lossy or extended). */
    private fun webpSize(b: ByteArray): Pair<Int, Int> {
        fun at(i: Int) = b[i].toInt() and 255
        return when (String(b, 12, 4, Charsets.US_ASCII)) {
            "VP8X" -> (1 + at(24) + (at(25) shl 8) + (at(26) shl 16)) to (1 + at(27) + (at(28) shl 8) + (at(29) shl 16))
            "VP8 " -> ((at(26) + (at(27) shl 8)) and 0x3fff) to ((at(28) + (at(29) shl 8)) and 0x3fff)
            else -> error("not one this test reads")
        }
    }

    @Test
    fun any_color_comes_back_as_it_went() {
        for (hex in listOf("#000000", "#ffffff", "#2f6f8f", "#c8602a", "#808080", "#ff00ff", "#0a0b0c", "#5a8a4a")) {
            val (h, s, v) = FaceStudio.hsv(hex)
            assertEquals(hex, FaceStudio.hex(h, s, v))
        }
        assertEquals("the end of the bar is the start of it", FaceStudio.hex(0f, 1f, 1f), FaceStudio.hex(360f, 1f, 1f))
        assertEquals("""{"made_size_tall":0.62}""", FaceStudio.body("made_size_tall", 0.62))
    }

    @Test
    fun an_older_PC_is_not_half_a_studio() {
        assertNull(FaceStudio.parse(Json.parseToJsonElement("""{"available":false}""").jsonObject))
        assertNull(FaceStudio.parse(Json.parseToJsonElement("""{"values":{}}""").jsonObject))
        assertTrue(FaceStudio.MISSING.contains("Update Atlas"))
    }

    @Test
    fun taking_something_away_never_waits_and_everything_else_does() {
        assertFalse(FaceStudio.waitsForLink("hang", false))
        assertFalse(FaceStudio.waitsForLink("item", "none"))
        assertFalse(FaceStudio.waitsForLink("away_minutes", 60))
        assertFalse(FaceStudio.waitsForLink("reset", "plain"))
        assertTrue(FaceStudio.waitsForLink("hang", true))
        assertTrue(FaceStudio.waitsForLink("item", "beanie"))
        assertTrue(FaceStudio.waitsForLink("away_minutes", 0))
        assertTrue(FaceStudio.waitsForLink("reset", "default"))
    }

    @Test
    fun one_change_at_a_time_as_the_PC_takes_it() {
        assertEquals("""{"hang":true}""", FaceStudio.body("hang", true))
        assertEquals("""{"away_minutes":60}""", FaceStudio.body("away_minutes", 60))
        assertEquals("""{"place":"beach"}""", FaceStudio.body("place", "beach"))
    }

    @Test
    fun a_birthday_is_a_day_and_never_a_year() {
        assertEquals("03-09", FaceStudio.day(3, 9))
        assertEquals("March 9", FaceStudio.dayWords("03-09"))
        assertEquals("February 29", FaceStudio.dayWords("02-29"))
        assertEquals("", FaceStudio.dayWords("02-30"))
        assertEquals("", FaceStudio.dayWords(""))
        assertEquals(29, FaceStudio.daysIn(2))
    }

    @Test
    fun each_animals_own_thing_is_named_on_its_own_tile() {
        val item = view.option("item")!!
        val own = item.choices.first { it.id == "own" }
        assertTrue(FaceStudio.choiceLabel(view, item, own, "dragon").endsWith("(only this one has it)"))
        assertEquals(own.label, FaceStudio.choiceLabel(view, item, own, "nobody"))
    }

    @Test
    fun it_is_the_newest_screen_and_can_be_asked_for_by_name() {
        assertEquals(Screen.FACE_STUDIO, Screen.entries.last())
        assertEquals(OpenPlace.Where.Go(Screen.FACE_STUDIO, null), OpenPlace.whereFor("face-studio"))
    }
}
