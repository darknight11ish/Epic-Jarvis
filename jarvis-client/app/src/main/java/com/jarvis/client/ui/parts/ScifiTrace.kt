package com.jarvis.client.ui.parts

import androidx.compose.ui.platform.LocalDensity
import androidx.compose.foundation.layout.ime
import androidx.compose.foundation.layout.WindowInsets
import android.os.SystemClock
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.tween
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.composed
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.RoundRect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathMeasure
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.PointerEventType
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.boundsInRoot
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.toSize
import com.jarvis.client.ui.theme.LocalAnimTint
import com.jarvis.client.ui.theme.LocalMotion
import kotlinx.coroutines.delay

/**
 * Which group, if any, gets Sci-fi's one line (the owner, 2026-12-30: one per
 * group, never each box, never the whole screen, never round the face).
 */
internal object TraceGate {
    /** A group that changed: where it is, and whether it may draw unasked. */
    class Ask(val bounds: Rect, val always: Boolean)

    private const val ACTED_MS = 1500L
    private const val TOGETHER_MS = 100L

    var screen: Size = Size.Zero
    private var touch: Offset? = null
    private var touchedAt = 0L
    private var batch = mutableListOf<Ask>()
    private var batchAt = 0L
    val faces = mutableMapOf<Any, Rect>()

    fun touched(at: Offset) {
        touch = at
        touchedAt = SystemClock.uptimeMillis()
    }

    /** Where the owner last acted, if just now. */
    fun acted(): Offset? = touch.takeIf { SystemClock.uptimeMillis() - touchedAt < ACTED_MS }

    fun offer(ask: Ask) {
        val now = SystemClock.uptimeMillis()
        if (now - batchAt > TOGETHER_MS) batch = mutableListOf()
        batchAt = now
        batch.add(ask)
    }

    fun wins(ask: Ask): Boolean {
        val open = batch.filter { allowed(it.bounds, screen, faces.values) }
        return open.getOrNull(pick(open.map { it.bounds to it.always }, acted())) === ask
    }

    /** Never the whole screen, never a face or anything holding one. */
    fun allowed(box: Rect, screen: Size, faces: Collection<Rect>): Boolean =
        box.width > 8f && box.height > 8f &&
            !(box.width >= screen.width * 0.95f && box.height >= screen.height * 0.95f) &&
            faces.none { it.width > 0f && it.height > 0f && box.overlaps(it) }

    /**
     * The index that gets the line, or -1. The group the owner acted on wins
     * (the smallest, if he is inside several). Otherwise only a group that is
     * alone: several changing at once on their own get no line, to stay calm.
     */
    fun pick(groups: List<Pair<Rect, Boolean>>, acted: Offset?): Int {
        if (acted != null) {
            val mine = groups.indices.filter { groups[it].first.contains(acted) }
            if (mine.isNotEmpty()) return mine.minBy { groups[it].first.width * groups[it].first.height }
        }
        val open = groups.indices.filter { acted != null || groups[it].second }
        return open.singleOrNull() ?: -1
    }
}

/** Put once round the whole app: notes where the owner taps, without taking the tap. */
internal fun Modifier.traceTouches(): Modifier = this
    .onGloballyPositioned { TraceGate.screen = it.size.toSize() }
    .pointerInput(Unit) {
        awaitPointerEventScope {
            while (true) {
                val event = awaitPointerEvent(PointerEventPass.Initial)
                if (event.type == PointerEventType.Press) {
                    event.changes.firstOrNull()?.let { TraceGate.touched(it.position) }
                }
            }
        }
    }

/** Put on a face: no line is ever drawn on, over or round it. */
internal fun Modifier.marksFace(): Modifier = composed {
    val key = remember { Any() }
    DisposableEffect(key) { onDispose { TraceGate.faces.remove(key) } }
    onGloballyPositioned { TraceGate.faces[key] = it.boundsInRoot() }
}

/**
 * Sci-fi's one line, round exactly the group this is put on, when [key]
 * changes.
 *
 * @param onArrival also when the group first appears (coming back to a screen).
 * @param onlyActed only when the owner acted inside the group.
 */
internal fun Modifier.scifiTrace(
    key: Any,
    onArrival: Boolean = false,
    onlyActed: Boolean = false,
): Modifier = composed {
    val motion = LocalMotion.current
    val tint = LocalAnimTint.current
    val edge = remember { Animatable(2f) }
    HoldFastScreen(edge.isRunning)
    var shown by remember { mutableStateOf<Any?>(if (onArrival) null else key) }
    val bounds = remember { arrayOf(Rect.Zero) }
    // Typing is not acting on a group: with the keyboard up, a section that
    // grows as words go in gets no line.
    val typing = WindowInsets.ime.getBottom(LocalDensity.current) > 0
    LaunchedEffect(key, motion.edgeLine) {
        val changed = shown != key
        shown = key
        edge.snapTo(2f)
        if (!changed || !motion.edgeLine || (onlyActed && typing)) return@LaunchedEffect
        // Wait until it has settled and every group that changed has asked.
        delay(SETTLE_MS)
        val acted = TraceGate.acted()
        if (onlyActed && (acted == null || !bounds[0].contains(acted))) return@LaunchedEffect
        val ask = TraceGate.Ask(bounds[0], always = !onlyActed)
        TraceGate.offer(ask)
        delay(GATHER_MS)
        if (!TraceGate.wins(ask)) return@LaunchedEffect
        edge.snapTo(0f)
        // 0 to 1 draws the line, 1 to 2 fades it away.
        edge.animateTo(1f, tween(300, easing = motion.ease))
        edge.animateTo(2f, tween(200))
    }
    onGloballyPositioned { bounds[0] = it.boundsInRoot() }.drawWithContent {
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

private const val SETTLE_MS = 180L
private const val GATHER_MS = 60L
