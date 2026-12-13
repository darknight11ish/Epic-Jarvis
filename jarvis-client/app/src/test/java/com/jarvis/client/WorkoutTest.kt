package com.jarvis.client

import com.jarvis.client.net.ApiError
import com.jarvis.client.net.Goals
import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.Workout
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The workout coach's style card on the phone (2026-12-12; docs/JARVIS-API.md
 * section 243; [Workout]). The shape read here is the one
 * `backend/jarvis_workout.py` sends (`backend/test_workout.py` runs the PC side
 * of the same contract), and the desktop's `tests/workout.mjs` holds its card
 * to the same rules.
 */
class WorkoutTest {

    private fun obj(json: String) = JarvisJson.parseToJsonElement(json) as JsonObject

    private val raw = """
        {"ok": true,
         "profile": {"words": "Bag rounds then pull-ups", "units": "kg", "days_per_week": 4,
                     "rest_seconds": 120, "progress": "reps", "avoid": "deep squats",
                     "changed": 1.0, "set": true},
         "limits": {"words": 1500, "avoid": 300, "rest_min": 15, "rest_max": 600,
                    "units": ["lb", "kg"], "progress": ["weight", "reps", "feel", "off"]},
         "choices": {"reps": "Add a rep when the last session went well."}}
    """.trimIndent()

    @Test
    fun `the profile is read as the PC sent it`() {
        val v = Workout.parse(obj(raw))!!
        assertEquals("Bag rounds then pull-ups", v.profile.words)
        assertEquals("kg", v.profile.units)
        assertEquals(4, v.profile.daysPerWeek)
        assertEquals(120, v.profile.restSeconds)
        assertEquals("reps", v.profile.progress)
        assertEquals("deep squats", v.profile.avoid)
        assertTrue(v.profile.set)
        assertEquals(600, v.limits.restMax)
        assertEquals("Add a rep when the last session went well.", v.choices["reps"])
    }

    @Test
    fun `an answer that is not the profile reads as null`() {
        assertNull(Workout.parse(obj("""{"ok": true}""")))
        assertNull(Workout.parse(obj("""{"profile": []}""")))
    }

    @Test
    fun `unknown values fall back to the PC's own starting values`() {
        val v = Workout.parse(obj("""{"profile": {"units": "stone", "days_per_week": 9, "progress": "max"}}"""))!!
        assertEquals("lb", v.profile.units)
        assertNull(v.profile.daysPerWeek)
        assertEquals("feel", v.profile.progress)
        assertEquals(90, v.profile.restSeconds)
        assertFalse(v.profile.set)
        val none = Workout.parse(obj("""{"profile": {"days_per_week": null}}"""))!!
        assertNull(none.profile.daysPerWeek)
    }

    @Test
    fun `a save sends only what changed`() {
        val v = Workout.parse(obj(raw))!!
        val same = Workout.changedBody(v.profile, v.profile, v.limits, hidden = false)
        assertNull(same.first)
        assertNull(same.second)
        val edit = v.profile.copy(words = "  Bag   rounds then pull-ups ", units = "lb", daysPerWeek = null, restSeconds = 90)
        val (body, error) = Workout.changedBody(v.profile, edit, v.limits, hidden = false)
        assertNull(error)
        val sent = obj(body!!)
        assertEquals(setOf("units", "days_per_week", "rest_seconds"), sent.keys)
        assertEquals(JsonPrimitive("lb"), sent["units"])
        assertEquals(JsonNull, sent["days_per_week"])
        assertEquals(JsonPrimitive(90), sent["rest_seconds"])
    }

    @Test
    fun `a save is checked against the PC's limits in plain words`() {
        val v = Workout.parse(obj(raw))!!
        assertTrue(Workout.changedBody(v.profile, v.profile.copy(restSeconds = 5), v.limits, false).second!!.contains("15 to 600"))
        assertTrue(Workout.changedBody(v.profile, v.profile.copy(daysPerWeek = 8), v.limits, false).second!!.contains("0 to 7"))
        assertTrue(Workout.changedBody(v.profile, v.profile.copy(units = "stone"), v.limits, false).second!!.contains("lb or kg"))
        assertTrue(Workout.changedBody(v.profile, v.profile.copy(words = "x".repeat(1501)), v.limits, false).second!!.contains("1500"))
    }

    @Test
    fun `a hidden profile never sends its blanked words`() {
        val v = Workout.hide(Workout.parse(obj(raw))!!)
        assertEquals("", v.profile.words)
        assertEquals("", v.profile.avoid)
        val (body, _) = Workout.changedBody(
            Workout.parse(obj(raw))!!.profile, v.profile.copy(units = "lb"), v.limits, hidden = true,
        )
        assertEquals(setOf("units"), obj(body!!).keys)
    }

    @Test
    fun `rest reads in plain words, the PC's own way`() {
        assertEquals("1 minute 30 seconds", Workout.restWords(90))
        assertEquals("2 minutes", Workout.restWords(120))
        assertEquals("45 seconds", Workout.restWords(45))
        assertEquals("1 minute 1 second", Workout.restWords(61))
    }

    @Test
    fun `the PC's own refusal is passed on as sent`() {
        val bad = Goals.Reply(400, obj("""{"ok": false, "error": "Units are lb or kg."}"""))
        assertEquals(false to "Units are lb or kg.", Workout.said(bad, "Saved."))
        assertEquals(false to Workout.TOO_OLD, Workout.said(Goals.Reply(404, null), "Saved."))
        assertEquals(true to "Saved.", Workout.said(Goals.Reply(200, obj("""{"ok": true}""")), "Saved."))
        assertTrue(Workout.missing(ApiError.NotFound))
        assertTrue(Workout.missing(ApiError.Server(501, "")))
        assertFalse(Workout.missing(ApiError.BadToken))
    }

    @Test
    fun `no sentence praises, scores or pushes, and none says Jarvis`() {
        val all = listOf(
            Workout.UNDER, Workout.MISSING, Workout.SAFETY, Workout.CHAT_TIP,
            Workout.summary(Workout.BLANK), Workout.summary(Workout.parse(obj(raw))!!.profile),
        ).plus(Workout.PROGRESS_WORDS.values).joinToString(" ").lowercase()
        for (bad in listOf("streak", "score", "great job", "well done", "push harder", "jarvis")) {
            assertFalse(bad, all.contains(bad))
        }
        assertTrue(Workout.SAFETY.contains("stop"))
    }

    // ---- step 2: the log ----

    private val logRaw = """
        {"ok": true, "days": 7, "today": "2026-12-12", "units": "kg",
         "entries": [
           {"id": 3, "day": "2026-12-12", "exercise": "bag", "sets": null, "reps": null, "weight": null,
            "unit": null, "minutes": null, "rounds": 5, "feel": "hard", "note": "left hook",
            "summary": "Bag: 5 rounds, felt hard."},
           {"id": 2, "day": "2026-12-11", "exercise": "squat", "sets": 3, "reps": 8, "weight": 85.0,
            "unit": "kg", "summary": "Squat: 3 sets of 8 at 85 kg."},
           {"id": "x", "day": "2026-12-11"}
         ],
         "limits": {"exercise": 80, "note": 300, "sets": 50, "reps": 1000, "weight": 2000, "minutes": 600,
                    "rounds": 100, "days_back": 366, "feels": ["easy", "ok", "hard"]}}
    """.trimIndent()

    @Test
    fun `step 2 - reading the log keeps the PC's entries and drops broken ones`() {
        val log = Workout.parseLog(obj(logRaw))!!
        assertEquals(2, log.entries.size)
        assertEquals("Bag: 5 rounds, felt hard.", log.entries[0].summary)
        assertEquals(5, log.entries[0].rounds)
        assertEquals(85.0, log.entries[1].weight!!, 0.0)
        assertEquals("kg", log.units)
        assertNull(Workout.parseLog(obj("""{"ok": true}""")))
        assertEquals("/api/workout/log?days=7", Workout.logPath())
    }

    @Test
    fun `step 2 - hiding blanks notes, days group newest first`() {
        val log = Workout.parseLog(obj(logRaw))!!
        assertEquals("", Workout.hideLog(log).entries[0].note)
        assertEquals(listOf("2026-12-12", "2026-12-11"), Workout.byDay(log.entries).map { it.first })
        assertEquals("Today", Workout.dayLabel("2026-12-12", log.today))
        assertEquals("Yesterday", Workout.dayLabel("2026-12-11", log.today))
    }

    @Test
    fun `step 2 - an entry sends only what was filled in, checked in plain words`() {
        val lim = Workout.LogLimits()
        val (body, problem) = Workout.entryBody(
            Workout.EntryForm(exercise = "  bag  ", rounds = "5", feel = "hard"), lim, hidden = false,
        )
        assertNull(problem)
        assertEquals(obj("""{"exercise": "bag", "rounds": 5, "feel": "hard"}"""), obj(body!!))
        assertEquals("Say what you did first.", Workout.entryBody(Workout.EntryForm(), lim, false).second)
        assertTrue(Workout.entryBody(Workout.EntryForm(exercise = "x", sets = "0"), lim, false).second!!.contains("1 to 50"))
        assertTrue(Workout.entryBody(Workout.EntryForm(exercise = "x", weight = "-5"), lim, false).second!!.contains("above 0"))
        assertTrue(Workout.entryBody(Workout.EntryForm(exercise = "x", feel = "max"), lim, false).second!!.contains("easy, OK"))
        // Hidden: the note is never sent, so a note alone is not enough.
        assertEquals("Say what you did first.", Workout.entryBody(Workout.EntryForm(note = "n"), lim, true).second)
        assertEquals(obj("""{"delete": 4}"""), obj(Workout.deleteBody(4)))
    }

    @Test
    fun `step 2 - a log write shows the PC's own sentence`() {
        val ok = Goals.Reply(200, obj("""{"ok": true, "said": "Logged. Bag: 5 rounds."}"""))
        assertEquals(true to "Logged. Bag: 5 rounds.", Workout.logSaid(ok, "Logged."))
        val bad = Goals.Reply(400, obj("""{"ok": false, "error": "Sets is a whole number from 1 to 50."}"""))
        assertEquals(false to "Sets is a whole number from 1 to 50.", Workout.logSaid(bad, "Logged."))
        val words = listOf(Workout.LOG_TITLE, Workout.LOG_HINT, Workout.LOG_NOTE_HINT, Workout.LOG_EMPTY,
            Workout.LOG_CHAT_TIP).joinToString(" ").lowercase()
        for (bad2 in listOf("streak", "score", "great job", "well done", "push harder", "jarvis")) {
            assertFalse(bad2, words.contains(bad2))
        }
    }

    // ---- step 3: progress ----

    private val progressRaw = """
        {"ok": true, "days": 90, "today": "2026-12-12", "days_trained": 5,
         "exercises": [
           {"key": "bench press", "name": "Bench press", "times": 3, "first_day": "2026-11-20",
            "last_day": "2026-12-12", "best": {}, "best_line": "heaviest 155 lb for 8",
            "history": [{"id": 3, "day": "2026-12-12", "summary": "Bench press: 3 sets of 8 at 155 lb."}]},
           {"key": "bag", "name": "Bag", "times": 1, "first_day": "2026-12-11", "last_day": "2026-12-11",
            "best_line": "most rounds 5", "history": []},
           {"name": "no key"}
         ]}
    """.trimIndent()

    @Test
    fun `step 3 - reading progress keeps the PC's exercises and drops broken ones`() {
        val p = Workout.parseProgress(obj(progressRaw))!!
        assertEquals(2, p.exercises.size)
        assertEquals("heaviest 155 lb for 8", p.exercises[0].bestLine)
        assertEquals(1, p.exercises[0].history.size)
        assertEquals(5, p.daysTrained)
        assertNull(Workout.parseProgress(obj("""{"ok": true}""")))
        assertEquals("/api/workout/progress?days=90", Workout.progressPath())
    }

    @Test
    fun `step 3 - one plain line per exercise, and days counted, never a streak`() {
        val p = Workout.parseProgress(obj(progressRaw))!!
        assertEquals("Bench press - heaviest 155 lb for 8. 3 times, last Today.", Workout.progressLine(p.exercises[0], p.today))
        assertEquals("Bag - most rounds 5. 1 time, last Yesterday.", Workout.progressLine(p.exercises[1], p.today))
        assertTrue(Workout.progressHeader(p).startsWith("You trained on 5 days in the last 90. Rest days count"))
        val words = listOf(Workout.PROGRESS_TITLE, Workout.PROGRESS_EMPTY, Workout.PROGRESS_REST, Workout.progressHeader(p))
            .joinToString(" ").lowercase()
        for (bad in listOf("streak", "score", "great job", "well done", "push harder", "jarvis", "failed")) {
            assertFalse(bad, words.contains(bad))
        }
    }

    // ---- step 4: ideas ----

    @Test
    fun `step 4 - ideas keep the PC's lines, drop broken ones, and say the owner decides`() {
        val v = Workout.parseIdeas(obj("""
            {"ok": true, "off": false, "ideas": [
              {"exercise": "Bench press", "last": "Bench press: 3 sets of 8 at 155 lb, felt easy.",
               "idea": "Bench press: 3 sets of 8 at 160 lb.", "why": "It felt easy last time, and you chose to add weight then."},
              {"exercise": "broken"}
            ], "said": "", "decide": "These are only ideas. You decide what you do.", "rest": ""}
        """.trimIndent()))!!
        assertEquals(1, v.ideas.size)
        assertEquals("Bench press: 3 sets of 8 at 160 lb. It felt easy last time, and you chose to add weight then.",
            Workout.ideaLine(v.ideas[0]))
        assertEquals(Workout.IDEAS_DECIDE, v.decide)
        assertNull(Workout.parseIdeas(obj("""{"ok": true}""")))
        assertEquals(Workout.IDEAS_NONE, Workout.parseIdeas(obj("""{"ok": true, "ideas": []}"""))!!.said)
        val off = Workout.parseIdeas(obj("""{"ok": true, "off": true, "ideas": [], "said": "Next-session ideas are off."}"""))!!
        assertTrue(off.off)
        assertEquals("Next-session ideas are off.", off.said)
        assertEquals("/api/workout/ideas", Workout.IDEAS_PATH)
        val words = listOf(Workout.IDEAS_TITLE, Workout.IDEAS_DECIDE, Workout.IDEAS_NONE).joinToString(" ").lowercase()
        for (bad in listOf("streak", "score", "push harder", "jarvis", "you must")) {
            assertFalse(bad, words.contains(bad))
        }
    }
}
