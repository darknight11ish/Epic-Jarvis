package com.jarvis.client.widget

import android.content.Context
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.glance.GlanceId
import androidx.glance.GlanceModifier
import androidx.glance.action.Action
import androidx.glance.action.clickable
import androidx.glance.appwidget.GlanceAppWidget
import androidx.glance.appwidget.GlanceAppWidgetReceiver
import androidx.glance.appwidget.SizeMode
import androidx.glance.appwidget.provideContent
import androidx.glance.layout.Alignment
import androidx.glance.layout.Column
import androidx.glance.layout.Spacer
import androidx.glance.layout.fillMaxSize
import androidx.glance.layout.height
import androidx.glance.layout.padding
import androidx.glance.text.FontWeight
import androidx.glance.text.Text
import androidx.glance.text.TextStyle
import androidx.glance.unit.ColorProvider
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.LinkState
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.Calendar
import com.jarvis.client.widget.WidgetGlass.widgetGround

/**
 * Counts only, for the lock screen or the home screen: how many cards wait for
 * a yes, and how many events today. Never a title, a name or a button; a tap
 * opens Atlas, which Android makes unlock the phone first. Opt-in by nature:
 * it is shown only if the owner adds it.
 *
 * Every other Atlas widget says `not_keyguard` (res/xml-v36), so this is the
 * only one Android will put on the lock screen.
 */
class CountsWidget : GlanceAppWidget() {

    override val sizeMode: SizeMode = SizeMode.Exact

    override suspend fun provideGlance(context: Context, id: GlanceId) {
        val ready = WidgetRuntime.start(context) && JarvisRuntime.isInitialized
        val startKey = widgetKeyNow(ready)
        val first = eventsToday(ready)
        val tap = openHome(context)
        provideContent {
            val key = widgetKey(ready)
            val events = redrawn(startKey, key, first) { eventsToday(ready) }
            Content(ready, events, key.security?.let { it.appLock || it.privateLists } ?: true, tap)
        }
    }

    /** Null when it is not known: no PC, calendar off, or the read failed. */
    private suspend fun eventsToday(ready: Boolean): Int? {
        if (!ready || !JarvisRuntime.isPaired()) return null
        val answer = WidgetRuntime.readCalendar() as? ApiResult.Ok ?: return null
        val view = Calendar.parse(answer.value)?.takeIf { it.on } ?: return null
        return Calendar.eventsOn(view, view.startDay ?: Calendar.todayNow()).size
    }

    @Composable
    private fun Content(ready: Boolean, events: Int?, hidden: Boolean, tap: Action) {
        val pending = if (ready) JarvisRuntime.pending.collectAsState().value else emptyList()
        val link = if (ready) JarvisRuntime.link.collectAsState().value else LinkState.OFFLINE
        val stale = !ready || JarvisRuntime.stale.collectAsState().value
        val state = WidgetStates.approval(
            ready = ready,
            paired = ready && JarvisRuntime.isPaired(),
            connected = ready && link == LinkState.CONNECTED,
            stale = stale,
            waiting = pending.size,
        )
        Column(
            modifier = GlanceModifier
                .fillMaxSize()
                .widgetGround(ColorProvider(Color(0xFF04070C)), widgetGlass(), 16.dp)
                .padding(12.dp)
                .clickable(tap),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(
                text = CountsWidgetRules.waiting(state, pending.size),
                style = TextStyle(
                    color = ColorProvider(Color(0xFFE6EEF7)),
                    fontSize = 14.sp,
                    fontWeight = FontWeight.Bold,
                ),
            )
            CountsWidgetRules.events(events, hidden)?.let {
                Spacer(GlanceModifier.height(2.dp))
                Text(it, style = TextStyle(color = ColorProvider(Color(0xFF93A6BA)), fontSize = 12.sp))
            }
        }
    }
}

class CountsWidgetReceiver : GlanceAppWidgetReceiver() {
    override val glanceAppWidget: GlanceAppWidget = CountsWidget()
}
