package com.jarvis.client.service

import android.content.Context
import android.graphics.Canvas
import android.os.Build
import android.os.SystemClock
import android.view.View
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.drawscope.CanvasDrawScope
import androidx.compose.ui.unit.Density
import androidx.compose.ui.unit.LayoutDirection
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.data.FLOATING_FPS
import com.jarvis.client.face.CritterFace
import com.jarvis.client.face.Face
import com.jarvis.client.face.LooseFace

/**
 * The face over other apps while it hangs out ([com.jarvis.client.data.HangOut]):
 * the same face, drawn by the same code as Home's ([LooseFace]), with nothing
 * behind it.
 *
 * A plain View, not Compose: a service has no window for Compose to live in.
 * It draws thirty times a second, sixty while it talks, fewer once it is left
 * alone or the battery is low ([com.jarvis.client.face.FaceEase]), and not at all while [AvatarOverlayService] has its window hidden: the
 * screen off, the always-on display, the lock screen, a full-screen app.
 */
internal class FloatingFaceView(context: Context) : View(context) {
    private val loose = LooseFace(hangs = true)
    private val scope = CanvasDrawScope()
    private var last = 0L
    private var running = false
    private var asked = FLOATING_FPS
    private val tick = Runnable { step() }

    /** The face chosen in both apps, or null for the two that need a window of their own. */
    fun face(): Face? = faceNow()

    /** What Atlas Live is doing, for the face to act out; null outside Live. */
    var live: com.jarvis.client.FaceState?
        get() = loose.forced
        set(value) {
            if (value != loose.forced) loose.touched()
            loose.forced = value
        }

    /** The finger is on it: awake again. */
    fun touched() = loose.touched()

    val state get() = JarvisRuntime.face.value

    init {
        slowScreen(this)
    }

    private fun step() {
        if (!running) return
        val now = SystemClock.uptimeMillis()
        val dt = (now - last) / 1000f
        last = now
        steps++
        if (loose.step(dt)) invalidate()
        // Sixty a second while it talks, fewer the longer it is left alone.
        if (loose.fps != asked) {
            asked = loose.fps
            slowScreen(this, asked)
        }
        postDelayed(tick, 1000L / asked)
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

    // This view hidden or its window hidden. NOT the screen going off: Android
    // hides an activity's window then, never one like this, so the service
    // hides it (AvatarOverlayService.awake).
    override fun onVisibilityAggregated(isVisible: Boolean) {
        super.onVisibilityAggregated(isVisible)
        run(isVisible)
    }

    override fun onDetachedFromWindow() {
        run(false)
        super.onDetachedFromWindow()
    }

    override fun onDraw(canvas: Canvas) {
        scope.draw(
            Density(context),
            LayoutDirection.Ltr,
            androidx.compose.ui.graphics.Canvas(canvas),
            Size(width.toFloat(), height.toFloat()),
        ) {
            with(loose) { paint() }
        }
    }

    companion object {
        /** How many frames have been worked out in all, for the test that counts them (FloatingRestTest). */
        @Volatile internal var steps = 0L
            private set

        /**
         * Asks Android for no faster a screen than this needs. Without it a
         * small moving view is taken to want 60 or more, which keeps the whole
         * screen refreshing that fast over a page that is not moving. Only a
         * vote: whatever app is in front still gets the rate it asks for.
         */
        fun slowScreen(view: View, fps: Int = FLOATING_FPS) {
            if (Build.VERSION.SDK_INT >= 35) runCatching { view.requestedFrameRate = fps.toFloat() }
        }

        fun faceNow(): Face? = LooseFace.now()

        fun character(): Boolean = faceNow() is CritterFace
    }
}
