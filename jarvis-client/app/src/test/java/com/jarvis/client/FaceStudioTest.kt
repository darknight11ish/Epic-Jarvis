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
        val shown = FaceStudio.TABS.flatMap { t -> listOfNotNull(t.pictures) + t.also + t.sections.flatMap { s -> view.of(s).map { it.id } } }
        assertEquals("an option twice", shown.size, shown.toSet().size)
        assertEquals(view.options.map { it.id }.toSet(), shown.toSet())
        assertEquals("one the phone cannot read", body["options"]!!.let { (it as kotlinx.serialization.json.JsonArray).size }, view.options.size)
        for (t in FaceStudio.TABS.drop(1)) assertTrue("${t.id} says how to ask", t.say.isNotBlank())
    }

    @Test
    fun orb_and_skin_are_offered_only_for_who_has_them() {
        fun label(face: String) = view.tabs(face).firstOrNull { it.id == "person" }?.label
        assertEquals("Orb", label("redpanda"))
        assertEquals("Orb", label("oracle"))
        assertEquals("Orb and skin", label("steward"))
        // Nothing to put away: the monkey's orb is its banana, the robot has none, and a classic face holds nothing.
        for (face in listOf("monkey", "robot", "arc")) assertNull(face, label(face))
        fun rows(face: String) = view.of("person").filter { it.suits(face) }.map { it.id }
        assertEquals(listOf("orb_animals"), rows("redpanda"))
        assertTrue("an animal's orb starts on", view.option("orb_animals")!!.on)
        assertEquals(com.jarvis.client.face.OrbAway.ANIMALS, view.option("orb_animals")!!.faces!!.toSet())
        assertEquals(listOf("orb"), rows("oracle"))
        assertEquals(listOf("orb", "skin_steward"), rows("steward"))
        assertFalse("the orb starts off", view.option("orb")!!.on)
        val tones = view.option("skin_steward")!!.choices.filter { it.swatch != null }
        assertEquals(30, tones.size)
        assertEquals(3, tones.groupBy { it.label.substringAfterLast(", ") }.size)
        // Every one of those fifteen is a face this app draws, and the other way round.
        assertEquals(com.jarvis.client.face.Faces.all.filterIsInstance<com.jarvis.client.face.CouncilFace>().map { it.id }.toSet(), view.option("orb")!!.faces!!.toSet())
    }

    @Test
    fun four_tabs_and_every_screenful_is_under_one() {
        assertEquals(listOf("Face", "Look", "Orb and skin", "More"), FaceStudio.groups(view.tabs("steward")).map { it.second })
        assertEquals(listOf("Face", "Look", "Orb", "More"), FaceStudio.groups(view.tabs("redpanda")).map { it.second })
        assertEquals(listOf("Face", "Look", "More"), FaceStudio.groups(view.tabs("robot")).map { it.second })
        for (t in FaceStudio.TABS) assertTrue("${t.id} is under no tab", FaceStudio.GROUPS.any { it.first == t.group })
        fun under(group: String) = view.tabs("steward").filter { it.group == group }.map { it.id }
        assertEquals(listOf("wear", "place", "holidays"), under("look"))
        assertEquals(listOf("choose", "music", "moving", "extras", "emoji"), under("more"))
    }

    @Test
    fun skin_is_picked_in_two_steps() {
        val own = view.option("skin_steward")!!
        assertEquals("own", own.picked)
        assertEquals((1..10).map { "${it}n" }, FaceStudio.skinShades(own).map { it.id })
        assertEquals("Deep", FaceStudio.skinShades(own)[7].label)
        assertTrue("no second step until a shade is picked", FaceStudio.skinUndertones(own).isEmpty())
        val warm = own.copy(value = "8w")
        assertEquals((1..10).map { "${it}w" }, FaceStudio.skinShades(warm).map { it.id })
        assertEquals(listOf("8w" to "Warm", "8n" to "Neutral", "8c" to "Cool"), FaceStudio.skinUndertones(warm).map { it.id to it.label })
        // Both steps together still reach all thirty the PC lists.
        val reached = (1..10).flatMap { d -> FaceStudio.skinUndertones(own.copy(value = "${d}n")).map { it.id } }
        assertEquals(own.choices.filter { it.swatch != null }.map { it.id }.toSet(), reached.toSet())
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
    fun it_stays_after_the_older_screens_and_can_be_asked_for_by_name() {
        // Screens are only ever added at the end (the back stack is saved as names).
        assertTrue(Screen.FACE_STUDIO.ordinal > Screen.EDIT_HUD.ordinal)
        assertEquals(OpenPlace.Where.Go(Screen.FACE_STUDIO, null), OpenPlace.whereFor("face-studio"))
    }
}
