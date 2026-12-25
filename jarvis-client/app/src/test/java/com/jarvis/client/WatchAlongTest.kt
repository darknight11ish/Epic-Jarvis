package com.jarvis.client

import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.Quiz
import com.jarvis.client.net.WatchAlong
import com.jarvis.client.net.WatchAlong.Player
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** "Watch a video together" ([WatchAlong]): what is read, what is sent, and when. */
class WatchAlongTest {
    private fun obj(s: String) = JarvisJson.parseToJsonElement(s) as JsonObject

    private val status = """{"ok":true,"state":"on","on":true,"message":"Following the video with you.",
        "where":"phone","at":"3:20","marks":["1:05"],"notes_ready":true,"warning":"","intro":"i","terms":"t",
        "outside":"o","looks_waiting":false,"settings":{"enabled":true,"react":false,"looks":false},
        "options":[{"key":"enabled","title":"Watch videos together","detail":"d"},
        {"key":"react","title":"The face reacts to the video","detail":"d"}]}"""

    @Test fun readsTheStatus() {
        val v = WatchAlong.read(Quiz.Reply(200, obj(status)))!!
        assertTrue(v.on && v.busy && v.wantsClock && v.notesReady && v.enabled)
        assertEquals("Following the video with you. 3:20", v.line)
        assertEquals(listOf(true, false), v.options.map { it.on })
        assertEquals(listOf("1:05"), v.marks)
    }

    @Test fun aPcWithoutItIsNotAnError() {
        assertFalse(WatchAlong.read(Quiz.Reply(404, null))!!.available)
        assertNull(WatchAlong.read(Quiz.Reply(500, null)))
        assertNull(WatchAlong.read(Quiz.Reply(200, obj("{\"ok\":true}"))))
        assertEquals(WatchAlong.MISSING, WatchAlong.answer(Quiz.Reply(404, null)).said)
    }

    @Test fun aRefusalIsThePcsOwnSentence() {
        val a = WatchAlong.answer(Quiz.Reply(409, obj("{\"ok\":false,\"said\":\"No video is being followed.\"}")))
        assertFalse(a.ok)
        assertEquals("No video is being followed.", a.said)
    }

    @Test fun theBodiesSayOneThingEach() {
        assertEquals("{\"do\":\"start\",\"url\":\"https://youtu.be/x\",\"where\":\"phone\"}",
            WatchAlong.startBody(" https://youtu.be/x ", here = true))
        assertEquals("{\"do\":\"learn\",\"what\":\"quiz\",\"span\":\"last\",\"minutes\":5}",
            WatchAlong.learnBody("quiz", "last"))
        assertEquals("{\"do\":\"stop\"}", WatchAlong.stopBody())
    }

    private fun player(app: String, pos: Double, playing: Boolean = true, rate: Double = 1.0) =
        Player(app, pos, playing, rate, 600.0)

    @Test fun theClockNamesNoApp() {
        val body = WatchAlong.clockBody(player("com.google.android.youtube", 61.26))
        assertFalse(body.contains("youtube"))
        assertTrue(body.contains("\"position_s\":61.3"))
    }

    @Test fun youtubeIsPickedBeforeMusic() {
        val yt = player("com.google.android.youtube", 5.0, playing = false)
        val song = player("com.example.music", 9.0)
        assertEquals(yt, WatchAlong.pick(listOf(song, yt)))
        assertEquals(song, WatchAlong.pick(listOf(song, player("a.b", 1.0, playing = false))))
        assertNull(WatchAlong.pick(listOf(player("a", 1.0, false), player("b", 1.0, false))))
        assertNull(WatchAlong.pick(emptyList()))
    }

    /** The YouTube app left open on something else is not the video playing in Chrome. */
    @Test fun aPausedYoutubeAppDoesNotBeatAPlayingBrowser() {
        val left = player("com.google.android.youtube", 5.0, playing = false)
        val chrome = player("com.android.chrome", 9.0)
        val song = player("com.example.music", 9.0)
        assertEquals(chrome, WatchAlong.pick(listOf(left, chrome)))
        assertEquals(chrome, WatchAlong.pick(listOf(song, left, chrome)))
        assertEquals(left, WatchAlong.pick(listOf(left, chrome.copy(playing = false))))
        val playing = left.copy(playing = true)
        assertEquals(playing, WatchAlong.pick(listOf(chrome, playing)))
    }

    /** The PC reads its own screen only for a video on the PC, so it is told this came from the phone. */
    @Test fun aTimeGivenHereSaysItCameFromThePhone() {
        assertEquals("{\"do\":\"at\",\"at\":\"3:20\",\"from\":\"phone\"}", WatchAlong.atBody(" 3:20 "))
    }

    @Test fun findItIsOfferedAgainWhenThePcAsks() {
        assertFalse(WatchAlong.read(Quiz.Reply(200, obj(status)))!!.find)
        assertTrue(WatchAlong.read(Quiz.Reply(200, obj(status.replace("\"ok\":true", "\"ok\":true,\"find\":true"))))!!.find)
    }

    @Test fun theTimeIsCountedOnFromAndroidsLastReport() {
        assertEquals(12.0, WatchAlong.positionNow(10_000, 1_000, true, 2.0), 0.001)
        assertEquals(10.0, WatchAlong.positionNow(10_000, 5_000, false, 1.0), 0.001)
    }

    @Test fun thePcHearsOfPausesSkipsAndEveryQuarterMinute() {
        val a = player("y", 100.0)
        assertTrue(WatchAlong.worthSaying(null, 0, a))
        assertFalse(WatchAlong.worthSaying(a, 5_000, player("y", 105.0)))
        assertTrue(WatchAlong.worthSaying(a, 5_000, player("y", 105.0, playing = false)))
        assertTrue(WatchAlong.worthSaying(a, 5_000, player("y", 160.0)))
        assertTrue(WatchAlong.worthSaying(a, 5_000, player("y", 20.0)))
        assertTrue(WatchAlong.worthSaying(a, 15_000, player("y", 115.0)))
        assertFalse(WatchAlong.worthSaying(a, 4_000, player("y", 108.0).copy(rate = 1.0, positionS = 104.5)))
        assertTrue(WatchAlong.worthSaying(a, 4_000, player("y", 104.0, rate = 2.0)))
    }

    @Test fun onlyAMomentMovesTheFace() {
        assertEquals("cheer", WatchAlong.reaction(obj("{\"state\":\"moment\",\"kind\":\"laugh\",\"react\":\"cheer\"}")))
        assertNull(WatchAlong.reaction(obj("{\"state\":\"changed\",\"react\":\"cheer\"}")))
        assertNull(WatchAlong.reaction(obj("{\"state\":\"moment\",\"react\":\"dance\"}")))
        assertNull(WatchAlong.reaction(null))
    }

    @Test fun aMomentSaysWhatKindItIsAndHowStrong() {
        assertEquals("laugh" to 3, WatchAlong.kindAndLevel(obj("{\"state\":\"moment\",\"kind\":\"laugh\",\"react\":\"cheer\",\"level\":3}")))
        assertEquals("tense" to 1, WatchAlong.kindAndLevel(obj("{\"kind\":\"tense\",\"level\":9}")))
        assertEquals("cheer" to 0, WatchAlong.kindAndLevel(obj("{\"kind\":\"cheer\",\"level\":0}")))
        assertEquals("sad" to 1, WatchAlong.kindAndLevel(obj("{\"kind\":\"sad\"}")))
        assertEquals(null to 1, WatchAlong.kindAndLevel(null))
    }

    // ------------------------------------- one sentence, several steps ----

    @Test fun onlyAYoutubeVideoIdIsEverOpened() {
        val got = WatchAlong.steps(obj("{\"steps\":{\"video_id\":\"dQw4w9WgXcQ\",\"icon\":true}}"))!!
        assertEquals(WatchAlong.Steps("dQw4w9WgXcQ", true), got)
        assertEquals("https://www.youtube.com/watch?v=dQw4w9WgXcQ", WatchAlong.videoAddress(got.videoId))
        val bad = WatchAlong.steps(obj("{\"steps\":{\"video_id\":\"https://evil.example\",\"icon\":true}}"))!!
        assertEquals("", bad.videoId)
        assertNull(WatchAlong.videoAddress("a&list=123456"))
        assertNull(WatchAlong.steps(obj("{\"steps\":{\"video_id\":\"\",\"icon\":false}}")))
        assertNull(WatchAlong.steps(obj("{\"ok\":true}")))
    }

    @Test fun whatReallyHappenedIsTold() {
        assertEquals("{\"do\":\"did\",\"open\":\"tap\",\"icon\":\"permission\"}", WatchAlong.didBody("tap", "permission"))
        assertEquals("{\"do\":\"did\",\"icon\":\"shown\"}", WatchAlong.didBody(null, "shown"))
    }

    @Test fun aBackgroundPhoneWithoutThePermissionAsksForATap() {
        assertEquals("open", WatchAlong.howToOpen(locked = false, inFront = true, drawOverApps = false))
        assertEquals("open", WatchAlong.howToOpen(locked = false, inFront = false, drawOverApps = true))
        assertEquals("tap", WatchAlong.howToOpen(locked = false, inFront = false, drawOverApps = false))
        assertEquals("tap", WatchAlong.howToOpen(locked = true, inFront = true, drawOverApps = true))
    }

    @Test fun theCueAndTheEnding() {
        val v = WatchAlong.view(obj("{\"state\":\"on\",\"message\":\"m\",\"phone_steps\":true}"))!!
        assertTrue(v.phoneSteps)
        assertFalse(WatchAlong.read(Quiz.Reply(200, obj(status)))!!.phoneSteps)
        assertTrue(WatchAlong.finished(obj("{\"state\":\"finished\",\"on\":true}")))
        assertFalse(WatchAlong.finished(obj("{\"state\":\"changed\"}")))
    }
}
