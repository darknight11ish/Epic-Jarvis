package com.jarvis.client.ui

import androidx.compose.animation.core.CubicBezierEasing
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathMeasure
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.graphics.drawscope.scale
import androidx.compose.ui.graphics.drawscope.translate
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.nativeCanvas
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.graphics.vector.PathParser
import androidx.compose.ui.input.pointer.pointerInput
import com.jarvis.client.ui.theme.LocalAccent
import com.jarvis.client.ui.theme.LocalChrome
import com.jarvis.client.ui.theme.StartupStyle

private val DrawEase = CubicBezierEasing(0f, 0f, 0.58f, 1f)
private val PopEase = CubicBezierEasing(0.3f, 1.6f, 0.5f, 1f)
private val UpEase = CubicBezierEasing(0.2f, 0.8f, 0.2f, 1f)
private val OutEase = CubicBezierEasing(0.42f, 0f, 1f, 1f)

/** How far a step that waits [delay] and lasts [length] (shares of the whole) is at [t]. */
private fun step(t: Float, delay: Float, length: Float): Float = ((t - delay) / length).coerceIn(0f, 1f)

private fun path(d: String): Path = PathParser().parsePathString(d).toPath()

private class Star(val x: Float, val y: Float, val r: Float, val delay: Float, val accent: Boolean = false)

/**
 * Plays once over the app's first screen, then calls [onDone]. A tap skips.
 * The app underneath is already being built, so nothing waits for this. The
 * shapes and timing are the PC's splash.css, in the same 200 x 200 box.
 */
@Composable
fun StartupAnimation(style: StartupStyle, onDone: () -> Unit) {
    var t by remember { mutableFloatStateOf(0f) }
    val done by rememberUpdatedState(onDone)
    LaunchedEffect(style) {
        // The first frame is the whole app being built; the clock starts after it.
        withFrameNanos { }
        val start = withFrameNanos { it }
        while (t < 1f) {
            t = withFrameNanos { ((it - start) / 1_000_000f / StartupStyle.MS).coerceAtMost(1f) }
        }
        done()
    }
    val back = LocalChrome.current.surface0
    val ink = LocalChrome.current.textHi
    val accent = LocalAccent.current
    Box(
        Modifier
            .fillMaxSize()
            .graphicsLayer { alpha = 1f - OutEase.transform(step(t, 0.82f, 0.18f)) }
            .background(back)
            .pointerInput(Unit) { detectTapGestures(onPress = { done() }) },
        contentAlignment = Alignment.Center,
    ) {
        Canvas(Modifier.fillMaxSize()) {
            val side = minOf(size.width, size.height) * 0.62f
            val unit = side / 200f
            translate((size.width - side) / 2f, (size.height - side) / 2f) {
                scale(unit, unit, pivot = Offset.Zero) {
                    when (style) {
                        StartupStyle.SKY -> sky(t, ink, accent)
                        StartupStyle.MAP -> map(t, ink, accent)
                        StartupStyle.PLEIADES -> pleiades(t, ink, accent)
                        StartupStyle.OFF -> Unit
                    }
                    wordmark(t, ink)
                }
            }
        }
    }
}

/** A line drawing itself in: [progress] of its whole length. */
private fun DrawScope.draw(progress: Float, color: Color, vararg parts: Path) {
    val measures = parts.map { p -> PathMeasure().also { it.setPath(p, false) } }
    var left = measures.sumOf { it.length.toDouble() }.toFloat() * progress
    for (m in measures) {
        if (left <= 0f) return
        val piece = Path()
        m.getSegment(0f, minOf(left, m.length), piece, true)
        drawPath(piece, color, style = Stroke(width = 2.5f, cap = StrokeCap.Round))
        left -= m.length
    }
}

private fun DrawScope.stars(t: Float, ink: Color, accent: Color, stars: List<Star>) {
    for (s in stars) {
        val p = PopEase.transform(step(t, s.delay, 0.3f))
        if (p > 0f) {
            drawCircle(
                (if (s.accent) accent else ink).copy(alpha = p.coerceAtMost(1f)),
                radius = s.r * p,
                center = Offset(s.x, s.y),
            )
        }
    }
}

private fun DrawScope.sky(t: Float, ink: Color, accent: Color) {
    val up = UpEase.transform(step(t, 0f, 0.55f))
    val alpha = up.coerceIn(0f, 1f)
    translate(top = 22f * (1f - up)) {
        drawCircle(ink.copy(alpha = alpha), radius = 46f, center = Offset(100f, 80f), style = Stroke(1.5f))
        rotate(-20f, pivot = Offset(100f, 80f)) {
            drawOval(accent.copy(alpha = alpha), Offset(54f, 65f), Size(92f, 30f), style = Stroke(1f))
        }
        stars(
            t, ink.copy(alpha = alpha), accent,
            listOf(Star(82f, 62f, 3f, 0.4f), Star(122f, 74f, 2.5f, 0.5f), Star(96f, 100f, 3.5f, 0.3f)),
        )
    }
    draw(DrawEase.transform(step(t, 0f, 0.55f)), accent, path("M40 118q20 30 60 24q40 6 60-24"))
}

private fun DrawScope.map(t: Float, ink: Color, accent: Color) {
    val p = DrawEase.transform(step(t, 0f, 0.55f))
    draw(p, accent, path("M45 50l37 12 36-12 37 12v80l-37-12-36 12-37-12z"))
    draw(p, accent, path("M82 62v80"), path("M118 50v80"))
    draw(p, ink, path("M58 110q25-30 45-12t38-14"))
    stars(t, ink, accent, listOf(Star(141f, 84f, 7f, 0.3f)))
}

private fun DrawScope.pleiades(t: Float, ink: Color, accent: Color) {
    stars(
        t, ink, accent,
        listOf(
            Star(55f, 80f, 3.5f, 0.3f), Star(78f, 62f, 3f, 0.4f), Star(92f, 92f, 4f, 0.5f),
            Star(112f, 70f, 3f, 0.3f), Star(108f, 112f, 3f, 0.3f), Star(132f, 98f, 3.5f, 0.3f),
        ),
    )
    draw(
        DrawEase.transform(step(t, 0f, 0.55f)), accent,
        path("M55 80L78 62L92 92L112 70L132 98L108 112L92 92"),
    )
    stars(t, ink, accent, listOf(Star(152f, 86f, 8f, 0.3f, accent = true)))
}

private fun DrawScope.wordmark(t: Float, ink: Color) {
    val a = DrawEase.transform(step(t, 0.45f, 0.3f))
    if (a <= 0f) return
    val paint = android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply {
        color = ink.copy(alpha = a).toArgb()
        textSize = 17f
        letterSpacing = 5f / 17f
        textAlign = android.graphics.Paint.Align.CENTER
    }
    drawContext.canvas.nativeCanvas.drawText("ATLAS", 102f, 185f, paint)
}
