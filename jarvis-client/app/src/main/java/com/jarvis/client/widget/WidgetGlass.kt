package com.jarvis.client.widget

import androidx.compose.ui.unit.Dp
import androidx.glance.GlanceModifier
import androidx.glance.ImageProvider
import androidx.glance.appwidget.cornerRadius
import androidx.glance.background
import androidx.glance.unit.ColorProvider
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.R
import com.jarvis.client.data.GlassLevel
import com.jarvis.client.data.GlassPref

/**
 * The glass look on Atlas's home screen widgets (2026-12-19, the owner: "I
 * really like the glass widgets on ios. Can we integrate the full glass
 * widgets as an option into atlas").
 *
 * While the phone's Glass look ([GlassPref], Settings, Appearance) is On,
 * every Atlas widget's card is drawn from [R.drawable.widget_glass] instead of
 * its solid colour: a dark tint the wallpaper shows faintly through, a light
 * sheen fading down from the top and a light rim. A widget cannot blur the
 * wallpaper behind it (`RemoteViews` has no blur at all).
 *
 * Words never change: they keep the widgets' own solid colours, and
 * `WidgetGlassTest` holds them to 4.5:1 over a white and a black wallpaper
 * with the tint and sheen below.
 *
 * Off by default and under High Contrast, where the widgets stay solid. A
 * board widget the PC set to "Half see-through" or "See-through", or to High
 * contrast, keeps that look: the owner already chose how see-through it is.
 */
internal object WidgetGlass {

    /** The tint over the wallpaper: #0A1119. */
    const val TINT_RGB = 0x0A1119

    /**
     * How much of the tint each strength keeps, mirrored by the drawables. High
     * (0xDB, 86%) is as see-through as the widgets' words allow: GlassTest
     * holds every level to 4.5:1 over a white and a black wallpaper.
     */
    fun tintAlpha(level: GlassLevel): Int = when (level) {
        GlassLevel.LOW -> 0xF0
        GlassLevel.MEDIUM -> 0xE6
        GlassLevel.HIGH -> 0xDB
    }

    /** The drawable for one strength; [round] is the quick-link card's. */
    fun drawable(level: GlassLevel, round: Boolean): Int = when (level) {
        GlassLevel.LOW -> if (round) R.drawable.widget_glass_low_round else R.drawable.widget_glass_low
        GlassLevel.MEDIUM -> if (round) R.drawable.widget_glass_round else R.drawable.widget_glass
        GlassLevel.HIGH -> if (round) R.drawable.widget_glass_high_round else R.drawable.widget_glass_high
    }

    /** The strength picked, Medium before the app has ever run. */
    private fun level(): GlassLevel =
        runCatching { JarvisRuntime.appearance.look.value.glassLevel }.getOrDefault(GlassLevel.MEDIUM)

    /** The sheen's strongest point, at the top edge: white at 0x0A (4%). */
    const val SHEEN_ALPHA = 0x0A

    /**
     * Whether the widgets should wear glass now. False when the runtime has
     * not started (a widget drawn before the app ever ran), when the look is
     * Off, and under High Contrast.
     */
    fun on(): Boolean = runCatching {
        val look = JarvisRuntime.appearance.look.value
        val theme = JarvisRuntime.appearance.chrome.value
        look.glass != GlassPref.OFF && theme.id != "contrast"
    }.getOrDefault(false)

    /**
     * The card's ground: glass when [glass], else the widget's own solid
     * colour, either way with its own corner radius. [round] picks the 24dp
     * drawable for the quick-link card.
     */
    fun GlanceModifier.widgetGround(
        solid: ColorProvider,
        glass: Boolean,
        radius: Dp,
        round: Boolean = false,
    ): GlanceModifier =
        if (glass) {
            background(ImageProvider(drawable(level(), round)))
                .cornerRadius(radius)
        } else {
            background(solid).cornerRadius(radius)
        }

    /** One 8-bit channel of [over] composited at [alpha]/255 onto [under]. */
    private fun mix(over: Int, under: Int, alpha: Int): Int = (over * alpha + under * (255 - alpha) + 127) / 255

    /**
     * What the card shows at its brightest point (the top edge, where the
     * sheen is strongest) over a wallpaper of [wallpaperRgb]. Pure, for the
     * contrast test.
     */
    fun worstGround(wallpaperRgb: Int, level: GlassLevel = GlassLevel.HIGH): Int {
        fun ch(rgb: Int, shift: Int) = (rgb shr shift) and 0xFF
        val out = intArrayOf(16, 8, 0).map { s ->
            val tinted = mix(ch(TINT_RGB, s), ch(wallpaperRgb, s), tintAlpha(level))
            mix(0xFF, tinted, SHEEN_ALPHA)
        }
        return (out[0] shl 16) or (out[1] shl 8) or out[2]
    }
}
