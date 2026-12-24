package com.jarvis.client

import com.jarvis.client.data.FaceTuning
import com.jarvis.client.face.AnimalNow
import com.jarvis.client.face.Bindings
import com.jarvis.client.face.CritterFace
import com.jarvis.client.face.Ease
import com.jarvis.client.face.ExtraFrame
import com.jarvis.client.face.ExtrasFeed
import com.jarvis.client.face.ExtrasNow
import com.jarvis.client.face.FaceBudget
import com.jarvis.client.face.FaceEase
import com.jarvis.client.face.FaceFrame
import com.jarvis.client.face.FaceHost
import com.jarvis.client.face.FacePower
import com.jarvis.client.face.FaceWatch
import com.jarvis.client.face.FrameRateTarget
import com.jarvis.client.face.Look
import com.jarvis.client.face.QualityTier
import com.jarvis.client.face.RestPace
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * "Balanced" (the owner's pick, 2026-12-24): lively while he uses it, gentle
 * after 30 seconds alone, at 20% battery or on a warm phone, dozing after ten
 * minutes - and "Keep it lively" turns all of that off.
 */
class FaceEaseTest {

    private val fine = FacePower(percent = 62)

    private fun level(power: FacePower = fine, aloneS: Int = 0, lively: Boolean = false, busy: Boolean = false, company: Boolean = false) =
        FaceEase.level(lively, busy, power, aloneS * 1000L, company)

    @After
    fun tidy() {
        ExtrasNow.ease = Ease.FULL
        ExtrasNow.watch = FaceWatch.OFF
        AnimalNow.focusOn = false
    }

    @Test
    fun `it is lively in use, gentle after 30 seconds alone and dozing after ten minutes`() {
        assertEquals(Ease.FULL, level(aloneS = 0))
        assertEquals(Ease.FULL, level(aloneS = 29))
        assertEquals(Ease.GENTLE, level(aloneS = 30))
        assertEquals(Ease.GENTLE, level(aloneS = 599))
        assertEquals(Ease.DOZE, level(aloneS = 600))
    }

    @Test
    fun `a low battery or a warm phone is gentle at once, and a charger lifts the battery`() {
        assertEquals(Ease.FULL, level(FacePower(percent = 21)))
        assertEquals(Ease.GENTLE, level(FacePower(percent = 20)))
        assertEquals(Ease.GENTLE, level(FacePower(percent = 62, heat = 1)))
        assertEquals(Ease.FULL, level(FacePower(percent = 9, charging = true)))
        assertEquals("lively for as long as it charges", Ease.FULL, level(FacePower(percent = 62, charging = true), aloneS = 5_000))
        assertEquals("a charger warms a phone too", Ease.GENTLE, level(FacePower(percent = 62, charging = true, heat = 1)))
    }

    @Test
    fun `Battery Saver is gentle in the hand and dozes as soon as it is left alone`() {
        assertEquals(Ease.GENTLE, level(FacePower(percent = 62, saver = true)))
        assertEquals(Ease.DOZE, level(FacePower(percent = 62, saver = true), aloneS = 30))
    }

    @Test
    fun `it is never eased while Atlas listens, thinks or talks, and never asleep while it waits for a yes`() {
        for (s in FaceState.entries) {
            assertEquals("$s", s in listOf(FaceState.LISTENING, FaceState.THINKING, FaceState.SPEAKING), FaceEase.busy(s))
            assertEquals("$s", s in listOf(FaceState.LISTENING, FaceState.SPEAKING), FaceEase.talking(s))
            assertEquals("$s", s in listOf(FaceState.APPROVAL, FaceState.ERROR), FaceEase.waiting(s))
        }
        val worst = FacePower(percent = 3, heat = 2, saver = true)
        assertEquals(Ease.FULL, level(worst, aloneS = 9_999, busy = true))
    }

    @Test
    fun `kept lively, neither time, battery, heat nor Battery Saver eases it`() {
        assertEquals(Ease.FULL, level(FacePower(percent = 3, heat = 2, saver = true), aloneS = 9_999, lively = true))
        // Under the phone's Battery Saver: the lightest picture, but its own full movement.
        val b = FaceBudget.resolve(FaceTuning(lively = true), phoneSaver = true, heat = 0, governedTier = QualityTier.HIGH, governedExtraStride = 0, panelHz = 120f)
        assertFalse(b.calm)
        assertEquals(QualityTier.LOW, b.tier)
        assertEquals(30, b.fps)
        // The owner's own switch still calms it, whatever else is set.
        assertTrue(FaceBudget.resolve(FaceTuning(lively = true, batterySaver = true), false, 0, QualityTier.HIGH, 0, 120f).calm)
        assertTrue(FaceBudget.resolve(FaceTuning(), true, 0, QualityTier.HIGH, 0, 120f).calm)
    }

    @Test
    fun `watching a video or a focus session together it is gentle, never asleep`() {
        assertEquals(Ease.GENTLE, level(aloneS = 5_000, company = true))
        assertEquals(Ease.GENTLE, level(FacePower(saver = true), aloneS = 5_000, company = true))
        assertFalse(ExtrasNow.keepingCompany())
        ExtrasNow.watch = FaceWatch.WATCHING
        assertTrue(ExtrasNow.keepingCompany())
        ExtrasNow.watch = FaceWatch.OFF
        AnimalNow.focusOn = true
        assertTrue(ExtrasNow.keepingCompany())
    }

    @Test
    fun `the big face draws at most 30 a second when gentle and 10 dozing, and a trick plays in full`() {
        assertEquals(0, FaceEase.cap(0, Ease.FULL))
        assertEquals(60, FaceEase.cap(60, Ease.FULL))
        assertEquals("a chosen 120 rests too", 30, FaceEase.cap(120, Ease.GENTLE))
        assertEquals("every frame becomes 30", 30, FaceEase.cap(0, Ease.GENTLE))
        assertEquals("never raised", 2, FaceEase.cap(2, Ease.DOZE))
        assertEquals(10, FaceEase.cap(15, Ease.DOZE))
        assertEquals(0, FaceEase.cap(0, Ease.GENTLE, moment = true))
    }

    @Test
    fun `the floating face draws 60 talking, 30 resting, 15 gentle and 10 dozing`() {
        assertEquals(60, FaceEase.floatingFps(Ease.FULL, quick = true, saver = false))
        assertEquals(30, FaceEase.floatingFps(Ease.FULL, quick = true, saver = true))
        assertEquals(30, FaceEase.floatingFps(Ease.FULL, quick = false, saver = false))
        assertEquals(15, FaceEase.floatingFps(Ease.GENTLE, quick = false, saver = false))
        assertEquals(10, FaceEase.floatingFps(Ease.DOZE, quick = false, saver = true))
    }

    /** An animal that plays no happenings; nothing is drawn. */
    private class Plain : CritterFace("fake", "Fake", "") {
        override fun busyAt(state: FaceState, t: Float) = false
        override fun pose(f: FaceFrame) = FloatArray(0)
        override fun uniformsOf(p: FloatArray, mouth: FloatArray?) = emptyMap<String, FloatArray>()
        override fun overlayOf(p: FloatArray, yaw: Float, pitch: Float) = floatArrayOf(0f, 0f, 0f)
    }

    private fun drawn(ease: Ease, state: FaceState = FaceState.IDLE, target: FrameRateTarget = FrameRateTarget.AUTO): Float {
        ExtrasNow.ease = ease
        val host = FaceHost()
        val face = Plain()
        val pace = RestPace(target, headroom = true, ease = ease)
        fun step() = host.advance(1f / 120, state, null, null, Bindings.DEFAULTS, face, pace = pace)
        repeat(240) { step() }
        return (0 until 240).count { step() } / 2f
    }

    @Test
    fun `on Home the frames really drop`() {
        assertEquals(60f, drawn(Ease.FULL), 1f)
        assertEquals(30f, drawn(Ease.GENTLE), 1f)
        assertEquals(30f, drawn(Ease.GENTLE, target = FrameRateTarget.MAX), 1f)
        assertEquals(10f, drawn(Ease.DOZE), 1f)
        assertEquals("a talking face is untouched", 120f, drawn(Ease.FULL, FaceState.SPEAKING), 1f)
    }

    private fun ExtrasFeed.run(seconds: Float) = repeat((seconds * 20).toInt()) {
        step(0.05f, "cat", FaceState.IDLE, calm = false, still = false, serious = false, today = "2026-12-24", trickLens = FloatArray(0))
    }

    @Test
    fun `gentle halves the movement and holds the place behind it still`() {
        val feed = ExtrasFeed()
        feed.run(3f)
        assertTrue(feed.snapshot().moving)
        assertEquals(1f, feed.snapshot().life, 0f)
        ExtrasNow.ease = Ease.GENTLE
        feed.run(3f)
        val at = feed.snapshot().placeT
        assertFalse(feed.snapshot().moving)
        assertEquals(ExtraFrame.GENTLE, feed.snapshot().life, 0.001f)
        feed.run(2f)
        assertEquals("the processor has nothing new to paint", at, feed.snapshot().placeT, 0.0)
        ExtrasNow.ease = Ease.FULL
        feed.run(3f)
        assertTrue(feed.snapshot().placeT > at)
        assertEquals(1f, feed.snapshot().life, 0.001f)
    }

    @Test
    fun `dozing is asleep on screen, and only an idle face dozes`() {
        val feed = ExtrasFeed()
        ExtrasNow.ease = Ease.DOZE
        assertEquals(FaceState.STANDBY, feed.resting(FaceState.IDLE, still = false))
        assertEquals(FaceState.SPEAKING, feed.resting(FaceState.SPEAKING, still = false))
        assertEquals(FaceState.APPROVAL, feed.resting(FaceState.APPROVAL, still = false))
        // The Face studio's small pictures show the look, never a sleeping one.
        assertEquals(FaceState.IDLE, ExtrasFeed(fixed = Look()).resting(FaceState.IDLE, still = false))
        ExtrasNow.ease = Ease.FULL
        assertEquals("a touch wakes it at once", FaceState.IDLE, feed.resting(FaceState.IDLE, still = false))
    }

    @Test
    fun `the choice is kept, and an older line reads as Balanced`() {
        val kept = FaceTuning(lively = true)
        assertEquals(kept, FaceTuning.decode(kept.encode()))
        assertFalse(FaceTuning.decode("q=high;f=auto;s=1.0;a=1;b=0").lively)
        assertFalse(FaceTuning().lively)
    }
}
