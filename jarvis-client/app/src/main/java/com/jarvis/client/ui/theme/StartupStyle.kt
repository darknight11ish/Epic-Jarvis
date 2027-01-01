package com.jarvis.client.ui.theme

import androidx.compose.animation.core.CubicBezierEasing
import kotlin.math.roundToInt

/**
 * The start-up animation (2026-12-31, the owner: "Let me switch between
 * them"): the picture, how fast, and in what colour. The PC's copy is
 * startup-anim.js: same ids, names, words and timing. Drawn by
 * ui/StartupAnimation.kt. The default is the Atlas icon drawing itself in.
 */
enum class StartupStyle(val id: String, val label: String) {
    RIBBON("ribbon", "Atlas icon"),
    SKY("sky", "Holding the sky"),
    MAP("map", "The map book"),
    PLEIADES("pleiades", "His daughters"),
    OFF("off", "Off"),
    ;

    /** The speed it plays at until the owner picks one. */
    val usualSpeed: Float get() = if (this == RIBBON) 0.3f else 0.5f

    companion object {
        const val TITLE = "Start-up animation"
        const val CAPTION = "Plays when Atlas opens, and waits on the finished picture until Atlas is ready. " +
            "Click or tap to skip. Stays off when this device asks for less motion. " +
            "Or ask Atlas: \"turn off the startup animation\"."
        const val COLOUR_TITLE = "Start-up colour"
        const val SPEED_TITLE = "Start-up speed"
        const val SPEED_CAPTION = "0.3x for the Atlas icon and 0.5x for the others until you move it."

        /** At 1x the whole thing, fade included (the PC's STARTUP_BASE_MS). */
        const val BASE_MS = 900
        const val SPEED_MIN = 0.25f
        const val SPEED_MAX = 2f

        /** Where the picture is finished and the fade begins: it holds here until the app is ready. */
        const val HOLD_AT = 0.88f

        /** The longest it waits for the app to be ready (the PC off or slow). */
        const val GIVE_UP_MS = 6000

        /**
         * The share of the whole after [dtMs] more of an animation lasting [ms]:
         * it stops at [HOLD_AT] while the app is not [ready] (the PC's advance).
         */
        fun advance(share: Float, dtMs: Float, ms: Int, ready: Boolean): Float {
            val next = (share + dtMs / ms).coerceAtMost(1f)
            return if (ready || share > HOLD_AT) next else next.coerceAtMost(HOLD_AT)
        }

        /** What "slower" and "faster" step through, and the chat's ids for them. */
        val SPEED_STEPS = listOf(0.25f, 0.3f, 0.5f, 0.75f, 1f, 1.25f, 1.5f, 1.75f, 2f)

        fun speedId(speed: Float): String = "x" + (speed * 100).roundToInt().toString().padStart(3, '0')

        fun byId(id: String?): StartupStyle = entries.firstOrNull { it.id == id } ?: RIBBON

        /** The speed in use: [chosen], or the picture's own when nothing was chosen (0). */
        fun speed(chosen: Float, style: StartupStyle): Float =
            if (chosen in SPEED_MIN..SPEED_MAX) chosen else style.usualSpeed

        /**
         * What to store for a chat value ("x050", "faster", "slower",
         * "default"), 0 meaning the usual speed, or null for anything else.
         */
        fun chosenSpeed(value: String, chosen: Float, style: StartupStyle): Float? {
            val now = speed(chosen, style)
            return when (value) {
                "default" -> 0f
                "faster" -> SPEED_STEPS.firstOrNull { it > now + 0.001f } ?: SPEED_MAX
                "slower" -> SPEED_STEPS.lastOrNull { it < now - 0.001f } ?: SPEED_MIN
                else -> SPEED_STEPS.firstOrNull { speedId(it) == value }
            }
        }

        fun durationMs(speed: Float): Int = (BASE_MS / speed).roundToInt()

        fun speedText(speed: Float): String = String.format(
            java.util.Locale.US, "%.2fx, about %.1f s", speed, durationMs(speed) / 1000f,
        )
    }
}

/** The theme's colour, or a different one at each start. */
enum class StartupColour(val id: String, val label: String) {
    THEME("theme", "Theme colour"),
    CHANGE("change", "New colour each time"),
    ;

    companion object {
        /** How far the icon's own colours turn for each of the five, as on the PC. */
        val HUES = listOf(0f, 150f, -100f, 30f, 95f)

        fun byId(id: String?): StartupColour = entries.firstOrNull { it.id == id } ?: THEME

        /** This start's colour: never the same as the [last] one. */
        fun next(last: Int): Int = (last + 1).mod(HUES.size)
    }
}

/** Everything the icon ribbon looks like at one moment (the PC's ribbonAt). */
data class RibbonFrame(
    /** How far the right leg, the left stroke and the crossbar have wiped in, 0..1.12. */
    val right: Float,
    val left: Float,
    val bar: Float,
    val scale: Float,
    val word: Float,
    val alpha: Float,
) {
    companion object {
        private val Wipe = CubicBezierEasing(0.45f, 0f, 0.25f, 1f)
        private val Settle = CubicBezierEasing(0.2f, 0.7f, 0.2f, 1f)
        private val InOut = CubicBezierEasing(0.42f, 0f, 0.58f, 1f)
        private val In = CubicBezierEasing(0.42f, 0f, 1f, 1f)

        private fun share(t: Float, delay: Float, length: Float) = ((t - delay) / length).coerceIn(0f, 1f)

        /** [t] is the share of the whole time that has passed, 0..1. */
        fun at(t: Float) = RibbonFrame(
            right = 1.12f * Wipe.transform(share(t, 0.2f, 0.4f)),
            left = 1.12f * Wipe.transform(share(t, 0f, 0.4f)),
            bar = 1.12f * Wipe.transform(share(t, 0.42f, 0.4f)),
            scale = 0.95f + 0.05f * Settle.transform(share(t, 0f, 0.85f)),
            word = InOut.transform(share(t, 0.55f, 0.25f)),
            alpha = 1f - In.transform(share(t, 0.88f, 0.12f)),
        )
    }
}
