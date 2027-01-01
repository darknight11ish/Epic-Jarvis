package com.jarvis.client.ui

import android.app.Activity
import android.content.Context
import android.graphics.Bitmap
import android.graphics.BlurMaskFilter
import android.graphics.ColorMatrixColorFilter
import android.graphics.ImageDecoder
import android.graphics.LinearGradient
import android.graphics.Paint
import android.graphics.PorterDuff
import android.graphics.PorterDuffXfermode
import android.graphics.RectF
import android.graphics.Shader
import androidx.compose.animation.core.CubicBezierEasing
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.mutableStateOf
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
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.unit.dp
import com.jarvis.client.R
import com.jarvis.client.platform.DisplayRate
import com.jarvis.client.ui.theme.LocalAccent
import com.jarvis.client.ui.theme.LocalChrome
import com.jarvis.client.ui.theme.RibbonFrame
import com.jarvis.client.ui.theme.StartupColour
import com.jarvis.client.ui.theme.StartupStyle
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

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
 * The app underneath is already being built and connecting. Until [ready], the
 * finished picture holds still, for at most [StartupStyle.GIVE_UP_MS]; then
 * the app shows with its normal offline state. The shapes and timing are the
 * PC's splash.css and splash.js.
 *
 * Time comes from the frame clock, so it lasts as long at 60, 90 or 120 Hz.
 * While it shows, the screen's highest rate is asked for (unless the owner
 * picked a rate, which then holds, or the battery saver or heat say no), and
 * given back when it ends.
 */
@Composable
fun StartupAnimation(
    style: StartupStyle,
    speed: Float,
    colour: StartupColour,
    ready: Boolean,
    onDone: () -> Unit,
) {
    var t by remember { mutableFloatStateOf(0f) }
    val done by rememberUpdatedState(onDone)
    val isReady by rememberUpdatedState(ready)
    val context = LocalContext.current
    val view = LocalView.current
    val ms = StartupStyle.durationMs(speed)
    // This start's colour, picked once and remembered for next time.
    val turn = remember {
        if (colour != StartupColour.CHANGE) {
            null
        } else {
            val kept = context.getSharedPreferences("startup", Context.MODE_PRIVATE)
            StartupColour.next(kept.getInt("colour", -1)).also { kept.edit().putInt("colour", it).apply() }
        }
    }
    DisposableEffect(Unit) {
        val activity = context as? Activity
        val fast = activity != null && !DisplayRate.constrained(context)
        if (fast) DisplayRate.setHigh(activity!!, view, true)
        onDispose { if (fast) DisplayRate.setHigh(activity!!, view, false) }
    }
    var art by remember { mutableStateOf<RibbonArt?>(null) }
    val side = minOf(LocalConfiguration.current.screenWidthDp, LocalConfiguration.current.screenHeightDp)
    val px = (side * 0.62f * LocalDensity.current.density).toInt().coerceIn(64, RIBBON_PX)
    LaunchedEffect(style) {
        if (style == StartupStyle.RIBBON) {
            art = withContext(Dispatchers.Default) { RibbonArt.load(context, px) }
        }
        // The first frame is the whole app being built; the clock starts after it.
        withFrameNanos { }
        val start = withFrameNanos { it }
        var last = start
        while (t < 1f) {
            val now = withFrameNanos { it }
            val go = isReady || (now - start) / 1_000_000 >= StartupStyle.GIVE_UP_MS
            t = StartupStyle.advance(t, (now - last) / 1_000_000f, ms, go)
            last = now
        }
        done()
    }
    val chrome = LocalChrome.current
    val back = chrome.surface0
    val ink = chrome.textHi
    val accent = if (turn == null) {
        LocalAccent.current
    } else {
        // The PC's order: accent, amber, green, violet, rose.
        listOf(LocalAccent.current, chrome.warnInk, chrome.okInk, Violet, chrome.badInk)[turn]
    }
    Box(
        Modifier
            .fillMaxSize()
            .graphicsLayer { alpha = 1f - OutEase.transform(step(t, 0.88f, 0.12f)) }
            .background(back)
            .pointerInput(Unit) { detectTapGestures(onPress = { done() }) },
        contentAlignment = Alignment.Center,
    ) {
        val icon = remember { RibbonPaints() }
        Canvas(Modifier.fillMaxSize()) {
            val box = minOf(size.width, size.height) * 0.62f
            val left = (size.width - box) / 2f
            val top = (size.height - box) / 2f
            if (style == StartupStyle.RIBBON) {
                val loaded = art ?: return@Canvas
                val glow = if (chrome.dark) Violet.copy(alpha = 0.45f) else Color.Black.copy(alpha = 0.22f)
                ribbon(icon, loaded, RibbonFrame.at(t), RectF(left, top, left + box, top + box),
                    StartupColour.HUES[turn ?: 0], glow, if (chrome.dark) 0f else 8.dp.toPx(), ink)
                return@Canvas
            }
            val unit = box / 200f
            translate(left, top) {
                scale(unit, unit, pivot = Offset.Zero) {
                    when (style) {
                        StartupStyle.SKY -> sky(t, ink, accent)
                        StartupStyle.MAP -> map(t, ink, accent)
                        StartupStyle.PLEIADES -> pleiades(t, ink, accent)
                        StartupStyle.RIBBON, StartupStyle.OFF -> Unit
                    }
                    wordmark(t, ink)
                }
            }
        }
    }
}

/** The PC's `--info`, one of the five start-up colours. */
private val Violet = Color(0xFFB98BFF)

/** The width of the icon art. */
private const val RIBBON_PX = 1241

/** The icon's pieces, scaled to the screen, each with its soft glow. */
private class RibbonArt(val right: Piece, val left: Piece, val bar: Piece) {
    class Piece(val image: Bitmap, val glow: Bitmap, val glowAt: IntArray)

    companion object {
        fun load(context: Context, px: Int): RibbonArt {
            fun piece(id: Int): Piece {
                // Software, so its outline can be read to make the glow.
                val image = ImageDecoder.decodeBitmap(ImageDecoder.createSource(context.resources, id)) { d, _, _ ->
                    d.setTargetSize(px, px)
                    d.allocator = ImageDecoder.ALLOCATOR_SOFTWARE
                }
                val blur = Paint().apply { maskFilter = BlurMaskFilter(px * 0.03f, BlurMaskFilter.Blur.NORMAL) }
                val at = IntArray(2)
                return Piece(image, image.extractAlpha(blur, at), at)
            }
            return RibbonArt(
                piece(R.drawable.startup_right), piece(R.drawable.startup_left),
                piece(R.drawable.startup_bar),
            )
        }
    }
}

private class RibbonPaints {
    val image = Paint(Paint.FILTER_BITMAP_FLAG or Paint.ANTI_ALIAS_FLAG)
    val glow = Paint(Paint.FILTER_BITMAP_FLAG)
    val cut = Paint().apply { xfermode = PorterDuffXfermode(PorterDuff.Mode.DST_IN) }
    val word = Paint(Paint.ANTI_ALIAS_FLAG)
}

/** CSS `hue-rotate(deg)` as a colour matrix. */
private fun hue(deg: Float): ColorMatrixColorFilter {
    val c = kotlin.math.cos(Math.toRadians(deg.toDouble())).toFloat()
    val s = kotlin.math.sin(Math.toRadians(deg.toDouble())).toFloat()
    return ColorMatrixColorFilter(
        floatArrayOf(
            0.213f + c * 0.787f - s * 0.213f, 0.715f - c * 0.715f - s * 0.715f, 0.072f - c * 0.072f + s * 0.928f, 0f, 0f,
            0.213f - c * 0.213f + s * 0.143f, 0.715f + c * 0.285f + s * 0.140f, 0.072f - c * 0.072f - s * 0.283f, 0f, 0f,
            0.213f - c * 0.213f - s * 0.787f, 0.715f - c * 0.715f + s * 0.715f, 0.072f + c * 0.928f + s * 0.072f, 0f, 0f,
            0f, 0f, 0f, 1f, 0f,
        ),
    )
}

/**
 * The Atlas icon at one moment: the right leg, the left stroke and the
 * crossbar wipe in with soft edges; together they are the finished icon.
 * Drawn by the graphics card (the phone's render thread).
 */
private fun DrawScope.ribbon(
    paints: RibbonPaints, art: RibbonArt, frame: RibbonFrame, box: RectF,
    turn: Float, glow: Color, drop: Float, ink: Color,
) {
    val canvas = drawContext.canvas.nativeCanvas
    val room = RectF(box).apply { inset(-box.width() * 0.12f, -box.width() * 0.12f) }
    paints.image.colorFilter = if (turn == 0f) null else hue(turn)
    paints.glow.color = glow.toArgb()

    fun one(piece: RibbonArt.Piece) {
        val unit = box.width() / piece.image.width
        val gx = box.left + piece.glowAt[0] * unit
        val gy = box.top + piece.glowAt[1] * unit + drop
        canvas.drawBitmap(
            piece.glow, null,
            RectF(gx, gy, gx + piece.glow.width * unit, gy + piece.glow.height * unit), paints.glow,
        )
        canvas.drawBitmap(piece.image, null, box, paints.image)
    }

    /** One piece wiped in as far as [p], along the CSS gradient angle [deg]. */
    fun wipe(piece: RibbonArt.Piece, p: Float, deg: Double) {
        if (p <= 0f) return
        val dx = kotlin.math.sin(Math.toRadians(deg)).toFloat()
        val dy = -kotlin.math.cos(Math.toRadians(deg)).toFloat()
        val half = box.width() * (kotlin.math.abs(dx) + kotlin.math.abs(dy)) / 2f
        val solid = (p - 0.12f).coerceIn(0f, 1f)
        paints.cut.shader = LinearGradient(
            box.centerX() - dx * half, box.centerY() - dy * half,
            box.centerX() + dx * half, box.centerY() + dy * half,
            intArrayOf(android.graphics.Color.BLACK, android.graphics.Color.TRANSPARENT),
            floatArrayOf(solid, p.coerceAtMost(1f)), Shader.TileMode.CLAMP,
        )
        val saved = canvas.saveLayer(room, null)
        one(piece)
        canvas.drawRect(room, paints.cut)
        canvas.restoreToCount(saved)
    }

    val whole = canvas.save()
    canvas.scale(frame.scale, frame.scale, box.centerX(), box.centerY())
    // The pieces stay to the end. A second, finished icon used to fade in over
    // them, which doubled the glow for a moment: a pulse after the A had formed.
    wipe(art.right, frame.right, 160.0)
    wipe(art.left, frame.left, 20.0)
    wipe(art.bar, frame.bar, 90.0)
    canvas.restoreToCount(whole)

    if (frame.word > 0f) {
        val unit = box.width() / 200f
        paints.word.apply {
            color = ink.copy(alpha = frame.word).toArgb()
            textSize = 15f * unit
            letterSpacing = 5f / 15f
            textAlign = Paint.Align.CENTER
        }
        canvas.drawText("ATLAS", box.centerX(), box.bottom + 26f * unit, paints.word)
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
