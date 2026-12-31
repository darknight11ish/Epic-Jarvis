package com.jarvis.client.ui.theme

import androidx.compose.runtime.Immutable
import androidx.compose.runtime.ProvidableCompositionLocal
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.DrawScope

/**
 * The two glass themes on the phone (2026-12-30, the owner: "I want a true
 * quality liquid glass with adjustable transparency as a UI theme in atlas",
 * then "Add it to both desktop and Android app").
 *
 * AURORA GLASS: a soft, still colour field behind the screens, and cards that
 * let it through under a lit rim.
 *
 * LIQUID GLASS: glass on controls only, never on the words. The tabs row on
 * Home becomes a floating pane that bends what is behind it (LiquidPane.kt),
 * and the chosen mark in a row of choices flows to the next one like a drop.
 * Home's list does not scroll under the tabs row, so what the pane bends is
 * the colour ground behind the screen, not the list.
 *
 * Both go on top of Reactor or Daylight, are off to start, and High Contrast
 * ignores them.
 */
object LiquidWords {
    const val TITLE = "Glass theme"
    const val OFF = "Off"
    const val AURORA = "Aurora Glass"
    const val LIQUID = "Liquid Glass"
    const val CAPTION = "Aurora Glass: see-through cards over soft colour. Liquid Glass: " +
        "clear glass on the tabs row and choices only, which bends the colour behind it. " +
        "Approval cards stay solid. Off to start."
    const val CLEAR_TITLE = "How see-through"
    const val CLEAR_CAPTION = "Left is tinted and almost solid, right is the clearest. Small text " +
        "is drawn stronger as the glass gets clearer."
    const val CONTRAST_NOTE =
        "High Contrast keeps solid cards, so the glass themes wait until you pick another theme."
}

/** The one slider, 0 to 100, and what it means for a card. Pure, for tests. */
object LiquidGlass {
    const val CLEAR_DEFAULT = 50

    /** One "more see-through" or "less see-through" asked in chat. */
    const val CLEAR_STEP = 25

    /** How much of a card's colour is kept at slider 0 and at slider 100. */
    const val KEEP_SOLID = 0.94f
    const val KEEP_CLEAR = 0.56f

    /** Above this, muted text is drawn as full text. Faint text is muted on any glass. */
    const val FULL_TEXT_AT = 75

    /** The colour field's strongest points. */
    const val ACCENT_PEAK = 0.28f
    const val VIOLET_PEAK = 0.26f

    fun clear(value: Int): Int = value.coerceIn(0, 100)

    fun step(now: Int, more: Boolean): Int = clear(clear(now) + if (more) CLEAR_STEP else -CLEAR_STEP)

    /* Liquid Glass alone, the same numbers as the PC (liquid.js): from
       "tinted" (slider 0) to "ultra clear" (slider 100). */
    const val PANE_KEEP_SOLID = 0.92f
    const val PANE_KEEP_CLEAR = 0.08f
    const val FROST_SOLID_DP = 11f
    const val FROST_CLEAR_DP = 1.5f
    const val TINT_SOLID = 0.14f

    /** The strongest point of the two bands of colour behind Liquid Glass. */
    const val BAND_PEAK = 0.16f

    /** One spread of light from under a finger, at the calm default pace. */
    const val TOUCH_MS = 1100

    private fun between(solid: Float, clear: Float, value: Int) =
        solid + (clear - solid) * (clear(value) / 100f)

    fun paneKeep(value: Int): Float = between(PANE_KEEP_SOLID, PANE_KEEP_CLEAR, value)
    fun frostDp(value: Int): Float = between(FROST_SOLID_DP, FROST_CLEAR_DP, value)
    fun tint(value: Int): Float = between(TINT_SOLID, 0f, value)

    /**
     * A movement's length. [slow] is the one number that stretches or shortens
     * every glass movement (1 is the default, 2 twice as slow): an animation
     * speed setting only has to set [Liquid.slow]. 0 when nothing may move.
     * The screen's own frame rate is used; nothing here caps it.
     */
    fun millis(base: Int, glass: Liquid): Int =
        if (glass.still) 0 else (base * glass.slow.coerceIn(0.25f, 4f)).toInt()

    fun cardKeep(value: Int): Float =
        KEEP_SOLID + (KEEP_CLEAR - KEEP_SOLID) * (clear(value) / 100f)

    /** The theme's colours with the text tiers lifted for a clear setting. */
    fun readable(chrome: Chrome, value: Int): Chrome = when {
        clear(value) >= FULL_TEXT_AT -> chrome.copy(textMid = chrome.textHi, textLo = chrome.textMid)
        else -> chrome.copy(textLo = chrome.textMid)
    }
}

/**
 * Which glass theme is showing, and how see-through. [on] is Aurora Glass,
 * [bend] is Liquid Glass; never both.
 */
@Immutable
data class Liquid(
    val on: Boolean = false,
    val clear: Int = LiquidGlass.CLEAR_DEFAULT,
    val bend: Boolean = false,
    /** See [LiquidGlass.millis]. */
    val slow: Float = 1f,
    /** Motion is Still, or Android's "Remove animations" is on. */
    val still: Boolean = false,
)

val LocalLiquid: ProvidableCompositionLocal<Liquid> = staticCompositionLocalOf { Liquid() }

/**
 * The colour ground behind a screen: soft pools of light for Aurora Glass, two
 * quiet bands for Liquid Glass (so clear glass has something to bend). Drawn
 * once per frame the screen draws, never animated. Nothing while both are off.
 * Put it straight after the screen's own ground colour.
 */
fun Modifier.liquidField(liquid: Liquid, accent: Color, violet: Color): Modifier =
    if (!liquid.on && !liquid.bend) {
        this
    } else {
        drawBehind { glassGround(liquid, accent, violet, size) }
    }

/**
 * The same ground, drawn for an area of [area] size: the Liquid Glass pane
 * draws its own copy, moved to where it sits, so the two line up.
 */
fun DrawScope.glassGround(liquid: Liquid, accent: Color, violet: Color, area: Size) {
    if (liquid.bend) {
        fun band(color: Color, from: Offset, to: Offset) {
            drawRect(
                brush = Brush.linearGradient(
                    0.06f to color.copy(alpha = 0f),
                    0.22f to color.copy(alpha = LiquidGlass.BAND_PEAK),
                    0.34f to color.copy(alpha = 0f),
                    0.62f to color.copy(alpha = 0f),
                    0.74f to color.copy(alpha = LiquidGlass.BAND_PEAK),
                    0.9f to color.copy(alpha = 0f),
                    start = from,
                    end = to,
                ),
                size = area,
            )
        }
        band(violet, Offset.Zero, Offset(area.width, area.width * 0.45f))
        band(accent, Offset(area.width * 0.1f, 0f), Offset(area.width * 0.7f, area.width * 0.9f))
        return
    }
    fun pool(color: Color, peak: Float, at: Offset, radius: Float) {
        drawCircle(
            brush = Brush.radialGradient(
                0f to color.copy(alpha = peak),
                0.45f to color.copy(alpha = peak * 0.8f),
                1f to color.copy(alpha = 0f),
                center = at,
                radius = radius,
            ),
            radius = radius,
            center = at,
        )
    }
    val r = area.maxDimension * 0.34f
    pool(accent, LiquidGlass.ACCENT_PEAK, Offset(area.width * 0.08f, area.height * 0.16f), r)
    pool(violet, LiquidGlass.VIOLET_PEAK, Offset(area.width * 0.96f, area.height * 0.42f), r * 0.85f)
    pool(accent, LiquidGlass.ACCENT_PEAK * 0.7f, Offset(area.width * 0.4f, area.height * 0.94f), r)
}
