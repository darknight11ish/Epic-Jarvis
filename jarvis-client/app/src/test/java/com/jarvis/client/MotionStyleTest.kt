package com.jarvis.client

import com.jarvis.client.ui.theme.AnimationSpeed
import com.jarvis.client.platform.AnimationClock
import com.jarvis.client.data.ScreenRate
import com.jarvis.client.data.motionChoiceFrom
import com.jarvis.client.net.AppSettingRoute
import com.jarvis.client.net.Steps
import com.jarvis.client.ui.theme.MotionArea
import com.jarvis.client.ui.theme.MotionChoice
import com.jarvis.client.ui.theme.MotionStyle
import com.jarvis.client.ui.theme.SwitchStyle
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test

class MotionStyleTest {
    @Test
    fun theLiveScreenDrawsNoSwitchEffectsOverItsFace() {
        val source = java.io.File("src/main/java/com/jarvis/client/ui/screens/LiveScreen.kt").readText()
        assertFalse(source.contains(".chargeSweep("))
        assertFalse(source.contains(".chargeSparks("))
    }

    @Test
    fun oneLineForOneGroupNeverTheScreenOrTheFace() {
        val gate = com.jarvis.client.ui.parts.TraceGate
        val screen = androidx.compose.ui.geometry.Size(400f, 800f)
        val top = androidx.compose.ui.geometry.Rect(0f, 100f, 400f, 300f)
        val bottom = androidx.compose.ui.geometry.Rect(0f, 600f, 400f, 800f)
        val face = androidx.compose.ui.geometry.Rect(50f, 120f, 350f, 280f)
        assertTrue(gate.allowed(bottom, screen, listOf(face)))
        assertFalse(gate.allowed(top, screen, listOf(face)))
        assertFalse(gate.allowed(androidx.compose.ui.geometry.Rect(0f, 0f, 400f, 790f), screen, emptyList()))
        // One group alone may draw by itself; several at once draw nothing
        // unless the owner acted on one of them.
        assertTrue(gate.pick(listOf(bottom to true), null) == 0)
        assertTrue(gate.pick(listOf(top to true, bottom to true), null) == -1)
        assertTrue(gate.pick(listOf(top to true, bottom to true), androidx.compose.ui.geometry.Offset(10f, 700f)) == 1)
        assertTrue(gate.pick(listOf(top to false), null) == -1)
    }

    @Test
    fun theSaverNoteSurvivesTheReadbackAndSixtyIsNotCalledRefused() {
        val note = com.jarvis.client.data.ScreenRate.readNote(60f, 60f, saving = true)
        assertTrue(note.startsWith(com.jarvis.client.data.ScreenRate.saverNote(60f)))
        assertFalse(com.jarvis.client.data.ScreenRate.refused(60f, 60f))
        assertTrue(com.jarvis.client.data.ScreenRate.refused(120f, 60f))
    }

    @Test
    fun `the phone's own request for less motion always wins`() {
        for (style in MotionStyle.entries) {
            val m = MotionChoice(style).motion(systemStill = true)
            assertTrue(style.id, m.reduced && m.cardsStill && m.switchesStill)
        }
    }

    @Test
    fun `still stops everything and standard stops nothing`() {
        assertTrue(MotionChoice(MotionStyle.STILL).motion(false).reduced)
        val standard = MotionChoice().motion(false)
        assertFalse(standard.reduced || standard.cardsStill || standard.switchesStill)
        assertEquals(120, standard.microMs)
    }

    @Test
    fun `an opening list takes no time in still and never bounces`() {
        fun size(style: MotionStyle) =
            MotionChoice(style).motion(false).size<Float>() as androidx.compose.animation.core.TweenSpec<Float>
        assertEquals(0, size(MotionStyle.STILL).durationMillis)
        assertEquals(130, size(MotionStyle.CALM).durationMillis)
        for (style in MotionStyle.entries) {
            for (step in 0..20) assertTrue(style.id, size(style).easing.transform(step / 20f) <= 1.0001f)
        }
    }

    @Test
    fun `every opening list follows the Motion setting`() {
        val root = java.io.File("src/main/java/com/jarvis/client")
        val bare = root.walkTopDown().filter { it.extension == "kt" }
            .filter { it.readText().contains("animateContentSize()") }.map { it.name }.toList()
        assertEquals(emptyList<String>(), bare)
    }

    @Test
    fun `custom holds only the areas turned off`() {
        val c = MotionChoice().withArea(MotionArea.CARDS, false)
        assertEquals(MotionStyle.CUSTOM, c.style)
        assertTrue(c.motion(false).cardsStill)
        assertFalse(c.motion(false).switchesStill || c.faceCalm(false))
        assertFalse(c.withArea(MotionArea.CARDS, true).motion(false).cardsStill)
    }

    @Test
    fun `the style picks the switch animation and plain stays plain`() {
        assertEquals(SwitchStyle.PLAIN, MotionChoice(MotionStyle.CALM).switchStyleFor(SwitchStyle.IMPORTANCE))
        assertEquals(SwitchStyle.DROP, MotionChoice(MotionStyle.LIQUID).switchStyleFor(SwitchStyle.IMPORTANCE))
        assertEquals(SwitchStyle.CHARGE, MotionChoice(MotionStyle.SCIFI).switchStyleFor(SwitchStyle.DROP))
        assertEquals(SwitchStyle.PLAIN, MotionChoice(MotionStyle.SCIFI).switchStyleFor(SwitchStyle.PLAIN))
        assertEquals(SwitchStyle.IMPORTANCE, MotionChoice().switchStyleFor(SwitchStyle.IMPORTANCE))
    }

    @Test
    fun `an old calm face carries over`() {
        val old = motionChoiceFrom(null, "", "calm")
        assertTrue(old.faceCalm(false))
        assertFalse(old.motion(false).reduced)
        assertEquals(MotionStyle.STANDARD, motionChoiceFrom(null, "", "follow").style)
        assertEquals(setOf(MotionArea.PAGES), motionChoiceFrom("custom", "pages,junk", "calm").off)
    }

    @Test
    fun `chat changes reach the phone`() {
        for ((key, value) in listOf("motion" to "scifi", "motion_faces" to "off")) {
            assertNotNull(AppSettingRoute.fromRoute("""{"app_setting":{"key":"$key","value":"$value"}}"""))
        }
    }

    @Test
    fun eachStatusPictureIsItsOwnCustomPart_withTheDesktopsIds() {
        val pictures = listOf("hourglass", "checkmark", "plane", "fill", "padlock", "moon")
        assertEquals(pictures, MotionArea.entries.drop(4).map { it.id })
        assertTrue(MotionChoice().motion(false).held.isEmpty())
        val off = MotionChoice().withArea(MotionArea.MOON, false)
        assertEquals(setOf(MotionArea.MOON), off.motion(false).held)
        assertEquals(MotionArea.entries.toSet(), MotionChoice().motion(true).held)
    }

    @Test
    fun aWaitingLineGetsTheHourglass_workDoesNot() {
        assertTrue(Steps.isWaiting("Waiting for your approval…"))
        assertTrue(Steps.isWaiting("Waking up the model…"))
        assertFalse(Steps.isWaiting(Steps.HEADLINE_THINKING))
    }

    @Test
    fun `half speed is the start and takes twice as long`() {
        val c = MotionChoice()
        assertEquals(AnimationSpeed.HALF, c.speed)
        assertEquals(2f, AnimationClock.factor(1f, c.speed.factor), 0.001f)
        // "Remove animations" (scale 0) still wins at any speed.
        assertEquals(0f, AnimationClock.factor(0f, 1f), 0f)
        assertEquals(AnimationSpeed.FULL, AnimationSpeed.FULL.step(1))
        assertEquals(AnimationSpeed.THREE_QUARTERS, AnimationSpeed.HALF.step(1))
        val kept = c.copy(speed = AnimationSpeed.FULL, themeColours = false).withArea(MotionArea.CARDS, false)
        assertEquals(AnimationSpeed.FULL, kept.speed)
        assertFalse(kept.themeColours)
    }

    @Test
    fun `only sci-fi draws an edge line, and never while things are still`() {
        assertTrue(MotionChoice(MotionStyle.SCIFI).motion(false).edgeLine)
        assertFalse(MotionChoice(MotionStyle.SCIFI).motion(true).edgeLine)
        assertFalse(MotionChoice().motion(false).edgeLine)
    }

    @Test
    fun `the screen's full rate is the pick, and battery saver lowers it`() {
        val panel = listOf(60f, 90f, 120f)
        assertEquals(120f, ScreenRate.choose(ScreenRate.FULL, panel).hz)
        assertEquals(60f, ScreenRate.effective(ScreenRate.FULL, true))
        assertEquals(60f, ScreenRate.effective(120f, true))
        assertEquals(ScreenRate.FULL, ScreenRate.effective(ScreenRate.FULL, false))
        assertEquals(null, ScreenRate.effective(null, true))
        assertEquals(ScreenRate.FULL, ScreenRate.decode(ScreenRate.encode(ScreenRate.FULL)))
    }
}
