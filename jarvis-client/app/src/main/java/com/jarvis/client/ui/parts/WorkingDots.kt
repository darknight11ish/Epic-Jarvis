package com.jarvis.client.ui.parts

import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.size
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.unit.dp
import com.jarvis.client.ui.theme.LocalMotion

/**
 * Three turning dots while an answer is on its way (the owner, 2026-12-25),
 * the desktop's `.pulse`. Held still when motion is off.
 */
@Composable
fun WorkingDots(colour: Color, modifier: Modifier = Modifier) {
    HoldFastScreen(!LocalMotion.current.reduced)
    val turn = if (LocalMotion.current.reduced) {
        0f
    } else {
        val spin = rememberInfiniteTransition(label = "working")
        val degrees by spin.animateFloat(
            initialValue = 0f,
            targetValue = 360f,
            animationSpec = infiniteRepeatable(tween(1200, easing = LinearEasing)),
            label = "turn",
        )
        degrees
    }
    Canvas(modifier.size(14.dp)) {
        val dot = 2.dp.toPx()
        rotate(turn) {
            drawCircle(colour, dot, Offset(size.width * 0.5f, size.height * 0.18f))
            drawCircle(colour, dot, Offset(size.width * 0.22f, size.height * 0.68f))
            drawCircle(colour, dot, Offset(size.width * 0.78f, size.height * 0.68f))
        }
    }
}
