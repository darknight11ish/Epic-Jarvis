package com.jarvis.client.ui.theme

import androidx.compose.animation.core.CubicBezierEasing
import androidx.compose.animation.core.Easing
import androidx.compose.animation.core.LinearOutSlowInEasing

/**
 * The one Motion setting on this phone (2026-12-21, the owner: "one Motion
 * setting", "styles all of the above"). The PC's own copy is motion.js, and the
 * two use the same names and words.
 *
 * It can only reduce what Android allows: with "Remove animations" on,
 * everything is Still whatever is picked. Stop buttons and working signs stay
 * on screen in every style; only movement stops.
 */
enum class MotionStyle(val id: String, val label: String, val line: String) {
    STILL("still", "Still", "Nothing moves. Stop and working signs stay on screen."),
    CALM("calm", "Calm", "Short, soft changes. Plain switches and slower faces."),
    STANDARD("standard", "Standard", "Atlas as it has always moved."),
    LIVELY("lively", "Lively", "Springier, with a little bounce."),
    LIQUID("liquid", "Liquid", "Soft flowing curves, and liquid-drop switches."),
    SCIFI("scifi", "Sci-fi", "Quick and sharp, and switches charge up with sparks."),
    CUSTOM("custom", "Custom", "Standard, with the parts you turn off held still."),
    ;

    companion object {
        fun byId(id: String?): MotionStyle = entries.firstOrNull { it.id == id } ?: STANDARD
    }
}

/** The parts that can be switched one by one, in Custom. */
enum class MotionArea(val id: String, val label: String) {
    FACES("faces", "Faces"),
    SWITCHES("switches", "Switches"),
    PAGES("pages", "Pages and tabs"),
    CARDS("cards", "Cards"),

    // The six status pictures (ui/parts/StatusArt.kt, 2026-12-27), same ids
    // as motion.js.
    HOURGLASS("hourglass", "Waiting hourglass"),
    CHECKMARK("checkmark", "Done checkmark"),
    PLANE("plane", "Sending plane"),
    FILL("fill", "Download fill"),
    PADLOCK("padlock", "Approval padlock"),
    MOON("moon", "Quiet-hours moon"),
    ;

    companion object {
        fun byId(id: String?): MotionArea? = entries.firstOrNull { it.id == id }
    }
}

/** Animation speed: how fast everything that moves plays. Same ids as motion.js. */
enum class AnimationSpeed(val id: String, val label: String, val factor: Float) {
    HALF("half", "Half speed", 0.5f),
    THREE_QUARTERS("three_quarters", "Three quarters", 0.75f),
    FULL("full", "Full speed", 1f),
    ;

    /** One step faster (+1) or slower (-1), stopping at the ends. */
    fun step(by: Int): AnimationSpeed = entries[(ordinal + by).coerceIn(0, entries.lastIndex)]

    companion object {
        fun byId(id: String?): AnimationSpeed = entries.firstOrNull { it.id == id } ?: HALF
    }
}

/**
 * The owner's pick: a style, (for Custom only) the areas held still, how fast,
 * and whether animation highlights use the colour theme (off: Atlas blue).
 */
data class MotionChoice(
    val style: MotionStyle = MotionStyle.STANDARD,
    val off: Set<MotionArea> = emptySet(),
    val speed: AnimationSpeed = AnimationSpeed.HALF,
    val themeColours: Boolean = true,
) {
    /** Whether nothing in [area] should move. [systemStill] is Android's own ask. */
    fun areaStill(area: MotionArea, systemStill: Boolean): Boolean =
        systemStill || style == MotionStyle.STILL || (style == MotionStyle.CUSTOM && area in off)

    /** Whether the face should be drawn calm. */
    fun faceCalm(systemStill: Boolean): Boolean =
        style == MotionStyle.CALM || areaStill(MotionArea.FACES, systemStill)

    /** The switch animation to use, given the owner's Switch animation choice. */
    fun switchStyleFor(chosen: SwitchStyle): SwitchStyle = when {
        chosen == SwitchStyle.PLAIN -> SwitchStyle.PLAIN
        style == MotionStyle.CALM -> SwitchStyle.PLAIN
        style == MotionStyle.LIQUID -> SwitchStyle.DROP
        style == MotionStyle.SCIFI -> SwitchStyle.CHARGE
        else -> chosen
    }

    /** Turning one area on or off picks Custom (starting clean unless already Custom). */
    fun withArea(area: MotionArea, on: Boolean): MotionChoice {
        val base = if (style == MotionStyle.CUSTOM) off else emptySet()
        return copy(style = MotionStyle.CUSTOM, off = if (on) base - area else base + area)
    }

    /** The theme's durations and curve for this choice. */
    fun motion(systemStill: Boolean): Motion {
        val still = systemStill || style == MotionStyle.STILL
        val (micro, enter, state) = when (style) {
            MotionStyle.CALM -> Triple(80, 130, 180)
            MotionStyle.LIVELY -> Triple(140, 240, 340)
            MotionStyle.LIQUID -> Triple(170, 280, 390)
            MotionStyle.SCIFI -> Triple(80, 140, 200)
            else -> Triple(120, 200, 280)
        }
        return Motion(
            ease = easeFor(style),
            microMs = micro,
            enterMs = enter,
            stateMs = state,
            reduced = still,
            cardsStill = areaStill(MotionArea.CARDS, systemStill),
            switchesStill = areaStill(MotionArea.SWITCHES, systemStill),
            held = MotionArea.entries.filter { areaStill(it, systemStill) }.toSet(),
            loopPace = if (style == MotionStyle.CALM) 1.6f else 1f,
            edgeLine = style == MotionStyle.SCIFI && !still,
        )
    }
}

private fun easeFor(style: MotionStyle): Easing = when (style) {
    MotionStyle.CALM -> LinearOutSlowInEasing
    MotionStyle.LIVELY -> CubicBezierEasing(0.34f, 1.56f, 0.64f, 1f)
    MotionStyle.LIQUID -> CubicBezierEasing(0.34f, 1.3f, 0.5f, 1f)
    MotionStyle.SCIFI -> CubicBezierEasing(0.2f, 0.9f, 0.1f, 1f)
    else -> JarvisEase
}

/** The Settings row's words. */
object MotionWords {
    const val SPEED_TITLE = "Animation speed"
    const val SPEED_CAPTION = "How fast things move. Half speed to start. The face keeps its own pace. " +
        "Or ask Atlas: \"set animation speed to full speed\"."
    const val COLOURS_TITLE = "Theme colours in animations"
    const val COLOURS_CAPTION = "On: sparks, status pictures and the Sci-fi line use your colour theme. " +
        "Off: they stay Atlas blue."

    const val TITLE = "Motion"
    const val CAPTION = "How much moves. Android's \"Remove animations\" always wins. " +
        "Or ask Atlas: \"set motion to calm\"."
}
