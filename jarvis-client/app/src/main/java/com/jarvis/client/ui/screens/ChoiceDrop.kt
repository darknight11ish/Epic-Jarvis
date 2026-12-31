package com.jarvis.client.ui.screens

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.spring
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.layout.boundsInParent
import androidx.compose.ui.layout.onGloballyPositioned
import com.jarvis.client.ui.theme.LocalAccent
import com.jarvis.client.ui.theme.LocalChrome
import com.jarvis.client.ui.theme.LocalLiquid

/**
 * Liquid Glass's drop in a row of choices: the chosen mark flows from the old
 * choice to the new one, stretching on the way. Only the row being changed
 * moves. Null in every other theme.
 */
internal class ChoiceDrop(
    val ground: Modifier,
    val place: (Int) -> Modifier,
    val covers: (Int) -> Boolean,
)

@Composable
internal fun rememberChoiceDrop(selected: Int, enabled: Boolean): ChoiceDrop? {
    val glass = LocalLiquid.current
    val chrome = LocalChrome.current
    val accent = LocalAccent.current
    val bounds = remember { mutableStateMapOf<Int, Rect>() }
    // Where the drop is, in chip numbers: 1.5 is halfway from chip 1 to chip 2.
    val at = remember { Animatable(selected.coerceAtLeast(0).toFloat()) }
    LaunchedEffect(selected, glass.still, glass.slow) {
        if (selected < 0) return@LaunchedEffect
        if (glass.still || !glass.bend) {
            at.snapTo(selected.toFloat())
        } else {
            // A soft spring, about half the speed of Atlas's other movements.
            at.animateTo(
                selected.toFloat(),
                spring(dampingRatio = 0.76f, stiffness = 40f / (glass.slow * glass.slow)),
            )
        }
    }
    if (!glass.bend) return null

    fun now(): Rect? {
        if (selected < 0 || bounds.isEmpty()) return null
        val last = bounds.keys.max()
        val t = at.value.coerceIn(0f, last.toFloat())
        val a = bounds[t.toInt()] ?: return null
        val b = bounds[(t.toInt() + 1).coerceAtMost(last)] ?: a
        val f = t - t.toInt()
        val left = a.left + (b.left - a.left) * f
        val width = a.width + (b.width - a.width) * f
        // Longer and flatter while it is between two choices.
        val stretch = minOf(1f, kotlin.math.abs(at.velocity) / 3f)
        val wide = width * (1f + 0.3f * stretch)
        val tall = a.height * (1f - 0.16f * stretch)
        return Rect(
            Offset(left - (wide - width) / 2f, a.top + (a.height - tall) / 2f),
            Size(wide, tall),
        )
    }

    return ChoiceDrop(
        ground = Modifier.drawBehind {
            for (rect in bounds.values) {
                drawRoundRect(chrome.surface2, rect.topLeft, rect.size, CornerRadius(rect.height / 2f))
            }
            val drop = now() ?: return@drawBehind
            val round = CornerRadius(drop.height / 2f)
            drawRoundRect(if (enabled) accent else chrome.hairline, drop.topLeft, drop.size, round)
        },
        place = { index -> Modifier.onGloballyPositioned { bounds[index] = it.boundsInParent() } },
        covers = { index ->
            val rect = bounds[index]
            val drop = now()
            enabled && rect != null && drop != null &&
                rect.center.x >= drop.left && rect.center.x <= drop.right
        },
    )
}
