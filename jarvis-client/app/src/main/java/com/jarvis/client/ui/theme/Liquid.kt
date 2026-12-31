package com.jarvis.client.ui.theme

import androidx.compose.runtime.Immutable
import androidx.compose.runtime.ProvidableCompositionLocal
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color

/**
 * The Aurora Glass theme (2026-12-30, the owner: "I want a true quality liquid
 * glass with adjustable transparency as a UI theme in atlas").
 *
 * On the phone: a soft, still colour field behind the screens, and cards that
 * let it through under a lit rim. It goes on top of Reactor or Daylight, is
 * off to start, and High Contrast ignores it. The desktop also bends the
 * backdrop at the edges of its floating bars (liquid.js); the phone does
 * not do that yet, and the words here do not claim it.
 */
object LiquidWords {
    const val TITLE = "Aurora Glass theme"
    const val CAPTION = "See-through cards with a lit edge, on top of Reactor or Daylight. " +
        "Approval cards stay solid. Off to start."
    const val CLEAR_TITLE = "How see-through"
    const val CLEAR_CAPTION = "Left is almost solid, right is the clearest. Small text is drawn " +
        "stronger as the glass gets clearer."
    const val CONTRAST_NOTE =
        "High Contrast keeps solid cards, so Aurora Glass waits until you pick another theme."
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

    fun cardKeep(value: Int): Float =
        KEEP_SOLID + (KEEP_CLEAR - KEEP_SOLID) * (clear(value) / 100f)

    /** The theme's colours with the text tiers lifted for a clear setting. */
    fun readable(chrome: Chrome, value: Int): Chrome = when {
        clear(value) >= FULL_TEXT_AT -> chrome.copy(textMid = chrome.textHi, textLo = chrome.textMid)
        else -> chrome.copy(textLo = chrome.textMid)
    }
}

/** Whether the theme is showing, and how see-through. */
@Immutable
data class Liquid(val on: Boolean = false, val clear: Int = LiquidGlass.CLEAR_DEFAULT)

val LocalLiquid: ProvidableCompositionLocal<Liquid> = staticCompositionLocalOf { Liquid() }

/**
 * The colour field behind a screen: two soft pools of light, drawn once per
 * frame the screen draws, never animated. Does nothing while the theme is off.
 * Put it straight after the screen's own ground colour.
 */
fun Modifier.liquidField(liquid: Liquid, accent: Color, violet: Color): Modifier =
    if (!liquid.on) {
        this
    } else {
        drawBehind {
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
            val r = size.maxDimension * 0.34f
            pool(accent, LiquidGlass.ACCENT_PEAK, Offset(size.width * 0.08f, size.height * 0.16f), r)
            pool(violet, LiquidGlass.VIOLET_PEAK, Offset(size.width * 0.96f, size.height * 0.42f), r * 0.85f)
            pool(accent, LiquidGlass.ACCENT_PEAK * 0.7f, Offset(size.width * 0.4f, size.height * 0.94f), r)
        }
    }
