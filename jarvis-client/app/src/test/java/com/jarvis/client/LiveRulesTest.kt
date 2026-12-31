package com.jarvis.client

import com.jarvis.client.net.JarvisJson
import com.jarvis.client.voice.LiveExtras
import com.jarvis.client.voice.LiveRules
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.boolean
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.float
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Atlas Live's rules on the phone, held to the table both apps share
 * (`src/test/resources/contract/live-cases.json`, written by
 * tools/gen_live_cases.py from backend/jarvis_live.py; the desktop's
 * tests/jarvis-live.mjs runs the same file through live-rules.js).
 */
class LiveRulesTest {

    private val table: JsonObject = run {
        val text = requireNotNull(javaClass.classLoader?.getResource("contract/live-cases.json")) {
            "contract/live-cases.json is missing - run python3 tools/gen_live_cases.py"
        }.readText()
        JarvisJson.parseToJsonElement(text) as JsonObject
    }

    private val statuses: JsonObject = table["statuses"]!!.jsonObject

    private fun status(name: String): JsonObject? = statuses[name] as? JsonObject

    private fun cases(key: String): List<JsonObject> = table[key]!!.jsonArray.map { it.jsonObject }

    private fun JsonObject.s(key: String): String = this[key]!!.jsonPrimitive.content

    private fun JsonObject.b(key: String): Boolean =
        (this[key] as? JsonPrimitive)?.booleanOrNull ?: false

    private fun strings(o: JsonObject): Map<String, String> = o.mapValues { it.value.jsonPrimitive.content }

    @Test
    fun `early start is sent only when the PC plainly says it is on`() {
        fun status(text: String) = JarvisJson.parseToJsonElement(text) as JsonObject
        assertTrue(LiveRules.earlyStart(status("""{"limits":{"early_start":true}}""")))
        assertFalse(LiveRules.earlyStart(status("""{"limits":{"early_start":false}}""")))
        assertFalse("a string is not a yes", LiveRules.earlyStart(status("""{"limits":{"early_start":"true"}}""")))
        assertFalse("an older PC never gets a draft", LiveRules.earlyStart(status("""{"limits":{}}""")))
        assertFalse(LiveRules.earlyStart(null))
    }

    @Test
    fun `the fixed words are the PC's`() {
        assertEquals(table.s("title"), LiveRules.TITLE)
        assertEquals(table.s("dot"), LiveRules.DOT)
        assertEquals(table.s("link_words"), LiveRules.LINK_WORDS)
        assertEquals(table.s("link_lost_said"), LiveRules.LINK_LOST_SAID)
        assertEquals(table.s("side_talk_mark"), LiveRules.SIDE_TALK_MARK)
        assertEquals(strings(table["lines"]!!.jsonObject), LiveRules.LINES)
        assertEquals(strings(table["seen"]!!.jsonObject), LiveRules.SEEN)
        assertEquals(table["voice_pauses"]!!.jsonArray.map { it.jsonPrimitive.content }, LiveRules.VOICE_PAUSES)
        assertEquals(table["card_pauses"]!!.jsonArray.map { it.jsonPrimitive.content }, LiveRules.CARD_PAUSES)
        assertEquals(table.s("interrupt_title"), LiveRules.INTERRUPT_TITLE)
        val interrupt = cases("interrupt").map {
            LiveRules.Choice(it.s("id"), it.s("label"), it.b("recommended"), it.s("detail"))
        }
        assertEquals(interrupt, LiveRules.INTERRUPT)
        assertEquals(table.s("stop_talking"), LiveRules.STOP_TALKING)
        assertEquals(table.s("barge_title"), LiveRules.BARGE_TITLE)
        val bargeStyle = cases("barge_style").map {
            LiveRules.Choice(it.s("id"), it.s("label"), it.b("recommended"), it.s("detail"))
        }
        assertEquals(bargeStyle, LiveRules.BARGE_STYLE)
        val turn = table["turn"]!!.jsonObject
        assertEquals(turn["ask_after_ms"]!!.jsonPrimitive.int.toLong(), LiveRules.TURN_ASK_AFTER_MS)
        assertEquals(turn["max_pause_ms"]!!.jsonPrimitive.int.toLong(), LiveRules.TURN_MAX_PAUSE_MS)
        assertEquals(table["duck_volume"]!!.jsonPrimitive.float, LiveRules.DUCK_VOLUME, 0.0001f)
        assertEquals(table["max_chips"]!!.jsonPrimitive.int, LiveRules.MAX_CHIPS)
        assertEquals(table.s("link_back_said"), LiveRules.LINK_BACK_SAID)
        assertEquals(strings(table["device_words"]!!.jsonObject), LiveRules.DEVICE_WORDS)
        assertEquals(table["pause_words"]!!.jsonObject.s("card"), LiveRules.CARD_WORDS)
        assertEquals(table["end_said"]!!.jsonObject.s("other_device"), LiveRules.MOVED_SAID)
        assertTrue(table.s("needs_voice").startsWith(LiveRules.NEEDS_VOICE))
        val buttons = table["buttons"]!!.jsonObject
        assertEquals(buttons.s("end_live"), LiveRules.END_LIVE)
        assertEquals(buttons.s("mic_off"), LiveRules.MIC_OFF)
        assertEquals(buttons.s("mic_on"), LiveRules.MIC_ON)
        assertEquals(buttons.s("listen_anyway"), LiveRules.LISTEN_ANYWAY)
        assertEquals(buttons.s("more_time"), LiveRules.MORE_TIME)
        assertEquals(table["more_time_within_min"]!!.jsonPrimitive.int, LiveRules.MORE_TIME_WITHIN_MIN)
        val limits = table["limits"]!!.jsonObject
        assertEquals(limits["ended_show_s"]!!.jsonPrimitive.int, LiveRules.ENDED_SHOW_S)
        assertEquals(limits["resume_s"]!!.jsonPrimitive.int, LiveRules.RESUME_S)
        assertEquals(table["card_slack_s"]!!.jsonPrimitive.float.toDouble(), LiveRules.CARD_SLACK_S, 0.0001)
        val tone = table["end_tone"]!!.jsonArray.map {
            it.jsonArray[0].jsonPrimitive.int to it.jsonArray[1].jsonPrimitive.int
        }
        assertEquals(tone, LiveRules.END_TONE)
    }

    private fun optInt(o: JsonObject, key: String): Int? = (o[key] as? JsonPrimitive)?.intOrNull

    private fun optStr(o: JsonObject, key: String): String? =
        (o[key] as? JsonPrimitive)?.takeIf { it.isString }?.content

    private fun optBool(o: JsonObject, key: String): Boolean? = (o[key] as? JsonPrimitive)?.booleanOrNull

    @Test
    fun `move it here, which cards hold Live, and the one interrupt setting, every case`() {
        for (c in cases("move")) assertEquals(c.s("want"), LiveRules.moveWords(c.s("device")))
        for (c in cases("card_in_session")) {
            val created = (c["created"] as? JsonPrimitive)?.takeIf { !it.isString }?.doubleOrNull
            assertEquals(c.s("name"), c.b("want"), LiveRules.cardInSession(created, status(c.s("status"))))
        }
        val all = cases("interrupt_choice")
        assertTrue("only ${all.size} cases", all.size > 50)
        for (c in all) {
            assertEquals(
                c.toString(), c.s("want"),
                LiveRules.interruptChoice(optStr(c, "saved"), optBool(c, "old_barge_in"), optStr(c, "old_live"), c.b("echo")),
            )
        }
    }

    @Test
    fun `the sign, every case`() {
        val all = cases("sign")
        assertTrue("only ${all.size} cases", all.size > 40)
        for (c in all) {
            val w = c["want"]!!.jsonObject
            val want = LiveRules.Sign(
                show = w.b("show"), title = w.s("title"), detail = w.s("detail"), stop = w.s("stop"),
                mute = w.s("mute"), carryOn = w.b("carry_on"), resume = w.b("resume"),
                moreTime = w.b("more_time"), showCard = w.b("show_card"), move = w.b("move"),
            )
            val got = LiveRules.sign(
                status(c.s("status")), c.s("me"), c.b("stale"), c.b("thinking"), c.b("short"),
                cardShown = c.b("card_shown"), endedAgo = optInt(c, "ended_ago"),
            )
            assertEquals(c.s("name"), want, got)
        }
    }

    @Test
    fun `may it listen, and may the microphone be open, every case`() {
        val all = cases("listen")
        assertTrue("only ${all.size} cases", all.size > 100)
        for (c in all) {
            val w = c["want"]!!.jsonObject
            val want = LiveRules.Listen(w.b("listen"), w.b("mic"), w.s("why"))
            val got = LiveRules.listen(
                status(c.s("status")), c.s("me"), stale = c.b("stale"), cardShown = c.b("card_shown"),
                answering = c.b("answering"), appLocked = c.b("app_locked"), interrupt = c.s("interrupt"),
            )
            assertEquals(c.s("name"), want, got)
        }
    }

    @Test
    fun `what to do with the PC's answer, every case`() {
        for (c in cases("reply")) {
            val w = c["want"]!!.jsonObject
            val want = LiveRules.Reply(LiveRules.Action.valueOf(w.s("action").uppercase()), w.s("say"))
            assertEquals(c.s("name"), want, LiveRules.reply(LiveRules.ReplyIn.of(c["heard"]!!.jsonObject)))
        }
    }

    @Test
    fun `the fixed line when the session changes by itself, every case`() {
        for (c in cases("transition")) {
            assertEquals(c.s("name"), c.s("want"), LiveRules.transition(status(c.s("before")), status(c.s("after")), c.s("me")))
        }
    }

    @Test
    fun `tap buttons after a spoken question, every case`() {
        for (c in cases("chips")) {
            val want = c["want"]!!.jsonArray.map { it.jsonPrimitive.content }
            assertEquals(c.s("name"), want, LiveRules.chips(c.s("answer"), c.b("card_shown")))
        }
    }

    @Test
    fun `side talk is only the marker, and speech waits while it could be it`() {
        for (c in cases("side_talk")) assertEquals(c.s("name"), c.b("side_talk"), LiveRules.isSideTalk(c.s("answer")))
        for (c in cases("side_talk_partial")) {
            assertEquals(c.s("partial"), c.b("hold"), LiveRules.couldBeSideTalk(c.s("partial")))
        }
    }

    @Test
    fun `interrupting pauses (or ducks) first, and a second thought joins the question`() {
        for (c in cases("barge")) {
            assertEquals("${c.s("event")} / ${c.s("style")}", c.s("want"), LiveRules.barge(c.s("event"), c.s("style")))
        }
        // No setting given: pause at once (the owner's answer of 2026-12-13).
        assertEquals("pause", LiveRules.barge("onset"))
        assertEquals(LiveRules.BARGE_PAUSE, LiveRules.bargeStyle(null))
        assertEquals(LiveRules.BARGE_PAUSE, LiveRules.bargeStyle("odd"))
        assertEquals(LiveRules.BARGE_LOWER, LiveRules.bargeStyle("lower"))
        for (c in cases("fold")) {
            assertEquals(c.s("want"), LiveRules.fold(c.s("previous"), c.s("new"), c.b("sounded")))
        }
    }

    @Test
    fun `only fixed words go to the PC, and what the PC takes`() {
        val start = JarvisJson.parseToJsonElement(LiveRules.startBody()).jsonObject
        assertEquals("start", start.s("do"))
        assertEquals("phone", start.s("device"))
        assertEquals("button", start.s("by"))
        assertEquals(table["app_end_reasons"]!!.jsonArray.map { it.jsonPrimitive.content }.containsAll(LiveRules.END_REASONS), true)
        assertEquals("app_lock", JarvisJson.parseToJsonElement(LiveRules.stopBody("app_lock")).jsonObject.s("why"))
        // A reason the phone may not give is a neutral "unknown", never the
        // raw code and never "owner" - both apps word "owner" as "You ended
        // it." (2026-10-17). "locked" is the PC's own reason: Windows locked.
        assertEquals("unknown", JarvisJson.parseToJsonElement(LiveRules.stopBody("locked")).jsonObject.s("why"))
        assertFalse("locked" in LiveRules.END_REASONS)
        assertEquals("{\"do\":\"extend\",\"minutes\":20}", LiveRules.extendBody())
        assertEquals(null, LiveRules.extendBody(0))
        assertEquals(null, LiveRules.extendBody(500))
        val mute = JarvisJson.parseToJsonElement(LiveRules.muteBody(true, "call")).jsonObject
        assertEquals("mute", mute.s("do"))
        assertEquals("call", mute.s("why"))
        val muteWords = table["mute_words"]!!.jsonObject.keys
        assertTrue(muteWords.containsAll(LiveRules.MUTE_WHYS))
        assertEquals("owner", JarvisJson.parseToJsonElement(LiveRules.muteBody(false, "loud")).jsonObject.s("why"))
    }

    @Test
    fun `a phone call pauses Live, and never undoes the owner's own Mute`() {
        // AudioManager: NORMAL 0, RINGTONE 1, IN_CALL 2, IN_COMMUNICATION 3.
        assertFalse(LiveRules.onCall(0, ownVoiceCall = false))
        assertFalse(LiveRules.onCall(1, ownVoiceCall = false))
        assertTrue(LiveRules.onCall(2, ownVoiceCall = false))
        assertTrue(LiveRules.onCall(3, ownVoiceCall = false))
        assertFalse("Atlas's own echo-cancelling mode is not a call", LiveRules.onCall(3, ownVoiceCall = true))
        // Live's own call mode for a car's hands-free microphone is not a
        // call either - it would otherwise close the microphone it just
        // opened (2026-11-02, the owner's car report).
        assertTrue("a real call still reads as one", LiveRules.onCall(2, ownVoiceCall = false, ownMicCall = true))
        assertTrue(
            "a real call that arrives while Atlas is replying is still a call",
            LiveRules.onCall(2, ownVoiceCall = true),
        )
        assertFalse(
            "Live's own microphone route is not a phone call",
            LiveRules.onCall(3, ownVoiceCall = false, ownMicCall = true),
        )
        assertFalse(
            "and neither is a reply played on the voice-call path",
            LiveRules.onCall(3, ownVoiceCall = true, ownMicCall = true),
        )
        val on = status("phone_on")
        val call = status("phone_call")
        val owner = status("phone_muted")
        assertEquals(true, LiveRules.callMuteChange(on, onCall = true))
        assertEquals(null, LiveRules.callMuteChange(on, onCall = false))
        assertEquals(false, LiveRules.callMuteChange(call, onCall = false))
        assertEquals(null, LiveRules.callMuteChange(call, onCall = true))
        assertEquals(null, LiveRules.callMuteChange(owner, onCall = false))
        assertEquals(null, LiveRules.callMuteChange(owner, onCall = true))
        // "Listen anyway" during a call: not muted again while the mode
        // still reads as a call (the review's bug 4).
        assertEquals(null, LiveRules.callMuteChange(on, onCall = true, overridden = true))
    }

    @Test
    fun `the camera switch, every case - off until the PC says ready`() {
        for (c in cases("camera")) {
            assertEquals(c.s("name"), c.b("want"), LiveRules.cameraShown(status(c.s("status")), c.s("me")))
        }
        assertFalse(LiveRules.cameraShown(status("desktop_camera_ready"), "desktop"))
        assertFalse(LiveRules.cameraShown(null))
        assertFalse(LiveRules.cameraShown(JsonObject(mapOf("on" to JsonNull))))
        assertTrue(table["camera"] is JsonArray)
    }

    @Test
    fun `the lock screen gets the fixed line, never the session's own state`() {
        // P-7 (privacy audit 2026-10-27). Live's foreground notice and "Live
        // ended - Resume" were the only two Atlas notices still PUBLIC while
        // the lock was on. Their words are not the owner's own words, but they
        // ARE state (minutes left, Mic off/Mic on, the PC's why), and every
        // other notifier replaces state with a fixed line when the lock is on.
        val app = "Jarvis"
        val title = LiveRules.TITLE
        val state = "12 minutes left · Mic off"
        // Unlocked: exactly what the session built.
        assertEquals(listOf(title, state), LiveRules.noticeWords(false, app, title, state))
        assertEquals(
            listOf(LiveExtras.RESUME_TITLE, LiveRules.SEEN.getValue("end_hint")),
            LiveRules.noticeWords(
                false, app, LiveExtras.RESUME_TITLE, LiveRules.SEEN.getValue("end_hint"),
            ),
        )
        // Locked: the app's own name and ONE fixed sentence, for both notices.
        assertEquals(listOf(app, LiveRules.LOCKED_LINE), LiveRules.noticeWords(true, app, title, state))
        assertEquals(
            listOf(app, LiveRules.LOCKED_LINE),
            LiveRules.noticeWords(true, app, LiveExtras.RESUME_TITLE, "Ended - you said goodbye."),
        )
        // The fixed line says the one unavoidable fact and nothing else: no
        // minutes, no microphone state.
        assertTrue(LiveRules.LOCKED_LINE.isNotBlank())
        assertFalse(
            "the fixed line leaks the state it replaces",
            "minute" in LiveRules.LOCKED_LINE.lowercase(),
        )
        assertFalse(
            "the fixed line leaks the state it replaces",
            "mic" in LiveRules.LOCKED_LINE.lowercase(),
        )
    }

    @Test
    fun `the Live finish-talking pause is the PC's number, inside its bounds`() {
        fun status(ms: Int?): JsonObject = JarvisJson.parseToJsonElement(
            if (ms == null) "{\"limits\": {}}" else "{\"limits\": {\"max_pause_ms\": $ms}}",
        ).jsonObject
        assertEquals(1500L, LiveRules.turnMaxPauseMs(null))
        assertEquals(1500L, LiveRules.turnMaxPauseMs(status(null)))
        assertEquals(2250L, LiveRules.turnMaxPauseMs(status(2250)))
        assertEquals(500L, LiveRules.turnMaxPauseMs(status(10)))
        assertEquals(4000L, LiveRules.turnMaxPauseMs(status(99999)))
    }

    @Test
    fun `one lost status check does not drop the link, a run of them does`() {
        assertEquals(false, LiveRules.linkDown(0, stale = false, connected = true))
        assertEquals(false, LiveRules.linkDown(LiveRules.LINK_DOWN_AFTER - 1, stale = false, connected = true))
        assertEquals(true, LiveRules.linkDown(LiveRules.LINK_DOWN_AFTER, stale = false, connected = true))
        assertEquals(true, LiveRules.linkDown(0, stale = true, connected = true))
        assertEquals(true, LiveRules.linkDown(0, stale = false, connected = false))
    }

    /** 2026-12-19: 0.2 s cut "eighteen times four point five, plus twelve" in two. */
    @Test
    fun `the Live end-of-sentence wait is the PC's number, inside its bounds`() {
        fun status(ms: Int?): JsonObject = JarvisJson.parseToJsonElement(
            if (ms == null) "{\"limits\": {}}" else "{\"limits\": {\"ask_after_ms\": $ms}}",
        ).jsonObject
        // An older PC says nothing: the old 0.2 s.
        assertEquals(LiveRules.TURN_ASK_AFTER_MS, LiveRules.turnAskAfterMs(null))
        assertEquals(LiveRules.TURN_ASK_AFTER_MS, LiveRules.turnAskAfterMs(status(null)))
        assertEquals(500L, LiveRules.turnAskAfterMs(status(500)))
        assertEquals(200L, LiveRules.turnAskAfterMs(status(10)))
        assertEquals(1500L, LiveRules.turnAskAfterMs(status(99999)))
    }

    /** A sentence that never reached the PC is said, but not over and over. */
    @Test
    fun `a sentence that did not reach the PC is said once in a while`() {
        org.junit.Assert.assertTrue(LiveRules.sayNotSent(5_000L, null))
        org.junit.Assert.assertFalse(LiveRules.sayNotSent(9_000L, 5_000L))
        org.junit.Assert.assertTrue(LiveRules.sayNotSent(15_000L, 5_000L))
    }

    /** Atlas Live without voice training (2026-12-30): the bodies the PC reads. */
    @Test
    fun untrainedLiveBodies() {
        assertEquals("{\"do\":\"untrained\"}", LiveRules.untrainedBody(null))
        assertEquals("{\"do\":\"untrained\",\"enabled\":true}", LiveRules.untrainedBody(true))
        assertEquals("{\"do\":\"untrained\",\"enabled\":false}", LiveRules.untrainedBody(false))
        assertEquals(
            "{\"do\":\"unlocked\",\"device\":\"phone\",\"locked\":true}",
            LiveRules.unlockedBody(true),
        )
        assertEquals("{\"do\":\"voice_reminder\",\"action\":\"off\"}", LiveRules.reminderBody("off"))
    }
}
