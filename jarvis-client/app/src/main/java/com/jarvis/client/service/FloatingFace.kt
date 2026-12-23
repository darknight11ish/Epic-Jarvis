package com.jarvis.client.service

import android.content.Context
import android.graphics.Canvas
import android.os.SystemClock
import android.view.View
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.drawscope.CanvasDrawScope
import androidx.compose.ui.unit.Density
import androidx.compose.ui.unit.LayoutDirection
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.face.CritterFace
import com.jarvis.client.face.Face
import com.jarvis.client.face.LooseFace

/**
 * The face over other apps while it hangs out ([com.jarvis.client.data.HangOut]):
 * the same face, drawn by the same code as Home's ([LooseFace]), with nothing
 * behind it.
 *
 * A plain View, not Compose: a service has no window for Compose to live in.
 * It draws only while it is on a screen that is on - at most thirty times a
 * second, and as seldom as Home's own face when it rests.
 */
internal class FloatingFaceView(context: Context) : View(context) {
    private val loose = LooseFace(hangs = true)
    private val scope = CanvasDrawScope()
    private var last = 0L
    private var running = false
    private val tick = Runnable { step() }

    /** The face chosen in both apps, or null for the two that need a window of their own. */
    fun face(): Face? = faceNow()

    /** The finger is on it: awake again. */
    fun touched() = loose.touched()

    val state get() = JarvisRuntime.face.value

    private fun step() {
        if (!running) return
        val now = SystemClock.uptimeMillis()
        val dt = (now - last) / 1000f
        last = now
        if (loose.step(dt)) invalidate()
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
        private const val FRAME_MS = 33L

        fun faceNow(): Face? = LooseFace.now()

        fun character(): Boolean = faceNow() is CritterFace
    }
}
