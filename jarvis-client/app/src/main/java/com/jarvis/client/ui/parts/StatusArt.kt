package com.jarvis.client.ui.parts

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.size
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.PathMeasure
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.clipPath
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.graphics.drawscope.scale
import androidx.compose.ui.graphics.drawscope.translate
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.vector.PathParser
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.jarvis.client.platform.AnimationClock
import com.jarvis.client.ui.theme.LocalAnimTint
import com.jarvis.client.ui.theme.LocalChrome
import com.jarvis.client.ui.theme.LocalMotion
import com.jarvis.client.ui.theme.MotionArea
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.collectLatest

/**
 * The six status pictures (the owner, 2026-12-27: "Add all of these"). The
 * PC's copy is status-art.js, with the same shapes, so the two look alike.
 * Each is a part of the Motion setting's Custom list, on by default. Held
 * still, a picture that stays on screen is a still drawing; the plane and the
 * padlock are only movement, so they are not shown at all.
 *
 * Decoration only: the words beside each say the same thing, and nothing here
 * sends, approves or changes anything.
 */

/** Plays the two one-off pictures (plane, padlock). Safe from any thread. */
object StatusMoments {
    private val flow = MutableSharedFlow<MotionArea>(extraBufferCapacity = 4)
    val events = flow

    /** Nothing happens when no screen is showing. */
    fun play(kind: MotionArea) {
        flow.tryEmit(kind)
    }
}

/** How long a one-off stays on screen. */
private const val MOMENT_MS = 1400L

private fun path(d: String): Path = PathParser().parsePathString(d).toPath()

private object Shapes {
    val glassBars = path("M6 2.5H18M6 21.5H18")
    val glassLeft = path("M7 2.5V5.5C7 9 11 10.5 11 12S7 15 7 18.5V21.5")
    val glassRight = path("M17 2.5V5.5C17 9 13 10.5 13 12S17 15 17 18.5V21.5")
    val sandTop = path("M8.4 6.5H15.6L12 10.6Z")
    val sandLow = path("M8 20.2H16L12 15.6Z")
    val grain = path("M12 11.6V19")
    val ring = path("M12 2.5A9.5 9.5 0 1 1 11.99 2.5Z")
    val tick = path("M7.2 12.4L10.6 15.8L16.9 8.8")
    val trail = path("M1.5 20.5L5 18M3 22.5L7.5 20.5")
    val plane = path("M3 10.5L21 3L14.5 21L11.2 13.8ZM11.2 13.8L21 3")
    val shackle = path("M8 13.5V7.5A4 4 0 0 1 16 7.5V11")
    val lockBody = path(
        "M6 11H18A1.5 1.5 0 0 1 19.5 12.5V20A1.5 1.5 0 0 1 18 21.5H6" +
            "A1.5 1.5 0 0 1 4.5 20V12.5A1.5 1.5 0 0 1 6 11Z",
    )
    val keyhole = path("M12 15V17.5")
    val water = path("M-9 3Q-4.5 1 0 3T9 3T18 3T27 3T36 3T45 3V30H-9Z")
    val orbClip = path("M12 3.4A8.6 8.6 0 1 1 11.99 3.4Z")
    val orb = path("M12 2.5A9.5 9.5 0 1 1 11.99 2.5Z")
    val moon = path("M13 3A9.2 9.2 0 1 0 21 15.5A7.4 7.4 0 0 1 13 3Z")
    val starA = path("M18.5 3.5L19.1 5.4L21 6L19.1 6.6L18.5 8.5L17.9 6.6L16 6L17.9 5.4Z")
    val starB = path("M21 9.5L21.4 10.6L22.5 11L21.4 11.4L21 12.5L20.6 11.4L19.5 11L20.6 10.6Z")
    val starC = path("M4.5 2L4.9 3.1L6 3.5L4.9 3.9L4.5 5L4.1 3.9L3 3.5L4.1 3.1Z")
}

private fun line(width: Float = 1.6f, effect: PathEffect? = null) =
    Stroke(width = width, cap = StrokeCap.Round, join = StrokeJoin.Round, pathEffect = effect)

/** A value going 0 to 1 over and over, or [still] when the picture is held. */
@Composable
private fun loop(moves: Boolean, ms: Int, still: Float, reverse: Boolean = false): Float {
    if (!moves) return still
    HoldFastScreen(true)
    val transition = rememberInfiniteTransition(label = "status")
    val v by transition.animateFloat(
        initialValue = 0f,
        targetValue = 1f,
        animationSpec = infiniteRepeatable(
            tween(ms, easing = LinearEasing),
            if (reverse) RepeatMode.Reverse else RepeatMode.Restart,
        ),
        label = "status",
    )
    return v
}

/** 0 to 1 once, after [delayMs]; 1 at once when held still. */
@Composable
private fun once(moves: Boolean, ms: Int, delayMs: Int = 0): Float {
    val v = remember { Animatable(if (moves) 0f else 1f) }
    LaunchedEffect(moves) {
        if (moves) v.animateTo(1f, tween(ms, delayMs)) else v.snapTo(1f)
    }
    HoldFastScreen(v.isRunning)
    return v.value
}

/**
 * One picture. [progress] is for [MotionArea.FILL] only: how full, 0 to 1, or
 * null when the amount is not known.
 */
@Composable
fun StatusArt(
    kind: MotionArea,
    modifier: Modifier = Modifier,
    size: Dp = 16.dp,
    colour: Color? = null,
    progress: Float? = null,
) {
    val motion = LocalMotion.current
    val moves = !motion.reduced && kind !in motion.held
    val pace = motion.loopPace
    val tone = colour ?: when (kind) {
        MotionArea.CHECKMARK, MotionArea.PADLOCK -> LocalChrome.current.okMark
        else -> LocalAnimTint.current
    }
    val canvas = modifier.size(size)
    when (kind) {
        MotionArea.HOURGLASS -> {
            val t = loop(moves, (3600 * pace).toInt(), still = -1f)
            val fall = loop(moves, (600 * pace).toInt(), still = 0f)
            Canvas(canvas) {
                units {
                    val top = if (t < 0f) 0.75f else (1f - t / 0.8f).coerceAtLeast(0f)
                    val low = if (t < 0f) 0.6f else (t / 0.8f).coerceAtMost(1f)
                    val turn = if (t > 0.82f) (t - 0.82f) / 0.18f * 180f else 0f
                    rotate(turn, Offset(12f, 12f)) {
                        drawPath(Shapes.glassBars, tone, style = line())
                        drawPath(Shapes.glassLeft, tone, style = line())
                        drawPath(Shapes.glassRight, tone, style = line())
                        scale(top, top, Offset(12f, 10.6f)) { drawPath(Shapes.sandTop, tone) }
                        scale(low, low, Offset(12f, 20.2f)) { drawPath(Shapes.sandLow, tone) }
                        if (moves) {
                            val dash = PathEffect.dashPathEffect(floatArrayOf(0.7f, 1.2f), -fall * 3.8f)
                            drawPath(Shapes.grain, tone, style = line(1.1f, dash))
                        }
                    }
                }
            }
        }
        MotionArea.CHECKMARK -> {
            val ring = once(moves, 450)
            val tick = once(moves, 400, 250)
            Canvas(canvas) {
                units {
                    drawPath(partOf(Shapes.ring, ring), tone.copy(alpha = 0.35f), style = line())
                    drawPath(partOf(Shapes.tick, tick), tone, style = line(2.2f))
                }
            }
        }
        MotionArea.PLANE -> Canvas(canvas) {
            units {
                drawPath(Shapes.trail, tone.copy(alpha = 0.45f), style = line())
                drawPath(Shapes.plane, tone, style = line())
            }
        }
        MotionArea.FILL -> {
            val rising = loop(moves && progress == null, (2400 * pace).toInt(), still = 0.5f, reverse = true)
            val wave = loop(moves, (1600 * pace).toInt(), still = 0f)
            val level = progress?.coerceIn(0f, 1f) ?: rising
            Canvas(canvas) {
                units {
                    clipPath(Shapes.orbClip) {
                        translate(-18f * wave, 19f - level * 19.5f) {
                            drawPath(Shapes.water, tone.copy(alpha = 0.55f))
                        }
                    }
                    drawPath(Shapes.orb, tone, style = line())
                }
            }
        }
        MotionArea.PADLOCK -> {
            val open = once(moves, 550, 350)
            Canvas(canvas) {
                units {
                    // The left leg is 2.5 longer than it looks: hidden while
                    // shut, showing as the shackle lifts the right leg free.
                    translate(0f, -2.5f * open) {
                        drawPath(partOf(Shapes.shackle, 1f, from = 0.113f * (1f - open)), tone, style = line())
                    }
                    drawPath(Shapes.lockBody, tone, style = line())
                    drawPath(Shapes.keyhole, tone, style = line())
                }
            }
        }
        MotionArea.MOON -> {
            val t = loop(moves, (5000 * pace).toInt(), still = 0f)
            Canvas(canvas) {
                units {
                    drawPath(Shapes.moon, tone, style = line())
                    listOf(Shapes.starA, Shapes.starB, Shapes.starC).forEachIndexed { i, star ->
                        // 0 at home, 1 furthest out; the three are a third apart.
                        val out = if (moves) {
                            0.5f - 0.5f * kotlin.math.cos(((t + i / 3f) % 1f) * 2f * kotlin.math.PI).toFloat()
                        } else {
                            0f
                        }
                        translate(-1.4f * out, 1.1f * out) {
                            drawPath(star, tone.copy(alpha = 0.85f - 0.55f * out))
                        }
                    }
                }
            }
        }
        // The other areas are not pictures.
        else -> Unit
    }
}

/** Draws in the shapes' own 24 by 24 units. */
private fun DrawScope.units(draw: DrawScope.() -> Unit) {
    scale(size.minDimension / 24f, size.minDimension / 24f, Offset.Zero, draw)
}

/** The path from [from] to [fraction] of its length, for a line that draws itself. */
private fun partOf(path: Path, fraction: Float, from: Float = 0f): Path {
    if (fraction >= 1f && from <= 0f) return path
    val measure = PathMeasure()
    measure.setPath(path, false)
    val part = Path()
    measure.getSegment(measure.length * from.coerceAtLeast(0f), measure.length * fraction, part, true)
    return part
}

/**
 * Sits over the whole app and plays a one-off when [StatusMoments] says so.
 * It takes no touches, and shows nothing while that picture is held still.
 */
@Composable
fun StatusMomentHost() {
    val motion = LocalMotion.current
    var showing by remember { mutableStateOf<MotionArea?>(null) }
    LaunchedEffect(motion) {
        showing = null
        StatusMoments.events.collectLatest { kind ->
            if (motion.reduced || kind in motion.held) return@collectLatest
            showing = null
            delay(16)
            showing = kind
            delay(AnimationClock.stretched(MOMENT_MS))
            showing = null
        }
    }
    val kind = showing ?: return
    // Low on the screen, clear of the face (the owner, 2026-12-30).
    Box(
        Modifier.fillMaxSize().navigationBarsPadding().padding(bottom = 24.dp),
        contentAlignment = Alignment.BottomCenter,
    ) {
        if (kind == MotionArea.PLANE) {
            val t = once(true, 1300)
            // In from below left, a short pause, then away up to the right.
            val x = if (t < 0.25f) -28f * (1f - t / 0.25f) else if (t < 0.45f) 0f else (t - 0.45f) / 0.55f * 120f
            val y = if (t < 0.25f) 20f * (1f - t / 0.25f) else if (t < 0.45f) 0f else -(t - 0.45f) / 0.55f * 88f
            val alpha = if (t < 0.25f) t / 0.25f else if (t < 0.45f) 1f else 1f - (t - 0.45f) / 0.55f
            StatusArt(
                kind,
                Modifier.graphicsLayer {
                    translationX = x.dp.toPx()
                    translationY = y.dp.toPx()
                    this.alpha = alpha.coerceIn(0f, 1f)
                },
                size = 56.dp,
            )
        } else {
            StatusArt(kind, size = 56.dp)
        }
    }
}
