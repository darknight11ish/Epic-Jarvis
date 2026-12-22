package com.jarvis.client.widget

import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.LinkState
import com.jarvis.client.data.Security
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.update

/*
 * WHY THIS EXISTS (field test, 2026-12-20). Glance keeps a widget's drawing
 * session alive for a while after a draw, and while it is alive `updateAll()`
 * only recomposes what `provideContent` holds - it does NOT run `provideGlance`
 * again. Every widget here used to read its state once, outside
 * `provideContent`, so a change that arrived soon after a draw was lost: the
 * approvals widget said "Not checked yet" on a connected phone, and the others
 * stayed on "Reconnecting" or "Not up to date". So: everything a widget draws
 * from is read INSIDE the composition, as state.
 */

/** Bumped when something a widget READS from the PC changes (a tick, an event). */
object WidgetRedraw {
    private val count = MutableStateFlow(0)
    val tick: StateFlow<Int> = count
    fun bump() = count.update { it + 1 }
}

/** Everything that means "ask the PC again". */
internal data class WidgetKey(
    val tick: Int,
    val link: LinkState? = null,
    val stale: Boolean = true,
    val security: Security? = null,
    val slots: Any? = null,
)

/** The key as it is now, for the read [provideGlance] makes before drawing. */
internal fun widgetKeyNow(ready: Boolean): WidgetKey =
    if (!ready) {
        WidgetKey(WidgetRedraw.tick.value)
    } else {
        WidgetKey(
            tick = WidgetRedraw.tick.value,
            link = JarvisRuntime.link.value,
            stale = JarvisRuntime.stale.value,
            security = JarvisRuntime.settings.security.value,
            slots = JarvisRuntime.settings.homeWidgets.value,
        )
    }

/** The same key as state: the composition follows each part of it. */
@Composable
internal fun widgetKey(ready: Boolean): WidgetKey {
    val tick by WidgetRedraw.tick.collectAsState()
    if (!ready) return WidgetKey(tick)
    val link by JarvisRuntime.link.collectAsState()
    val stale by JarvisRuntime.stale.collectAsState()
    val security by JarvisRuntime.settings.security.collectAsState()
    val slots by JarvisRuntime.settings.homeWidgets.collectAsState()
    return WidgetKey(tick, link, stale, security, slots)
}

/**
 * [first] until [key] moves away from [startKey], then whatever [load] reads,
 * again on every later change.
 */
@Composable
internal fun <T> redrawn(startKey: WidgetKey, key: WidgetKey, first: T, load: suspend () -> T): T {
    val moved = remember { mutableStateOf(false) }
    val latest by produceState(first, key) {
        if (moved.value || key != startKey) {
            moved.value = true
            value = load()
        }
    }
    return latest
}

/**
 * [WidgetGlass.on], read so that a redraw ([WidgetRedraw.bump]) is seen: the
 * glass look is not a flow these widgets collect, so the tick stands for it.
 */
@Composable
internal fun widgetGlass(): Boolean {
    WidgetRedraw.tick.collectAsState().value
    return WidgetGlass.on()
}
