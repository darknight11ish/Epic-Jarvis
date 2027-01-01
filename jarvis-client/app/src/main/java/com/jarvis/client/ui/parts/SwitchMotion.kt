package com.jarvis.client.ui.parts

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.tween
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.clipRect
import androidx.compose.ui.unit.dp
import androidx.compose.runtime.mutableIntStateOf
import com.jarvis.client.ui.theme.LocalAnimTint
import com.jarvis.client.ui.theme.LocalMotion
import com.jarvis.client.ui.theme.LocalSwitchStyle
import com.jarvis.client.ui.theme.SwitchEffect
import com.jarvis.client.ui.theme.switchEffect
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.sin

/*
 * The movement of a switch (SwitchStyle.kt says which switch does what).
 * Plain drawing and no shaders, so there is no AGSL size limit to mind.
 *
 * Everything here follows the position the caller says is TRUE: it plays when
 * `checked` changes, never on the tap itself. So a switch that raises an
 * approval card charges up only once the card is approved, and a denied card
 * plays nothing. A switch drawn for the first time (the screen just opened)
 * plays nothing either.
 */

private const val CHARGE_MS = 900
private const val DROP_MS = 460

/** The plain slide, a touch slower than Material's (the owner, 2026-12-28). */
private const val PLAIN_MS = 280

/**
 * How many switches are charging at once. More than one is one change to a
 * group, so none of them throws sparks (the owner, 2026-12-30: never every box
 * lit at once).
 */
private object Charging {
    var now by mutableIntStateOf(0)
}

/** One switch's movement: how far through it is, and which kind it is. */
class SwitchMove {
    internal val progress = Animatable(1f)
    internal var effect by mutableStateOf(SwitchEffect.PLAIN)

    /** The on/off value the movement above was started for. */
    internal var seen by mutableStateOf<Boolean?>(null)
}

/** Watches [checked] and plays the movement the owner's setting asks for. */
@Composable
fun rememberSwitchMove(checked: Boolean, big: Boolean): SwitchMove {
    val move = remember { SwitchMove() }
    val style = LocalSwitchStyle.current
    val still = LocalMotion.current.switchesStill
    val last = remember { booleanArrayOf(checked) }
    HoldFastScreen(move.progress.isRunning)
    LaunchedEffect(checked) {
        if (last[0] == checked) {
            move.seen = checked
            return@LaunchedEffect
        }
        last[0] = checked
        val effect = switchEffect(style, big, checked, still)
        move.effect = effect
        if (effect == SwitchEffect.CHARGE || effect == SwitchEffect.DROP) {
            move.progress.snapTo(0f)
            move.seen = checked
            if (effect == SwitchEffect.CHARGE) Charging.now++
            try {
                move.progress.animateTo(
                    1f,
                    tween(if (effect == SwitchEffect.CHARGE) CHARGE_MS else DROP_MS, easing = LinearEasing),
                )
            } finally {
                if (effect == SwitchEffect.CHARGE) Charging.now--
            }
        } else if (effect == SwitchEffect.PLAIN) {
            move.progress.snapTo(0f)
            move.seen = checked
            move.progress.animateTo(1f, tween(PLAIN_MS, easing = FastOutSlowInEasing))
        } else {
            move.progress.snapTo(1f)
            move.seen = checked
        }
    }
    return move
}

/** A straight line from [from] to [to] as [t] goes from [a] to [b]. */
private fun span(t: Float, a: Float, b: Float, from: Float, to: Float): Float =
    from + (to - from) * ((t - a) / (b - a)).coerceIn(0f, 1f)

/**
 * Where the knob is (0 off, 1 on) and how it is stretched, while a movement is
 * playing. Null when nothing is playing: draw it where the switch says.
 */
internal fun knobShape(effect: SwitchEffect, t: Float, on: Boolean): Triple<Float, Float, Float>? {
    if (t >= 1f) return null
    return when (effect) {
        // Wind back and squash, snap past the end, settle.
        SwitchEffect.CHARGE -> when {
            t < 0.3f -> Triple(span(t, 0f, 0.3f, 0f, -0.08f), span(t, 0f, 0.3f, 1f, 0.72f), 1f)
            t < 0.45f -> Triple(span(t, 0.3f, 0.45f, -0.08f, 1.12f), 1.3f, 0.85f)
            t < 0.6f -> Triple(span(t, 0.45f, 0.6f, 1.12f, 0.94f), 0.95f, 1.05f)
            else -> Triple(span(t, 0.6f, 0.72f, 0.94f, 1f), 1f, 1f)
        }
        // Stretch on the way, squish on arrival. Both directions.
        SwitchEffect.DROP -> {
            val (at, wide, tall) = when {
                t < 0.4f -> Triple(span(t, 0f, 0.4f, 0f, 0.3f), span(t, 0f, 0.4f, 1f, 1.6f), span(t, 0f, 0.4f, 1f, 0.7f))
                t < 0.68f -> Triple(span(t, 0.4f, 0.68f, 0.3f, 1.08f), span(t, 0.4f, 0.68f, 1.6f, 0.78f), span(t, 0.4f, 0.68f, 0.7f, 1.18f))
                t < 0.84f -> Triple(span(t, 0.68f, 0.84f, 1.08f, 0.95f), span(t, 0.68f, 0.84f, 0.78f, 1.12f), span(t, 0.68f, 0.84f, 1.18f, 0.9f))
                else -> Triple(span(t, 0.84f, 1f, 0.95f, 1f), span(t, 0.84f, 1f, 1.12f, 1f), span(t, 0.84f, 1f, 0.9f, 1f))
            }
            Triple(if (on) at else 1f - at, wide, tall)
        }
        SwitchEffect.PLAIN -> Triple(if (on) t else 1f - t, 1f, 1f)
        else -> null
    }
}

/** The ring and the sparks around the switch, drawn over it while it charges. */
internal fun Modifier.chargeSparks(move: SwitchMove, color: Color): Modifier = drawWithContent {
    drawContent()
    sparks(move, color, center)
}

private fun DrawScope.sparks(move: SwitchMove, color: Color, at: Offset) {
    val t = move.progress.value
    if (move.effect != SwitchEffect.CHARGE || t >= 1f || t < 0.4f || Charging.now > 1) return
    val p = span(t, 0.4f, 1f, 0f, 1f)
    val fade = 1f - p
    drawCircle(
        color = color.copy(alpha = fade * 0.9f),
        radius = 6.dp.toPx() + 26.dp.toPx() * p,
        center = at,
        style = Stroke(width = 2.dp.toPx()),
    )
    val near = 16.dp.toPx() + 22.dp.toPx() * p
    val length = 7.dp.toPx() * fade + 2.dp.toPx()
    for (n in 0 until 8) {
        val a = (n * PI / 4).toFloat()
        val dir = Offset(cos(a), sin(a))
        drawLine(
            color = color.copy(alpha = fade),
            start = at + dir * near,
            end = at + dir * (near + length),
            strokeWidth = 2.dp.toPx(),
            cap = StrokeCap.Round,
        )
    }
}

/** The short sweep of colour across the whole row while its switch charges. */
@Composable
fun Modifier.chargeSweep(move: SwitchMove): Modifier {
    val color = LocalAnimTint.current
    return drawWithContent {
        drawContent()
        val t = move.progress.value
        if (move.effect == SwitchEffect.CHARGE && t > 0.3f && t < 1f && Charging.now <= 1) {
            val p = span(t, 0.3f, 1f, 0f, 1f)
            val band = size.width * 0.35f
            // Right to left, away from the switch.
            val middle = size.width + band - (size.width + band * 2) * p
            clipRect {
                drawRect(
                    Brush.horizontalGradient(
                        listOf(Color.Transparent, color.copy(alpha = 0.22f), Color.Transparent),
                        startX = middle - band,
                        endX = middle + band,
                    ),
                )
            }
        }
    }
}
