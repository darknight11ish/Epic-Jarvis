package com.jarvis.client

import com.jarvis.client.face.CouncilPose
import com.jarvis.client.face.ExtrasFeed
import com.jarvis.client.face.ExtrasNow
import com.jarvis.client.face.FaceExtras
import com.jarvis.client.face.FaceWatch
import com.jarvis.client.face.Look
import com.jarvis.client.face.MiniAgent
import com.jarvis.client.face.OWN_ITEM
import com.jarvis.client.face.SERIOUS
import com.jarvis.client.face.SceneFacts
import com.jarvis.client.face.SkinTone
import com.jarvis.client.face.lookFor
import com.jarvis.client.face.partOfDay
import com.jarvis.client.face.placeSky
import java.io.File
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

/** What the face wears and does, from the PC's own document (jarvis_face_extras.py). */
class FaceExtrasTest {
    private val facts = SceneFacts(
        places = setOf("beach", "bamboo", "cave"), home = mapOf("redpanda" to "bamboo", "dragon" to "cave"),
        wear = mapOf("christmas" to "santa"), tint = emptyMap(), kinds = setOf("fox", "box"),
    )
    private val lens = floatArrayOf(2f, 3f)

    private fun doc(place: String = "none", item: String = "none", picked: String = item, more: String = "", trick: String = """{"n":0,"at":0}""") =
        FaceExtras.of(
            Json.parseToJsonElement(
                """{"v":{"item":"$picked","place":"$place","tricks":true,"helpers":"1","helper_kind":"fox","watch_face":true$more},
                "now":{"place":"$place","item":"$item","why":"it's raining"},"coming":{"2026-12-25":"christmas","2026-10-31":"unheard_of"},
                "trick":$trick,"away_until":0}""",
            ).jsonObject,
        )!!

    private fun ExtrasFeed.run(state: FaceState = FaceState.IDLE, sec: Float = 2f, day: String = "2026-12-22", still: Boolean = false, serious: Boolean = false) =
        repeat((sec * 30).toInt()) { step(1 / 30f, "redpanda", state, calm = false, still = still, serious = serious, today = day, trickLens = lens) }

    @Before
    fun clean() { ExtrasNow.resetForTest(); ExtrasNow.facts = facts }

    @After
    fun tidy() { ExtrasNow.resetForTest(); ExtrasNow.facts = null }

    @Test
    fun an_older_PC_says_nothing_and_nothing_shows() {
        assertNull(FaceExtras.of(null))
        assertNull(FaceExtras.of(Json.parseToJsonElement("""{"still":true}""").jsonObject))
        val feed = ExtrasFeed()
        feed.run()
        assertFalse(feed.snapshot().any)
    }

    @Test
    fun home_and_its_own_thing_are_each_animals_own() {
        assertEquals("bamboo", lookFor(doc("home", "own"), "redpanda", "2026-12-22", facts).place)
        assertEquals("cave", lookFor(doc("home", "own"), "dragon", "2026-12-22", facts).place)
        assertEquals("crown", lookFor(doc("home", "own"), "dragon", "2026-12-22", facts).item)
        // A place this version has not heard of is no place, never a crash.
        assertEquals("", lookFor(doc("moonbase"), "dragon", "2026-12-22", facts).place)
    }

    /** The PC's own answers (tools/gen_face_extras_cases.py) for "Follow the day and weather". */
    private val followed = Json.parseToJsonElement(javaClass.getResource("/face-extras.json")!!.readText()).jsonObject["follow"]!!.jsonObject

    private val all = facts.copy(places = facts.places + setOf("meadow", "beach", "oldtree"))

    @Test
    fun following_the_day_and_weather_shows_what_the_PC_says() {
        val x = FaceExtras.of(followed["cold"]!!.jsonObject)!!
        assertEquals(Look("bamboo", "scarf"), lookFor(x, "redpanda", "2026-12-22", all))
        assertEquals("the owner's own hat stays on", "party", lookFor(FaceExtras.of(followed["own_hat"]!!.jsonObject), "whiz", "2026-12-22", all).item)
        // A holiday still dresses it, since nobody picked the scarf.
        assertEquals("santa", lookFor(x, "redpanda", "2026-12-25", all).item)
    }

    @Test
    fun out_of_the_PCs_reach_it_goes_by_this_phones_clock_and_never_by_old_weather() {
        val x = FaceExtras.of(followed["cold"]!!.jsonObject)!!
        assertEquals(Look("oldtree", ""), lookFor(x, "redpanda", "2026-12-22", all, "night"))
        assertEquals(Look("meadow", ""), lookFor(x, "redpanda", "2026-12-22", all, "morning"))
        assertEquals("party", lookFor(FaceExtras.of(followed["own_hat"]!!.jsonObject), "whiz", "2026-12-22", all, "evening").item)
        for (h in 0..23) assertEquals("$h", followed["hours"]!!.jsonObject["$h"]!!.jsonPrimitive.content, partOfDay(h))
        // Only while the PC is away, and only while something follows.
        ExtrasNow.apply(x)
        assertEquals("", ExtrasNow.partNow())
        ExtrasNow.alone = true
        assertTrue(ExtrasNow.partNow().isNotEmpty())
        ExtrasNow.apply(doc("home", "own"))
        assertEquals("", ExtrasNow.partNow())
    }

    @Test
    fun a_holiday_dresses_every_animal_the_same_and_only_that_day() {
        for (id in OWN_ITEM.keys) assertEquals("santa", lookFor(doc(), id, "2026-12-25", facts).item)
        assertEquals("", lookFor(doc(), "redpanda", "2026-12-26", facts).item)
        // The owner's own pick stays on; the day lends it its colours only.
        val mine = lookFor(doc(item = "scarf"), "redpanda", "2026-12-25", facts)
        assertEquals("scarf", mine.item)
        assertEquals("christmas", mine.hol)
        assertEquals("", lookFor(doc(), "redpanda", "2026-10-31", facts).hol)
    }

    @Test
    fun the_place_is_there_at_once_and_a_change_fades() {
        ExtrasNow.apply(doc("beach"))
        val feed = ExtrasFeed()
        feed.run(sec = 0.04f)
        assertEquals(1f, feed.snapshot().placeR, 0f)
        ExtrasNow.apply(doc("bamboo"))
        feed.run(sec = 0.2f)
        assertEquals("beach", feed.snapshot().place)
        assertTrue(feed.snapshot().placeR < 1f)
        feed.run(sec = 2f)
        assertEquals("bamboo", feed.snapshot().place)
        // Over other apps the screen shows through: never a place there.
        val out = ExtrasFeed(floating = true)
        out.run()
        assertEquals(0f, out.snapshot().placeR, 0f)
    }

    @Test
    fun nothing_festive_or_playful_over_a_card_or_a_mistake() {
        ExtrasNow.apply(doc("beach"))
        ExtrasNow.watching(pcOn = true, pcPaused = false, pcEnding = true, phoneLeftMs = null)
        for (state in listOf(FaceState.APPROVAL, FaceState.ERROR)) {
            val feed = ExtrasFeed()
            feed.run(FaceState.THINKING, day = "2026-12-25")
            assertTrue(feed.snapshot().let { it.crew > 0f && it.lens > 0f && it.soon > 0f && it.holR > 0f })
            feed.run(state, day = "2026-12-25")
            assertTrue(feed.snapshot().let { it.crew == 0f && it.lens == 0f && it.soon == 0f && it.holR == 0f && it.back == 0f })
            // And the place behind it holds still.
            val before = feed.snapshot().placeT
            feed.run(state)
            assertEquals(before, feed.snapshot().placeT, 0.0)
        }
    }

    @Test
    fun watching_opens_the_lens_and_a_pause_turns_its_back() {
        ExtrasNow.apply(doc())
        ExtrasNow.watching(true, false, false, null)
        val feed = ExtrasFeed()
        feed.run()
        assertEquals(1f, feed.snapshot().lens, 0f)
        assertEquals(0f, feed.snapshot().soon, 0f)
        ExtrasNow.watching(true, true, false, null)
        assertEquals(FaceWatch.PAUSED, ExtrasNow.watch)
        feed.run()
        assertEquals(1f, feed.snapshot().back, 0f)
        assertEquals(0f, feed.snapshot().open, 0f)
        // This phone's own: nearly over in its last two minutes.
        ExtrasNow.watching(false, false, false, 90_000L)
        feed.run()
        assertEquals(1f, feed.snapshot().soon, 0f)
        // "Show Watch with me on the face" off: the plain sign alone.
        ExtrasNow.apply(doc(more = ""","watch_face":false"""))
        feed.run()
        assertEquals(0f, feed.snapshot().lens, 0f)
    }

    @Test
    fun a_trick_asked_for_plays_once_and_an_old_one_never() {
        ExtrasNow.apply(doc(trick = """{"n":4,"at":1000}"""), nowMs = 1_000_000)
        assertEquals(0L, ExtrasNow.trickN)
        ExtrasNow.apply(doc(trick = """{"n":5,"at":1000}"""), nowMs = 1_001_000)
        ExtrasNow.apply(doc(trick = """{"n":5,"at":1000}"""), nowMs = 1_002_000)
        assertEquals(1L, ExtrasNow.trickN)
        // Heard late (the phone was out of reach): not played hours after.
        ExtrasNow.apply(doc(trick = """{"n":6,"at":1000}"""), nowMs = 9_000_000)
        assertEquals(1L, ExtrasNow.trickN)
    }

    @Test
    fun a_move_asked_for_by_name_is_that_one_and_a_tap_is_the_next_in_turn() {
        ExtrasNow.apply(doc(trick = """{"n":4,"at":1000}"""), nowMs = 1_000_000)
        ExtrasNow.apply(doc(trick = """{"n":5,"at":1000,"move":2}"""), nowMs = 1_001_000)
        assertEquals(2, ExtrasNow.trickMove)
        ExtrasNow.apply(doc(trick = """{"n":6,"at":1000}"""), nowMs = 1_002_000)
        assertEquals(-1, ExtrasNow.trickMove)
        ExtrasNow.trick()
        assertEquals(-1, ExtrasNow.trickMove)
    }

    @Test
    fun a_tap_is_a_trick_only_for_an_idle_animal_with_the_switch_on() {
        ExtrasNow.apply(doc())
        assertTrue(ExtrasNow.tapIsTrick(true, FaceState.IDLE))
        assertFalse(ExtrasNow.tapIsTrick(false, FaceState.IDLE))
        assertFalse(ExtrasNow.tapIsTrick(true, FaceState.APPROVAL))
        ExtrasNow.apply(doc(more = ""","tricks":false"""))
        assertFalse(ExtrasNow.tapIsTrick(true, FaceState.IDLE))
        ExtrasNow.apply(doc())
        val feed = ExtrasFeed()
        ExtrasNow.trick()
        feed.run(sec = 0.1f)
        assertEquals(0, feed.snapshot().trick)
        feed.run(sec = 0.1f, still = true)
        assertEquals(-1, feed.snapshot().trick)
        feed.run(sec = 0.1f, serious = true)
        assertEquals(-1, feed.snapshot().trick)
    }

    @Test
    fun helpers_come_for_work_and_stay_only_while_hanging_out() {
        ExtrasNow.apply(doc())
        val home = ExtrasFeed()
        home.run()
        assertEquals(0f, home.snapshot().crew, 0f)
        home.run(FaceState.THINKING)
        assertEquals(1f, home.snapshot().crew, 0f)
        assertEquals("fox", home.snapshot().crewKind)
        home.run(sec = 6f)
        assertEquals(0f, home.snapshot().crew, 0f)
        // "A little helper" alone, over other apps: the face steps out, even with helpers at none.
        ExtrasNow.apply(doc(more = ""","helpers":"0","hang":true,"hang_who":"helper""""))
        val out = ExtrasFeed(floating = true)
        out.run()
        assertEquals(1f, out.snapshot().crew, 0f)
        assertEquals(1, out.snapshot().crewN)
        assertEquals(1f, out.snapshot().hide, 0f)
        // Something needs the owner: the face itself is back.
        out.run(FaceState.APPROVAL)
        assertEquals(0f, out.snapshot().hide, 0f)
    }

    @Test
    fun mini_agents_take_the_little_helpers_place_and_an_approval_holds_them_still() {
        ExtrasNow.apply(doc())
        val feed = ExtrasFeed()
        feed.run(FaceState.THINKING)
        assertEquals(null, feed.snapshot().agents)
        val two = listOf(MiniAgent("fox", "working"), MiniAgent("moth", "needs_you"))
        ExtrasNow.agents(two, 60_000)
        feed.run(FaceState.THINKING)
        assertEquals(two, feed.snapshot().agents)
        assertEquals(1f, feed.snapshot().crew, 0f)
        assertFalse(feed.snapshot().agentsStill)
        // Minutes of steady work do not ask for the full frame rate.
        assertFalse(feed.lively())
        feed.run(FaceState.APPROVAL)
        assertEquals(two, feed.snapshot().agents)
        assertTrue(feed.snapshot().agentsStill)
        // Something is wrong, or it is serious: nobody.
        feed.run(FaceState.ERROR)
        assertEquals(null, feed.snapshot().agents)
        feed.run(FaceState.THINKING, serious = true)
        assertEquals(null, feed.snapshot().agents)
        // The owner's own setting: Off, and Calm.
        ExtrasNow.apply(doc(more = ""","agents":"off""""))
        feed.run(FaceState.IDLE)
        assertEquals(null, feed.snapshot().agents)
        ExtrasNow.apply(doc(more = ""","agents":"gentle""""))
        feed.run(FaceState.IDLE)
        assertEquals(two, feed.snapshot().agents)
        assertTrue(feed.snapshot().agentsStill)
        // The job is over.
        ExtrasNow.agents(emptyList(), 0)
        feed.run(FaceState.IDLE)
        assertEquals(null, feed.snapshot().agents)
        assertEquals(0f, feed.snapshot().crew, 0f)
    }

    @Test
    fun mini_agents_nobody_has_mentioned_for_a_minute_are_gone() {
        val one = listOf(MiniAgent("fox", "working"))
        ExtrasNow.agents(one, 60_000, now = 1_000L)
        assertEquals(one, ExtrasNow.agentsAt(1_000L + 59_000_000_000L))
        assertEquals(emptyList<MiniAgent>(), ExtrasNow.agentsAt(1_000L + 60_000_000_000L))
    }

    @Test
    fun it_naps_only_while_hanging_out_and_a_touch_wakes_it() {
        ExtrasNow.apply(doc(more = ""","hang":true,"hang_idle":"nap""""))
        val out = ExtrasFeed(floating = true)
        out.run(sec = 200f)
        assertEquals(FaceState.STANDBY, out.resting(FaceState.IDLE, still = false))
        out.touched()
        assertEquals(FaceState.IDLE, out.resting(FaceState.IDLE, still = false))
        val home = ExtrasFeed()
        home.run(sec = 200f)
        assertEquals(FaceState.IDLE, home.resting(FaceState.IDLE, still = false))
    }

    @Test
    fun the_owners_own_weather_reaches_the_place() {
        assertEquals("snow", placeSky(0.5, 0.5, 1.0, true, 12)["weather"])
        assertEquals("rain", placeSky(0.0, 0.5, 1.0, true, 12)["weather"])
        assertEquals("sun", placeSky(0.0, 0.0, 0.1, true, 12)["weather"])
        assertEquals("", placeSky(0.0, 0.0, 0.1, false, 12)["weather"])
        assertEquals("night", placeSky(0.0, 0.0, 0.0, true, 23)["hour"])
    }

    /** The one list kept by hand here is the one the shaders were made from. */
    @Test
    fun each_animals_own_thing_is_the_one_that_was_drawn_for_it() {
        val json = Json.parseToJsonElement(File("src/main/assets/critter-wear.json").readText()).jsonObject
        assertEquals(json["own"]!!.jsonObject.mapValues { it.value.jsonPrimitive.content }, OWN_ITEM)
        val tint = json["council"]!!.jsonObject["tint"]!!.jsonObject
        assertEquals(tint.filterValues { "leafcrown" in it.jsonObject }.keys, SERIOUS)
        assertEquals(15, tint.size)
    }

    @Test
    fun a_serious_character_gets_a_wreath_not_a_paper_hat_unless_the_owner_picked_the_hat() {
        val party = facts.copy(wear = mapOf("christmas" to "party"))
        assertEquals("leafcrown", lookFor(doc(), "steward", "2026-12-25", party).item)
        assertEquals("party", lookFor(doc(), "whiz", "2026-12-25", party).item)
        assertEquals("party", lookFor(doc(), "redpanda", "2026-12-25", party).item)
        assertEquals("party", lookFor(doc(item = "party"), "steward", "2026-12-22", party).item)
    }

    @Test
    fun the_orb_is_off_unless_switched_on_and_it_fades() {
        ExtrasNow.apply(doc())
        val feed = ExtrasFeed()
        feed.run()
        assertEquals(0f, feed.snapshot().orb, 0f)
        assertEquals("own", feed.snapshot().skin)
        ExtrasNow.apply(doc(more = ""","orb":true,"skin_redpanda":"5w""""))
        feed.run(sec = 0.1f)
        assertTrue(feed.snapshot().orb.let { it > 0f && it < 1f })
        assertTrue(feed.lively())
        feed.run()
        assertEquals(1f, feed.snapshot().orb, 0f)
        assertEquals("5w", feed.snapshot().skin)
    }

    /** The desktop's `skinUniforms` for the Steward (faces.html): skin, lips, palms. */
    @Test
    fun a_skin_tone_is_the_same_colour_on_the_phone_as_on_the_PC() {
        val pc = mapOf(
            "own" to floatArrayOf(0.40000f, 0.20000f, 0.12500f, 0.36000f, 0.13500f, 0.10500f, 0.40368f, 0.20276f, 0.12960f),
            "1n" to floatArrayOf(0.42878f, 0.30640f, 0.22860f, 0.39146f, 0.16969f, 0.15889f, 0.42737f, 0.29179f, 0.21603f),
            "3w" to floatArrayOf(0.49528f, 0.24925f, 0.11673f, 0.43225f, 0.13584f, 0.08262f, 0.48746f, 0.24569f, 0.12019f),
            "5c" to floatArrayOf(0.36074f, 0.14288f, 0.09034f, 0.34570f, 0.08428f, 0.07155f, 0.37360f, 0.15853f, 0.10328f),
            "10w" to floatArrayOf(0.04316f, 0.01632f, 0.00874f, 0.07820f, 0.01598f, 0.01718f, 0.22545f, 0.11243f, 0.07707f),
        )
        for ((tone, want) in pc) {
            val u = SkinTone.uniforms(floatArrayOf(0.4f, 0.2f, 0.125f), floatArrayOf(0.36f, 0.135f, 0.105f), tone)
            val got = u.getValue("uSkin") + u.getValue("uLip") + u.getValue("uPalmSkin")
            for (i in want.indices) assertEquals("$tone $i", want[i], got[i], 0.0002f)
        }
    }

    /** A whole figure from 200 dp up; the head and shoulders on the smallest (the desktop's `councilFrame`). */
    @Test
    fun a_character_comes_closer_when_it_is_small() {
        assertEquals(1f, CouncilPose.frame(320f)[0], 0f)
        assertEquals(0f, CouncilPose.frame(200f)[1], 0f)
        assertEquals(1.54f, CouncilPose.frame(120f)[0], 0.01f)
        assertEquals(2.6f, CouncilPose.frame(44f)[0], 0.001f)
        assertEquals(2.6f, CouncilPose.frame(20f)[0], 0.001f)
    }
}
