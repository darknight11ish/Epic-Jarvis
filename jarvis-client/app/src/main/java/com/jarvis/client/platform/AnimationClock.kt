package com.jarvis.client.platform

import android.content.Context
import android.database.ContentObserver
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.InternalComposeUiApi
import androidx.compose.ui.MotionDurationScale
import androidx.compose.ui.platform.WindowRecomposerFactory
import androidx.compose.ui.platform.WindowRecomposerPolicy
import androidx.compose.ui.platform.createLifecycleAwareWindowRecomposer

/**
 * How long every Compose animation in the app takes (the "Animation speed"
 * setting, 2026-12-30: half speed to start).
 *
 * One number for the whole app rather than one per animation: Compose asks its
 * [MotionDurationScale] on every frame, so tweens, springs, repeating pictures
 * and page changes all follow, including ones written later. Android's own
 * animator scale is kept inside it ("Remove animations" is scale 0 and still
 * wins). Scrolling and flings are not touched: Compose keeps its own scale for
 * those. The face draws from its own frame clock and is not touched either.
 *
 * Anything that waits in real time for an animation to finish must use
 * [stretched].
 */
object AnimationClock : MotionDurationScale {

    /** 0.5 is half speed. Set by the theme from the owner's choice. */
    var speed by mutableFloatStateOf(0.5f)

    private var system by mutableFloatStateOf(1f)

    override val scaleFactor: Float get() = factor(system, speed)

    /** How much longer an animation takes: the system's scale over the speed. */
    fun factor(system: Float, speed: Float): Float =
        system.coerceAtLeast(0f) / speed.coerceIn(0.1f, 1f)

    /** A real-time wait that has to outlast an animation of [ms] at normal speed. */
    fun stretched(ms: Long): Long = (ms * scaleFactor.coerceAtLeast(1f)).toLong()

    /** Every window's recomposer takes its scale from here. Call once, at app start. */
    @OptIn(InternalComposeUiApi::class)
    fun install(context: Context) {
        val app = context.applicationContext
        fun read() {
            system = runCatching {
                Settings.Global.getFloat(app.contentResolver, Settings.Global.ANIMATOR_DURATION_SCALE, 1f)
            }.getOrDefault(1f)
        }
        read()
        runCatching {
            app.contentResolver.registerContentObserver(
                Settings.Global.getUriFor(Settings.Global.ANIMATOR_DURATION_SCALE),
                false,
                object : ContentObserver(Handler(Looper.getMainLooper())) {
                    override fun onChange(selfChange: Boolean) = read()
                },
            )
        }
        WindowRecomposerPolicy.setFactory(
            WindowRecomposerFactory { root -> root.createLifecycleAwareWindowRecomposer(this) },
        )
    }
}
