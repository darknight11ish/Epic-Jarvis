package com.jarvis.client.widget

import androidx.glance.LocalContext
import androidx.glance.LocalSize
import com.jarvis.client.widget.WidgetGlass.widgetGround
import android.content.Context
import android.content.Intent
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.glance.GlanceId
import androidx.glance.GlanceModifier
import androidx.glance.action.clickable
import androidx.glance.appwidget.GlanceAppWidget
import androidx.glance.appwidget.GlanceAppWidgetReceiver
import androidx.glance.appwidget.SizeMode
import androidx.glance.appwidget.action.actionStartActivity as actionStartActivityIntent
import androidx.glance.appwidget.cornerRadius
import androidx.glance.appwidget.provideContent
import androidx.glance.background
import androidx.glance.layout.Alignment
import androidx.glance.layout.Box
import androidx.glance.layout.Column
import androidx.glance.layout.Row
import androidx.glance.layout.Spacer
import androidx.glance.layout.fillMaxSize
import androidx.glance.layout.fillMaxWidth
import androidx.glance.layout.height
import androidx.glance.layout.padding
import androidx.glance.text.FontWeight
import androidx.glance.text.Text
import androidx.glance.text.TextStyle
import androidx.glance.unit.ColorProvider
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.LinkState
import com.jarvis.client.MainActivity
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.Calendar
import com.jarvis.client.service.EventService
import kotlinx.serialization.json.JsonObject

/**
 * Today, at a glance: the date, then today's next three events, on the home
 * screen (the owner's ask of 2026-10-29; design brief Part 5.7; API section
 * 163). The sixth Atlas widget and the only one that shows the plan for the
 * day.
 *
 * IT ALWAYS SAYS SOMETHING. Every draw ends in one of [WidgetStates.Cal]'s
 * states, and every state has words ([WidgetStates.calendarWords]) - there is
 * no "loading" state anywhere in this file, for the reason the other five
 * widgets' shared state machine spells out: a spinner is a promise that
 * something is on its way, and a widget nobody updates cannot keep it. With
 * real events it draws them; with none it draws "Nothing today", which is a
 * true sentence and not an error.
 *
 * **THE HOME SCREEN IS PUBLIC.** Anyone holding the phone sees it without
 * unlocking Atlas, so:
 *  - under App lock or "Hide memory lists and chat history" it draws ONE
 *    sentence, [Calendar.HIDDEN], and no title at all - not even a count of the
 *    day's events, because "3 events" plus a locked phone still says the owner
 *    has a busy day (this is stricter than the board widget, which keeps its
 *    counts; an event TITLE is the whole point of this widget, so a redacted
 *    one is better replaced by a sentence);
 *  - with the feature switched off it stays on the home screen and says
 *    [Calendar.OFF_WIDGET], with a tap that opens Settings - design decision
 *    D5. A widget that vanishes, or an empty square, both read as a fault;
 *  - on a link that is down or catching up it says [Calendar.STALE] rather
 *    than drawing yesterday's list as if it were today's.
 *
 * READ ONLY, AND ONLY ON A LIVE LINK. Nothing is kept on the phone between
 * draws: no events, no titles. A process the launcher woke only to draw this
 * has no link, so it says "Not up to date" and opens the app instead of
 * guessing.
 *
 * WHEN IT REDRAWS, SAID HONESTLY. While Atlas runs, [JarvisRuntime] redraws it
 * whenever the link, the calendar or the two privacy switches change.
 * `updatePeriodMillis` (30 minutes) is the launcher's floor and the only thing
 * that redraws it with the app closed - so **just after midnight it can still
 * show yesterday for up to half an hour**. Fixing that needs an AlarmManager
 * wake-up, which is not in this slice; it is written here rather than left to
 * be discovered, and it is the reason the date line is drawn from the PC's own
 * list rather than from the phone's clock: the widget can only ever be as wrong
 * as the launcher's tick, never twice wrong.
 */
class CalendarWidget : GlanceAppWidget() {

    override val sizeMode: SizeMode = SizeMode.Exact

    override suspend fun provideGlance(context: Context, id: GlanceId) {
        // Bounded, and terminal in every branch - the startup guard every other
        // widget uses, for the same reason: a Keystore or preferences failure
        // called bare from a Glance worker is an uncaught exception in the
        // update coroutine, not a square this app controls.
        val ready = WidgetRuntime.start(context) && JarvisRuntime.isInitialized
        val startKey = widgetKeyNow(ready)
        val first = load(ready)
        val calendarTap = openCalendar(context)
        val settingsTap = openSettings(context)

        // Read INSIDE the composition (WidgetRedraw.kt says why).
        provideContent {
            val key = widgetKey(ready)
            val data = redrawn(startKey, key, first) { load(ready) }
            val security = key.security
            // Fails closed: settings that cannot be read count as hidden.
            val state = WidgetStates.calendar(
                ready = ready,
                paired = ready && JarvisRuntime.isPaired(),
                off = data.off,
                hidden = security == null || security.appLock || security.privateLists,
                live = ready && !key.stale && key.link == LinkState.CONNECTED,
                read = data.read,
            )
            Card(state, data.view, calendarTap, settingsTap)
        }
    }

    private class Data(val off: Boolean, val read: WidgetStates.Read, val view: Calendar.View?)

    private suspend fun load(ready: Boolean): Data {
        val paired = ready && JarvisRuntime.isPaired()
        // `off` is only known from a read, so it is filled in below.
        var off = false
        var view: Calendar.View? = null
        var read = WidgetStates.Read.CONTENT
        if (ready && paired) {
            val answer = WidgetRuntime.readCalendar()
            when (answer) {
                null -> read = WidgetStates.Read.TIMED_OUT
                is ApiResult.Ok<JsonObject> -> {
                    view = Calendar.parse(answer.value)
                    // The switch lives on the PC and rides on the same read. A
                    // read that came back but could not be parsed is a failure,
                    // not "off".
                    if (view == null) {
                        read = WidgetStates.Read.FAILED
                    } else if (!view.on) {
                        off = true
                    }
                }
                is ApiResult.Failed -> read = if (Calendar.missing(answer.error)) {
                    // A PC without the calendar at all: the feature is not
                    // there, which for the widget reads the same as off - tap
                    // to open Atlas and see why.
                    off = true
                    WidgetStates.Read.CONTENT
                } else {
                    WidgetStates.Read.FAILED
                }
            }
        }
        return Data(off, read, view)
    }

    @Composable
    private fun Card(
        state: WidgetStates.Cal,
        view: Calendar.View?,
        calendarTap: androidx.glance.action.Action,
        settingsTap: androidx.glance.action.Action,
    ) {
        // WHICH DAY THIS IS: the PC's own, from the window it sent, and the
        // phone's clock only as a fallback (before the first read, or when the
        // read failed). The PC owns the clock - it is the one that stores the
        // dates - and taking its day means the date line and the events under
        // it can never disagree: just after midnight the launcher has not
        // ticked yet, and the window still says yesterday, so the whole widget
        // says yesterday instead of saying today above yesterday's list.
        val today = view?.startDay ?: Calendar.todayNow()
        val heightDp = LocalSize.current.height.value
        val fontScale = LocalContext.current.resources.configuration.fontScale
        // As many of today's events as the widget's height holds, and the rest counted.
        val all = if (state == WidgetStates.Cal.CONTENT && view != null) {
            Calendar.widgetLines(
                view, today, hidden = false, max = Int.MAX_VALUE,
                // The phone's clock, in the zone the dates are read in. A redraw
                // comes at least every half hour, so a finished event can linger
                // until the next one.
                now = java.time.LocalDateTime.now(),
            )
        } else {
            emptyList()
        }
        val lines = all.take(WidgetFit.eventRows(all.size, heightDp, fontScale))
        val dateLine = Calendar.datedWords(today, today)
        // The tap: Settings when the feature is off (the one thing to fix), and
        // the calendar itself in every other state.
        val tap = if (state == WidgetStates.Cal.OFF) settingsTap else calendarTap

        Column(
            modifier = GlanceModifier
                .fillMaxSize()
                .widgetGround(CalendarPalette.Background, widgetGlass(), 16.dp)
                .padding(WidgetFit.paddingDp(heightDp).dp)
                .clickable(tap),
        ) {
            Row(modifier = GlanceModifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text(
                    dateLine,
                    maxLines = 1,
                    style = TextStyle(
                        color = CalendarPalette.TextHi,
                        fontSize = 14.sp,
                        fontWeight = FontWeight.Bold,
                    ),
                )
                Spacer(GlanceModifier.defaultWeight())
                Text(
                    Calendar.TITLE,
                    maxLines = 1,
                    style = TextStyle(color = CalendarPalette.Accent, fontSize = 11.sp),
                )
            }
            Spacer(GlanceModifier.height(6.dp))
            if (state == WidgetStates.Cal.CONTENT) {
                // Glance silently drops everything after a column's tenth child,
                // so the lines go in groups of ten.
                for (group in lines.chunked(10)) {
                    Column {
                        for (line in group) {
                            Text(
                                line,
                                maxLines = 1,
                                modifier = GlanceModifier.padding(bottom = 3.dp),
                                style = TextStyle(color = CalendarPalette.TextHi, fontSize = 12.sp),
                            )
                        }
                    }
                }
                if (all.size > lines.size) {
                    Text(
                        "+${all.size - lines.size} more",
                        maxLines = 1,
                        style = TextStyle(color = CalendarPalette.Accent, fontSize = 11.sp),
                    )
                }
            } else {
                val words = WidgetStates.calendarWords(state, com.jarvis.client.JarvisRuntime.phoneOnlyNow())
                Text(
                    words.first,
                    maxLines = 2,
                    style = TextStyle(
                        color = CalendarPalette.TextHi,
                        fontSize = 12.sp,
                        fontWeight = FontWeight.Bold,
                    ),
                )
                Spacer(GlanceModifier.height(2.dp))
                Text(
                    words.second,
                    maxLines = 1,
                    style = TextStyle(color = CalendarPalette.TextMuted, fontSize = 11.sp),
                )
            }
        }
    }

    /**
     * A tap in any ordinary state: the app, on the CALENDAR screen.
     *
     * The action, not a bare activity start: `actionStartActivity<MainActivity>()`
     * launches the app's own launcher intent, which lands on Home - so the
     * widget would say "Dentist at 14:30" and open a screen that does not
     * mention it. `MainActivity.readCalendarIntent` is the half that turns this
     * action into `nav.go(Screen.CALENDAR)`.
     */
    private fun openCalendar(context: Context): androidx.glance.action.Action =
        actionStartActivityIntent(
            Intent(context, MainActivity::class.java)
                .setAction(MainActivity.ACTION_OPEN_CALENDAR)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP),
        )

    /**
     * A tap while the feature is off: the app, on Settings at the calendar's own
     * row. An `Intent` action rather than a plain activity start, so the screen
     * that opens is the one that fixes the thing the widget just said.
     */
    private fun openSettings(context: Context): androidx.glance.action.Action =
        actionStartActivityIntent(
            Intent(context, MainActivity::class.java)
                .setAction(MainActivity.ACTION_OPEN_CALENDAR_SETTINGS)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP),
        )

    // Kept for symmetry with the other widgets' own comments: the event stream
    // service is what makes a live link live, and a widget never starts it. A
    // draw that finds no link says so and offers the tap - it does not open a
    // foreground service from a home screen, which is the same rule
    // QuickLinkWidget's "Talk" button follows.
    @Suppress("unused")
    private fun wouldStartService(context: Context) = EventService.start(context)
}

/**
 * One widget class, one receiver: Android addresses an app widget from the
 * launcher's own process, so the receiver has to be exported for the same
 * reason the five existing ones are.
 */
class CalendarWidgetReceiver : GlanceAppWidgetReceiver() {
    override val glanceAppWidget: GlanceAppWidget = CalendarWidget()
}

/**
 * The widget's own fixed colours - [com.jarvis.client.widget.ApprovalWidget]'s
 * set, for the same reason: a Glance RemoteViews host in another process
 * cannot reach this app's dynamic per-face `Chrome`. Its own object rather
 * than a shared one, because two top-level `private` objects with one name in
 * the same package is a real `Redeclaration` at compile time.
 */
private object CalendarPalette {
    val Background = ColorProvider(Color(0xFF04070C))
    val TextHi = ColorProvider(Color(0xFFE6EEF7))
    val TextMuted = ColorProvider(Color(0xFF93A6BA))
    val Accent = ColorProvider(Color(0xFF63F7FF))
}
