package com.jarvis.client.face

import android.animation.ValueAnimator
import android.os.SystemClock
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.DrawScope
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.data.calmFace
import com.jarvis.client.face.gl.MeshFaces
import com.jarvis.client.net.AnimalOptions

/**
 * The owner's face with nothing behind it, following Atlas as Home's does -
 * for the places it is let out: over other apps (service/FloatingFace.kt) and
 * across the app's own screens (ui/parts/FaceLifeLayer.kt). The caller keeps
 * the time and gives it a square to draw in.
 *
 * @param hangs it is the one that hangs out over other apps.
 */
internal class LooseFace(hangs: Boolean) {
    private val feed = ExtrasFeed(floating = true, hangs = hangs)
    private val host = FaceHost(feed)
    private val mouth = FloatArray(MOUTH)

    /** The finger is on it: awake again. */
    fun touched() {
        FaceQuality.used(SystemClock.uptimeMillis())
        feed.touched()
    }

    /** Frames a second it wants now over other apps ([FaceEase.floatingFps]), worked out by the last [step]. */
    var fps = FaceEase.FLOATING_REST_FPS
        private set

    /** Set only by the floating figure while Atlas Live runs. */
    var forced: com.jarvis.client.FaceState? = null

    /** One step of [dt] seconds. True when there is something new to draw. */

    fun step(dt: Float): Boolean {
        val face = now() ?: return false
        val look = JarvisRuntime.appearance
        val less = !ValueAnimator.areAnimatorsEnabled()
        val speaker = JarvisRuntime.voice.speaker
        val said = speaker.mouthNow(mouth)
        // Battery saver's calm and the owner's "All speeds", as Home has them.
        val b = FaceQuality.current
        // Atlas Live behind the floating figure says what it is doing itself; a
        // card or an error still wins.
        val real = JarvisRuntime.face.value
        val state = forced?.takeIf { real != com.jarvis.client.FaceState.APPROVAL && real != com.jarvis.client.FaceState.ERROR }
            ?: real
        // Left alone, on a low battery or a warm phone it eases off (FaceEase).
        val ease = FaceQuality.easeNow(SystemClock.uptimeMillis(), state, talks = said)
        fps = FaceEase.floatingFps(ease, said || FaceEase.talking(state) || host.playing(), b.saver)
        return host.advance(
            dtIn = dt.coerceIn(0f, 0.25f),
            wanted = state,
            micIn = JarvisRuntime.voice.micLevel.value,
            voiceIn = if (said) mouth[0] else speaker.level.value,
            bindings = look.bindings.value,
            face = face,
            calm = b.calm || look.look.value.motion.calmFace(less) || look.look.value.motionChoice.faceCalm(less),
            speed = b.speed,
            voiceMouth = if (said) mouth else null,
            serious = JarvisRuntime.faceSerious.value,
            still = AnimalOptions.effectiveStill(look.animal.value, look.look.value.stillAnimal, look.animalMigrated.value),
            offline = JarvisRuntime.faceOffline.value,
            pace = FaceQuality.pace,
        )
    }

    fun DrawScope.paint() {
        val face = now() ?: return
        // Whole: with nothing round it, the close-up for small pictures
        // looked like the legs had been cut off (the owner, 2026-12-24).
        val f = host.snapshot().copy(whole = true)
        if (f.faceId != null && f.faceId != face.id) return
        drawFace(f, face, notches = 0, glow = null, background = GROUND, glowScale = 0f, floating = true)
    }

    companion object {
        /** As many numbers as [com.jarvis.client.audio.Speaker.mouthNow] can write. */
        private const val MOUTH = 5
        /** Only what a dimmed face fades towards; nothing is painted behind it. */
        private val GROUND = Color(0xFF0B0E13)

        /** Two faces need a drawing surface of their own, so they stay in their box. */
        fun can(face: Face): Boolean = !MeshFaces.isMesh(face.id)

        /** The face chosen in both apps, or null for those two. */
        fun now(): Face? {
            if (!JarvisRuntime.isInitialized) return null
            return Faces.byId(JarvisRuntime.appearance.faceId.value).takeIf(::can)
        }
    }
}
