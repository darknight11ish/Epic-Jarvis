package com.jarvis.client.ui.theme

import androidx.compose.foundation.background
import androidx.compose.runtime.ProvidableCompositionLocal
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.composed
import androidx.compose.ui.draw.drawWithCache
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.compositeOver
import androidx.compose.ui.graphics.drawscope.drawIntoCanvas
import androidx.compose.ui.graphics.nativeCanvas
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.unit.dp

/**
 * The glass look (2026-12-19, the owner: "I really like the glass widgets on
 * ios. Can we integrate the full glass widgets as an option into atlas").
 *
 * Off by default. While it is on, every [com.jarvis.client.ui.parts.Plate] is
 * see-through (its own surface colour kept at [PANEL_ALPHA]), carries a light
 * catch along its top edge, and sits over a soft colour field drawn behind
 * each screen ([glassPage]) so there is something to see through to:
 *
 * - [GlassMode.FULL] draws that field as a few soft shapes put through a real
 *   blur (`BlurMaskFilter`), and adds a faint sheen down each panel.
 * - [GlassMode.LITE] draws the same field as plain gradients - no blur at all -
 *   for a phone where the blur makes scrolling slow.
 *
 * What it does NOT do, said plainly: a panel does not blur the moving content
 * under it the way iOS does. Compose has no cheap way to do that for every
 * panel without an extra library, and the panels here sit side by side rather
 * than over each other, so the field behind them is what shows through.
 *
 * High Contrast keeps solid panels whatever the setting says ([glassActive]):
 * that theme exists to be flat and strong, and see-through panels would spend
 * exactly the contrast it is for.
 *
 * The numbers are measured, not picked: `GlassTest` composites every text tier
 * over a see-through panel over the field at its strongest, on Reactor and
 * Daylight, and holds each to 4.5:1. The desktop uses the same figures
 * (jarvis-desktop/src/glass-look.js `GLASS_NUMBERS`).
 */
enum class GlassMode { OFF, FULL, LITE }

val LocalGlass: ProvidableCompositionLocal<GlassMode> = staticCompositionLocalOf { GlassMode.OFF }

/** How much of a panel's own colour is kept. */
const val PANEL_ALPHA = 0.72f

/** The colour field at its strongest: the accent, and a violet second. */
const val GROUND_ACCENT_ALPHA = 0.12f
const val GROUND_SECOND_ALPHA = 0.10f

/** Full's blur on the colour field. */
const val GROUND_BLUR_DP = 48

/** Whether glass shows at all on this theme. */
fun glassActive(chrome: Chrome, mode: GlassMode): Boolean =
    mode != GlassMode.OFF && chrome.id != Themes.CONTRAST.id && chrome.surface1 != chrome.surface0

/** A see-through panel's colour. */
fun glassPanel(chrome: Chrome): Color = chrome.surface1.copy(alpha = chrome.surface1.alpha * PANEL_ALPHA)

/**
 * The light catch along a panel's top edge. On a dark theme it is the top
 * text colour, faint; on Daylight the white card colour, since a line of ink
 * along the top would read as a crease rather than as light.
 */
fun glassCatch(chrome: Chrome): Color =
    if (chrome.dark) chrome.textHi.copy(alpha = 0.24f) else Color.White.copy(alpha = 0.9f)

/** The panel's edge all round: a little lighter than the decorative hairline. */
fun glassEdge(chrome: Chrome): Color =
    if (chrome.dark) chrome.textHi.copy(alpha = 0.16f) else chrome.hairline

/** Full's faint sheen down a panel, top to bottom. */
fun glassSheen(chrome: Chrome): Brush = Brush.verticalGradient(
    0f to (if (chrome.dark) Color.White.copy(alpha = 0.06f) else Color.White.copy(alpha = 0.35f)),
    0.45f to Color.Transparent,
)

/** The second colour in the field: violet, the cloud family's step, so no new colour is invented. */
fun groundSecond(chrome: Chrome): Color = chrome.cloudInk

/**
 * The colour a panel actually shows at the field's strongest point, over the
 * page - what the contrast test measures text against.
 */
fun glassWorstGround(chrome: Chrome, accent: Color): List<Color> {
    val page = chrome.surface0
    val field = groundSecond(chrome).copy(alpha = GROUND_SECOND_ALPHA)
        .compositeOver(accent.copy(alpha = GROUND_ACCENT_ALPHA).compositeOver(page))
    return listOf(page, field).map { glassPanel(chrome).compositeOver(it) }
}

/**
 * A screen's page colour, plus the colour field while glass is on. Every
 * whole-screen `Column` that used to paint `.background(chrome.surface0)`
 * paints this instead, so with glass off it is exactly that one call.
 *
 * Nothing in the field moves, so it is drawn again only when the page is.
 * Full draws three soft shapes through a real blur (`BlurMaskFilter`, drawn by
 * the GPU on Android 9+); Lite draws two plain gradients and no blur.
 */
fun Modifier.glassPage(chrome: Chrome): Modifier = composed {
    val mode = LocalGlass.current
    val accent = LocalAccent.current
    val page = Modifier.background(chrome.surface0)
    if (!glassActive(chrome, mode)) return@composed page
    val second = groundSecond(chrome)
    page.drawWithCache {
        val r = size.minDimension
        if (mode == GlassMode.FULL) {
            val blurPx = GROUND_BLUR_DP.dp.toPx()
            fun paint(c: Color) = android.graphics.Paint().apply {
                isAntiAlias = true
                color = c.toArgb()
                maskFilter = android.graphics.BlurMaskFilter(blurPx, android.graphics.BlurMaskFilter.Blur.NORMAL)
            }
            val shapes = listOf(
                Triple(Offset(size.width * 0.15f, size.height * 0.10f), r * 0.42f,
                    paint(accent.copy(alpha = GROUND_ACCENT_ALPHA))),
                Triple(Offset(size.width * 0.92f, size.height * 0.85f), r * 0.48f,
                    paint(second.copy(alpha = GROUND_SECOND_ALPHA))),
                Triple(Offset(size.width * 0.80f, size.height * 0.35f), r * 0.30f,
                    paint(accent.copy(alpha = GROUND_ACCENT_ALPHA * 0.6f))),
            )
            onDrawBehind {
                drawIntoCanvas { canvas ->
                    for ((at, radius, p) in shapes) canvas.nativeCanvas.drawCircle(at.x, at.y, radius, p)
                }
            }
        } else {
            val one = Brush.radialGradient(
                listOf(accent.copy(alpha = GROUND_ACCENT_ALPHA), Color.Transparent),
                center = Offset(size.width * 0.15f, size.height * 0.10f), radius = r * 0.8f)
            val two = Brush.radialGradient(
                listOf(second.copy(alpha = GROUND_SECOND_ALPHA), Color.Transparent),
                center = Offset(size.width * 0.92f, size.height * 0.85f), radius = r * 0.9f)
            onDrawBehind {
                drawRect(one)
                drawRect(two)
            }
        }
    }
}

/** For the settings row and the chat answer: what each choice does, in one line. */
object GlassWords {
    const val TITLE = "Glass look"
    const val CAPTION = "See-through panels with a light edge, like iOS's glass widgets. Full adds a " +
        "soft blur behind them; Lite skips the blur if your phone feels slow. It also dresses " +
        "Atlas's home screen widgets."
    const val CONTRAST_NOTE =
        "High Contrast keeps solid panels, so the glass look waits until you pick another theme."
}
