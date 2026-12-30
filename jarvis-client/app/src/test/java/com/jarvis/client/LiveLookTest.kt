package com.jarvis.client

import com.jarvis.client.data.SettingsBackup
import com.jarvis.client.ui.LiveFullScreen
import com.jarvis.client.ui.LiveFullScreen.Talker
import com.jarvis.client.ui.LiveLook
import com.jarvis.client.ui.SettingsSearch
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Full-screen Live on the phone (2026-12-14, the owner's answer "2A":
 * full-screen Live as a setting, with the classic layout kept). Only the
 * layout changes, so most of this file checks that the full-screen layout
 * calls exactly what the classic one calls and folds nothing that needs the
 * owner away under "More".
 */
class LiveLookTest {

    private val screen = SourceFile.read(
        "jarvis-client/app/src/main/java/com/jarvis/client/ui/screens/LiveScreen.kt",
    )
    private val settings = SourceFile.read(
        "jarvis-client/app/src/main/java/com/jarvis/client/ui/screens/SettingsScreen.kt",
    )

    /** The full-screen composable's own text, from its declaration to the end of the file. */
    private val stage: String = screen.substring(screen.indexOf("private fun LiveFullStage(")).also {
        assertTrue("LiveFullStage is missing from LiveScreen.kt", it.length < screen.length)
    }

    @Test
    fun `full screen is what a phone starts with, and anything unknown falls back to it`() {
        assertEquals(LiveLook.FULL, LiveLook.DEFAULT)
        assertEquals(LiveLook.FULL, LiveLook.parse(null))
        assertEquals(LiveLook.FULL, LiveLook.parse("a-newer-apps-layout"))
        assertEquals(LiveLook.CLASSIC, LiveLook.parse("classic"))
        assertEquals(LiveLook.FULL, LiveLook.parse("full"))
        // Every value round-trips through its saved key.
        for (look in LiveLook.entries) assertEquals(look, LiveLook.parse(look.key))
    }

    @Test
    fun `Atlas speaking wins the glow over the microphone, which hears Atlas too`() {
        assertEquals(Talker.NOBODY, LiveFullScreen.talker(0f, null))
        assertEquals(Talker.NOBODY, LiveFullScreen.talker(0.01f, 0.01f))
        assertEquals(Talker.OWNER, LiveFullScreen.talker(0.5f, null))
        assertEquals(Talker.OWNER, LiveFullScreen.talker(0.5f, 0f))
        assertEquals(Talker.ATLAS, LiveFullScreen.talker(0.9f, 0.3f))
        assertEquals(Talker.ATLAS, LiveFullScreen.talker(0f, 0.3f))
    }

    @Test
    fun `the glow is dark when nobody talks and never fully opaque`() {
        assertEquals(0f, LiveFullScreen.glow(0f, null), 0f)
        for (level in listOf(0.05f, 0.3f, 1f, 5f)) {
            val g = LiveFullScreen.glow(level, null)
            assertTrue("glow $g for $level", g > 0f && g <= LiveFullScreen.MAX_GLOW)
            val a = LiveFullScreen.glow(0f, level)
            assertTrue("glow $a for Atlas at $level", a > 0f && a <= LiveFullScreen.MAX_GLOW)
        }
        assertTrue(LiveFullScreen.glow(0.9f, null) > LiveFullScreen.glow(0.1f, null))
    }

    @Test
    fun `full screen is drawn only while Live runs here and nothing needs the classic controls`() {
        assertTrue(
            screen.contains("val full = on && !sign.move && move.isEmpty() && look == LiveLook.FULL"),
        )
        assertTrue(screen.contains("if (full) {"))
        // The classic layout is still there, whole.
        assertTrue(screen.contains("LiveFacePane("))
        assertTrue(screen.contains("\"Start Atlas Live\""))
    }

    @Test
    fun `every button calls exactly what the classic button calls`() {
        for (call in listOf(
            "onEnd = { JarvisRuntime.liveEndNow(\"owner\") }",
            "onMute = { act { JarvisRuntime.liveMute(sign.mute == LiveRules.MIC_OFF) } }",
            "onStopTalking = { JarvisRuntime.voice.stopSpeaking() }",
            "onCarryOn = { act { JarvisRuntime.liveCarryOn() } }",
            "onMoreTime = { act { JarvisRuntime.liveExtend(20) } }",
            "onStopErrand = { act { JarvisRuntime.liveErrandStop() } }",
            "onOpenCards = onOpenCards",
            "onTrainVoice = onTrainVoice",
            "canStopTalking = phase == VoiceSession.Phase.SPEAKING && interrupt != LiveRules.INTERRUPT_OFF",
        )) assertTrue("the full-screen layout is not wired as the classic one: $call", screen.contains(call))
        assertTrue(stage.contains("JarvisRuntime.liveTap(chip)"))
        assertTrue(stage.contains("JarvisRuntime.liveType(\"\", shared)"))
    }

    @Test
    fun `nothing that needs the owner is folded away under More`() {
        val moreAt = stage.indexOf("if (more) {")
        assertTrue("the More panel is missing", moreAt > 0)
        val beforeMore = stage.substring(0, moreAt)
        for (needed in listOf(
            "\"Show the card\"", "\"Carry on\"", "LiveRules.MORE_TIME", "\"Train my voice\"",
            "Provenance.sharedLine(shared)", "RoundAction(stop, emphasised = true, onClick = onEnd)",
            "RoundAction(mute, onClick = onMute)", "LiveRules.STOP_TALKING",
            "LiveErrands.STOP",
        )) assertTrue("$needed must be on the screen, not under More", beforeMore.contains(needed))
        // And the way back to the classic layout is inside More.
        assertTrue(stage.substring(moreAt).contains("LiveFullScreen.USE_CLASSIC"))
    }

    @Test
    fun `the card line never sits on the full-screen buttons`() {
        assertTrue(stage.contains(".padding(bottom = bottomReserve)"))
    }

    @Test
    fun `the same notes are shown in both layouts`() {
        assertEquals("the notes are worked out once", 1, Regex("val notes = buildList \\{").findAll(screen).count())
        assertTrue(screen.contains("notes = notes,"))
        assertTrue(stage.contains("notes.forEachIndexed { i, line ->"))
    }

    @Test
    fun `the choice is in Atlas Live's settings section, kept on this phone and backed up`() {
        assertTrue(settings.contains("LimitsSection(canAct = canAct, liveOnly = true)"))
        assertTrue(settings.contains("LiveLookSetting()"))
        assertTrue("jarvis_live_look" in SettingsBackup.FILES)
        val store = SourceFile.read("jarvis-client/app/src/main/java/com/jarvis/client/data/LiveLookStore.kt")
        assertTrue(store.contains("const val PREFS = \"jarvis_live_look\""))
        assertTrue(SettingsSearch.matching("full screen").contains("live"))
    }

    @Test
    fun `the glow reads the levels while drawing, never in composition`() {
        val glowAt = stage.indexOf("val mic = face.micLevel.value")
        assertTrue(glowAt > 0)
        val drawAt = stage.lastIndexOf("drawBehind {", glowAt)
        assertTrue("the levels must be read inside drawBehind", drawAt in 0 until glowAt)
        // The only other read is FaceView's own frame-loop lambda.
        assertEquals(
            "a level read in composition would recompose fifty times a second",
            listOf("micLevel = { face.micLevel.value },"),
            Regex("[^\\n]*face\\.micLevel\\.value[^\\n]*").findAll(stage.substring(0, drawAt))
                .map { it.value.trim() }.toList(),
        )
    }
}
