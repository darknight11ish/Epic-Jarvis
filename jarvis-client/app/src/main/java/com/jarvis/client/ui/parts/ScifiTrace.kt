package com.jarvis.client.ui.parts

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.tween
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.composed
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.RoundRect
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathMeasure
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.unit.dp
import com.jarvis.client.ui.theme.LocalAnimTint
import com.jarvis.client.ui.theme.LocalMotion

/**
 * Sci-fi's one line, round exactly the panel this is put on, when [key]
 * changes (a tab's content). Never round a whole screen, and never on a panel
 * that holds an Atlas face (the owner, 2026-12-30).
 */
internal fun Modifier.scifiTrace(key: Any): Modifier = composed {
    val motion = LocalMotion.current
    val tint = LocalAnimTint.current
    val edge = remember { Animatable(2f) }
    var shown by remember { mutableStateOf(key) }
    LaunchedEffect(key, motion.edgeLine) {
        val changed = shown != key
        shown = key
        if (!changed || !motion.edgeLine) {
            edge.snapTo(2f)
            return@LaunchedEffect
        }
        edge.snapTo(0f)
        // 0 to 1 draws the line, 1 to 2 fades it away.
        edge.animateTo(1f, tween(300, easing = motion.ease))
        edge.animateTo(2f, tween(200))
    }
    drawWithContent {
        drawContent()
        val t = edge.value
        if (t > 0f && t < 2f) {
            val inset = 1.dp.toPx()
            val corner = 14.dp.toPx()
            val path = Path().apply {
                addRoundRect(
                    RoundRect(inset, inset, size.width - inset, size.height - inset, CornerRadius(corner)),
                )
            }
            val measure = PathMeasure().apply { setPath(path, false) }
            val part = Path()
            measure.getSegment(0f, measure.length * t.coerceAtMost(1f), part, true)
            drawPath(part, tint.copy(alpha = (2f - t).coerceIn(0f, 1f)), style = Stroke(2.dp.toPx()))
        }
    }
}
