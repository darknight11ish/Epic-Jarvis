package com.jarvis.client

import com.jarvis.client.net.ApiError
import com.jarvis.client.net.Approvals
import com.jarvis.client.net.DesktopWrite
import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.Skills
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.boolean
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Skills on Mind, read the way the desktop's Brain window reads them
 * (`brain.js`, the skills list), and removed the way it removes them
 * (`brain.rs`, `brain_remove_skill`).
 */
class SkillsTest {

    private fun obj(json: String): JsonObject = JarvisJson.parseToJsonElement(json).jsonObject

    @Test
    fun eachSkillIsReadAsTheDesktopReadsIt() {
        val list = Skills.read(
            obj(
                """{"skills":[
                    {"name":"weather","verdict":"clean","description":"Looks up the forecast",
                     "path":"skills/weather.py","notes":["asks for a city first",{"note":"slow on Mondays"},{"text":""}]},
                    {"id":"mailer","scan":"flagged: sends email","summary":"Sends mail"},
                    {"ok":false},
                    {}]}""",
            ),
        )!!
        assertEquals(listOf("weather", "mailer", "(unnamed)", "(unnamed)"), list.map { it.title })
        assertEquals(
            listOf(
                "Looks up the forecast", "skills/weather.py",
                "Atlas's note: “asks for a city first”",
                "Atlas's note: “slow on Mondays”",
            ),
            list[0].lines,
        )
        assertTrue(list[0].clean)
        assertEquals("mailer", list[1].name)
        assertFalse(list[1].clean)
        assertEquals("flagged", list[2].verdict)
        assertEquals("clean", list[3].verdict)
    }

    @Test
    fun aSkillWithNoNameOffersNothingToRemove() {
        val list = Skills.read(obj("""{"skills":[{"verdict":"clean"}]}"""))!!
        assertNull(list.single().name)
    }

    @Test
    fun aBareListIsReadToo() {
        // `probe` hands a bare array over as `items`.
        assertEquals(1, Skills.read(obj("""{"items":[{"name":"x"}]}"""))!!.size)
    }

    @Test
    fun anAnswerWithNoListIsLeftToTheOldView() {
        assertNull(Skills.read(obj("""{"available":true,"dir":"skills"}""")))
    }

    @Test
    fun theRemoveBodyIsTheDesktops() {
        val body = obj(Skills.removeBody("weather \"v2\""))
        assertEquals(setOf("name", "remove"), body.keys)
        assertEquals("weather \"v2\"", body["name"]!!.jsonPrimitive.content)
        assertTrue(body["remove"]!!.jsonPrimitive.boolean)
    }

    @Test
    fun whatIsSaidAfterwardsFollowsTheAnswer() {
        assertEquals("Removed weather.", Skills.removeSaid("weather", DesktopWrite.Outcome.Done(null)))
        val waiting = Skills.removeSaid("weather", DesktopWrite.Outcome.Waiting(null))
        assertTrue(waiting.startsWith("Waiting for your approval to remove weather."))
        assertTrue(waiting.contains(Approvals.WHERE))
        assertEquals("Not removed. It is in use.", Skills.removeSaid("weather", DesktopWrite.Outcome.Refused("It is in use.")))
        assertTrue(Skills.removeWarning("weather").contains("cannot be undone"))
        assertTrue(Skills.failure(ApiError.NotFound)!!.contains("cannot remove skills"))
        assertNull(Skills.failure(ApiError.BadToken))
    }

    @Test
    fun turnedOffSkillsAreReadFromTheMenu() {
        val off = Skills.readOff(
            obj("""{"skills":[{"name":"a"}],"off":[{"name":"weather","description":"Forecast"},{"name":"mailer"},{"description":"no name"}]}"""),
        )
        assertEquals(listOf("weather", "mailer"), off.map { it.name })
        assertEquals("Forecast", off[0].description)
        assertNull(off[1].description)
        assertTrue(Skills.readOff(null).isEmpty())
        assertTrue(Skills.readOff(obj("""{"skills":[]}""")).isEmpty())
    }

    @Test
    fun aTurnedOffSkillCarriesWhatThePcSaysItNeeds() {
        val off = Skills.readOff(
            obj("""{"off":[{"name":"wx","expects":"This skill expects: the program curl.","wont_work":"Probably won't work here as it is: it needs the program curl."},{"name":"plain"}]}"""),
        )
        assertEquals("This skill expects: the program curl.", off[0].expects)
        assertTrue(off[0].wontWork!!.startsWith("Probably won't work here"))
        assertNull(off[1].expects)
        assertNull(off[1].wontWork)
    }

    @Test
    fun anAddOnCheckCanOnlyBeAddedWhenThePcSaysSo() {
        assertEquals(setOf("source"), obj(Skills.checkBody(" clawhub:calm ")).keys)
        assertTrue(obj(Skills.checkBody("clawhub:calm", add = true))["add"]!!.jsonPrimitive.boolean)
        assertTrue(Skills.readCheck(obj("""{"state":"working","words":"Waiting."}""")).working)
        val ok = Skills.readCheck(obj("""{"state":"done","words":"Fine.","can_add":true,"source":"clawhub:calm@1.0.0"}"""))
        assertEquals("clawhub:calm@1.0.0", ok.addable)
        val no = Skills.readCheck(obj("""{"state":"done","words":"No.","can_add":false,"source":"clawhub:x"}"""))
        assertNull(no.addable)
    }

    @Test
    fun aSelfTestSendsTheNameAndTheRequest() {
        val body = obj(Skills.tryBody(" weather ", "rain?"))
        assertEquals(setOf("name", "ask"), body.keys)
    }

    @Test
    fun aDraftSendsOnlyTheRequestAndShowsTheText() {
        assertEquals(setOf("want"), obj(Skills.draftBody(" plan my week ")).keys)
        val said = Skills.draftSaid(obj("""{"words":"Drafted.","text":"# Plan"}"""))
        assertEquals("Drafted.\n\n# Plan", said)
    }

    @Test
    fun theStateBodyIsTheDesktopsAndNeverRemoves() {
        val body = obj(Skills.stateBody("weather", false))
        assertEquals(setOf("name", "on"), body.keys)
        assertFalse(body["on"]!!.jsonPrimitive.boolean)
        assertTrue(obj(Skills.stateBody("weather", true))["on"]!!.jsonPrimitive.boolean)
    }

    @Test
    fun whatIsSaidAfterASwitchFollowsTheAnswer() {
        assertTrue(Skills.stateSaid("w", false, DesktopWrite.Outcome.Done(null)).contains("nothing was deleted"))
        assertEquals("w is on again.", Skills.stateSaid("w", true, DesktopWrite.Outcome.Done(null)))
        val waiting = Skills.stateSaid("w", true, DesktopWrite.Outcome.Waiting(null))
        assertTrue(waiting.contains(Approvals.WHERE))
        assertTrue(waiting.contains("stays off until you do"))
        assertEquals("Not turned on. Changed on disk.", Skills.stateSaid("w", true, DesktopWrite.Outcome.Refused("Changed on disk.")))
        assertEquals("Not turned off. No such skill.", Skills.stateSaid("w", false, DesktopWrite.Outcome.Refused("No such skill.")))
        assertTrue(Skills.stateFailure(ApiError.NotFound)!!.contains("/api/skills/state"))
        assertNull(Skills.stateFailure(ApiError.BadToken))
    }
}
