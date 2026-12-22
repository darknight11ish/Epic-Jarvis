package com.jarvis.client.service

import android.animation.ValueAnimator
import android.content.Context
import android.graphics.Canvas
import android.os.SystemClock
import android.view.View
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.CanvasDrawScope
import androidx.compose.ui.unit.Density
import androidx.compose.ui.unit.LayoutDirection
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.data.calmFace
import com.jarvis.client.face.CritterFace
import com.jarvis.client.face.ExtrasFeed
import com.jarvis.client.face.Face
import com.jarvis.client.face.FaceHost
import com.jarvis.client.face.Faces
import com.jarvis.client.face.drawFace
import com.jarvis.client.face.gl.MeshFaces
import com.jarvis.client.net.AnimalOptions

/**
 * The face over other apps while it hangs out ([com.jarvis.client.data.HangOut]):
 * the same face, drawn by the same code as Home's ([FaceHost], [drawFace]),
 * with nothing behind it.
 *
 * A plain View, not Compose: a service has no window for Compose to live in.
 * It draws only while it is on a screen that is on - at most thirty times a
 * second, and as seldom as Home's own face when it rests.
 */
internal class FloatingFaceView(context: Context) : View(context) {
    private val feed = ExtrasFeed(floating = true)
    private val host = FaceHost(feed)
    private val scope = CanvasDrawScope()
    private val mouth = FloatArray(MOUTH)
    private var last = 0L
    private var running = false
    private val tick = Runnable { step() }

    /** The face chosen in both apps, or null for the two that need a window of their own. */
    fun face(): Face? = faceNow()

    /** The finger is on it: awake again. */
    fun touched() = feed.touched()

    val state get() = JarvisRuntime.face.value

    private fun step() {
        if (!running) return
        val now = SystemClock.uptimeMillis()
        val dt = ((now - last) / 1000f).coerceIn(0f, 0.25f)
        last = now
        val face = faceNow()
        if (face != null) {
            val look = JarvisRuntime.appearance
            val less = !ValueAnimator.areAnimatorsEnabled()
            val speaker = JarvisRuntime.voice.speaker
            val said = speaker.mouthNow(mouth)
            val fresh = host.advance(
                dtIn = dt,
                wanted = JarvisRuntime.face.value,
                micIn = JarvisRuntime.voice.micLevel.value,
                voiceIn = if (said) mouth[0] else speaker.level.value,
                bindings = look.bindings.value,
                face = face,
                calm = look.look.value.motion.calmFace(less) || look.look.value.motionChoice.faceCalm(less),
                voiceMouth = if (said) mouth else null,
                serious = JarvisRuntime.faceSerious.value,
                still = AnimalOptions.effectiveStill(look.animal.value, look.look.value.stillAnimal, look.animalMigrated.value),
                offline = JarvisRuntime.faceOffline.value,
            )
            if (fresh) invalidate()
        }
        postDelayed(tick, FRAME_MS)
    }

    private fun run(on: Boolean) {
        if (on == running) return
        running = on
        removeCallbacks(tick)
        if (on) {
            last = SystemClock.uptimeMillis()
            post(tick)
        }
    }

    // Covers all of it: this view hidden, its window hidden, the screen off.
    override fun onVisibilityAggregated(isVisible: Boolean) {
        super.onVisibilityAggregated(isVisible)
        run(isVisible)
    }

    override fun onDetachedFromWindow() {
        run(false)
        super.onDetachedFromWindow()
    }

    override fun onDraw(canvas: Canvas) {
        val face = faceNow() ?: return
        val f = host.snapshot()
        if (f.faceId != null && f.faceId != face.id) return
        scope.draw(
            Density(context),
            LayoutDirection.Ltr,
            androidx.compose.ui.graphics.Canvas(canvas),
            Size(width.toFloat(), height.toFloat()),
        ) {
            drawFace(f, face, notches = 0, glow = null, background = GROUND, glowScale = 0f, floating = true)
        }
    }

    companion object {
        private const val FRAME_MS = 33L
        /** As many numbers as [com.jarvis.client.audio.Speaker.mouthNow] can write. */
        private const val MOUTH = 5
        /** Only what a dimmed face fades towards; nothing is painted behind it. */
        private val GROUND = Color(0xFF0B0E13)

        fun faceNow(): Face? {
            if (!JarvisRuntime.isInitialized) return null
            val id = JarvisRuntime.appearance.faceId.value
            return if (MeshFaces.isMesh(id)) null else Faces.byId(id)
        }

        fun character(): Boolean = faceNow() is CritterFace
    }
}
