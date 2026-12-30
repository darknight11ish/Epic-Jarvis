package com.jarvis.client.widget

import androidx.glance.LocalSize
import com.jarvis.client.widget.WidgetGlass.widgetGround
import androidx.glance.LocalContext
import android.content.Context
import android.widget.Toast
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.glance.GlanceId
import androidx.glance.GlanceModifier
import androidx.glance.action.ActionParameters
import androidx.glance.action.actionParametersOf
import androidx.glance.action.actionStartActivity
import androidx.glance.action.clickable
import androidx.glance.appwidget.GlanceAppWidget
import androidx.glance.appwidget.GlanceAppWidgetReceiver
import androidx.glance.appwidget.SizeMode
import androidx.glance.appwidget.action.ActionCallback
import androidx.glance.appwidget.action.actionRunCallback
import androidx.glance.appwidget.cornerRadius
import androidx.glance.appwidget.provideContent
import androidx.glance.appwidget.updateAll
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
import androidx.glance.layout.width
import androidx.glance.text.FontWeight
import androidx.glance.text.Text
import androidx.glance.text.TextStyle
import androidx.glance.unit.ColorProvider
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.LinkState
import com.jarvis.client.MainActivity
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.LifeLog
import java.time.LocalDate

/**
 * "Atlas Habits": the habits still to do today, each with ONE tap to tick it, on the home screen
 * (the owner's choice of 2026-12-11, Streak step 2; docs/JARVIS-API.md section 180). The desktop
 * widget carries the same row (jarvis-desktop/src/widget.js).
 *
 * A tick is personal logging - no approval card - but the home screen is public and a tick
 * changes the PC's list, so see [HabitsWidgetRules]: hidden under App lock, buttons only on a
 * live link, a done habit has no button. It keeps nothing on the phone between draws.
 *
 * Redraws: while Atlas runs, [JarvisRuntime] redraws it whenever the link, a habit change or the
 * two privacy switches change. With the app closed only the launcher's half-hour tick does, so
 * just after midnight it can show yesterday's ticks for up to half an hour.
 */
class HabitsWidget : GlanceAppWidget() {

    override val sizeMode: SizeMode = SizeMode.Exact

    override suspend fun provideGlance(context: Context, id: GlanceId) {
        val ready = WidgetRuntime.start(context) && JarvisRuntime.isInitialized
        val startKey = widgetKeyNow(ready)
        val first = load(ready)

        // Read INSIDE the composition (WidgetRedraw.kt says why).
        provideContent {
            val key = widgetKey(ready)
            val data = redrawn(startKey, key, first) { load(ready) }
            val paired = ready && JarvisRuntime.isPaired()
            val live = ready && !key.stale && key.link == LinkState.CONNECTED
            // Hidden is judged on the switches as they are NOW, not as they were read.
            val security = key.security
            val hidden = security == null || security.appLock || security.privateLists
            val plan = HabitsWidgetRules.plan(
                ready = ready, paired = paired, hidden = hidden, live = live && data.asked,
                read = data.read, missing = data.missing, view = data.view, today = LocalDate.now().toString(),
            )
            Card(plan)
        }
    }

    private class Data(
        val asked: Boolean,
        val read: WidgetStates.Read,
        val missing: Boolean,
        val view: LifeLog.HabitsView?,
    )

    private suspend fun load(ready: Boolean): Data {
        val paired = ready && JarvisRuntime.isPaired()
        val live = ready && !JarvisRuntime.stale.value && JarvisRuntime.link.value == LinkState.CONNECTED
        val security = if (ready) JarvisRuntime.settings.security.value else null
        // Fails closed: settings that cannot be read count as hidden.
        val hidden = security == null || security.appLock || security.privateLists
        var read = WidgetStates.Read.CONTENT
        var missing = false
        var view: LifeLog.HabitsView? = null
        // A hidden widget does not even ask the PC: there is nothing it may draw.
        val asked = ready && paired && !hidden && live
        if (asked) {
            when (val answer = WidgetRuntime.readHabits()) {
                null -> read = WidgetStates.Read.TIMED_OUT
                is ApiResult.Ok -> {
                    view = LifeLog.parseHabits(answer.value)
                    if (view == null) missing = true
                }
                is ApiResult.Failed -> if (LifeLog.missing(answer.error)) missing = true else read = WidgetStates.Read.FAILED
            }
        }
        return Data(asked, read, missing, view)
    }

    @Composable
    private fun Card(plan: HabitsWidgetRules.Plan) {
        val heightDp = LocalSize.current.height.value
        val fontScale = LocalContext.current.resources.configuration.fontScale
        // Fit for every habit still to do, so a line is kept for "+N more" when
        // some are left out - including those beyond the three the plan holds.
        val shown = plan.rows.take(WidgetFit.habitRows(plan.total - plan.done, heightDp, fontScale))
        Column(
            modifier = GlanceModifier
                .fillMaxSize()
                .widgetGround(HabitsPalette.Background, widgetGlass(), 16.dp)
                .padding(WidgetFit.paddingDp(heightDp).dp)
                .clickable(openHabits(LocalContext.current)),
        ) {
            Row(modifier = GlanceModifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text(
                    HabitsWidgetRules.TITLE,
                    maxLines = 1,
                    style = TextStyle(color = HabitsPalette.TextHi, fontSize = 14.sp, fontWeight = FontWeight.Bold),
                )
                Spacer(GlanceModifier.defaultWeight())
                if (plan.state == HabitsWidgetRules.State.CONTENT) {
                    Text(
                        HabitsWidgetRules.countLine(plan.done, plan.total),
                        maxLines = 1,
                        style = TextStyle(color = HabitsPalette.Accent, fontSize = 11.sp),
                    )
                }
            }
            Spacer(GlanceModifier.height(6.dp))
            if (plan.state == HabitsWidgetRules.State.CONTENT) {
                if (plan.rows.isEmpty()) {
                    Text(
                        HabitsWidgetRules.ALL_DONE,
                        style = TextStyle(color = HabitsPalette.TextHi, fontSize = 12.sp, fontWeight = FontWeight.Bold),
                    )
                }
                for (row in shown) {
                    Row(
                        modifier = GlanceModifier.fillMaxWidth().padding(vertical = 2.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(
                            row.text,
                            maxLines = 1,
                            modifier = GlanceModifier.defaultWeight(),
                            style = TextStyle(color = HabitsPalette.TextHi, fontSize = 12.sp),
                        )
                        Spacer(GlanceModifier.width(8.dp))
                        Box(
                            modifier = GlanceModifier
                                .background(HabitsPalette.Surface1)
                                .cornerRadius(10.dp)
                                .clickable(
                                    actionRunCallback<TickHabitCallback>(
                                        actionParametersOf(TickHabitCallback.PARAM_ID to row.id),
                                    ),
                                )
                                .padding(horizontal = 12.dp, vertical = 6.dp),
                            contentAlignment = Alignment.Center,
                        ) {
                            Text(
                                "Done",
                                style = TextStyle(color = HabitsPalette.Accent, fontSize = 12.sp, fontWeight = FontWeight.Bold),
                            )
                        }
                    }
                }
                val more = HabitsWidgetRules.more(plan, shown.size)
                if (more > 0) {
                    Text(
                        "+$more more",
                        maxLines = 1,
                        style = TextStyle(color = HabitsPalette.Accent, fontSize = 11.sp),
                    )
                }
            } else {
                val words = HabitsWidgetRules.words(plan.state, com.jarvis.client.JarvisRuntime.phoneOnlyNow())
                Text(
                    words.first,
                    maxLines = 2,
                    style = TextStyle(color = HabitsPalette.TextHi, fontSize = 12.sp, fontWeight = FontWeight.Bold),
                )
                Spacer(GlanceModifier.height(2.dp))
                Text(
                    words.second,
                    maxLines = 1,
                    style = TextStyle(color = HabitsPalette.TextMuted, fontSize = 11.sp),
                )
            }
        }
    }
}

class HabitsWidgetReceiver : GlanceAppWidgetReceiver() {
    override val glanceAppWidget: GlanceAppWidget = HabitsWidget()
}

/**
 * Ticks one habit for today from the home screen: the same call the in-app button makes
 * ([JarvisRuntime.tickHabit]), so it is held on a stale link and raises no card. A refusal is
 * said out loud, never swallowed, and the widget redraws either way.
 */
class TickHabitCallback : ActionCallback {

    override suspend fun onAction(context: Context, glanceId: GlanceId, parameters: ActionParameters) {
        val id = parameters[PARAM_ID] ?: return
        val said = if (WidgetRuntime.start(context) && JarvisRuntime.isInitialized) {
            val (ok, sentence) = JarvisRuntime.tickHabit(id)
            if (ok) null else sentence
        } else {
            "Could not start Atlas. Open the app to tick it."
        }
        if (said != null) runCatching { Toast.makeText(context, said, Toast.LENGTH_LONG).show() }
        WidgetRedraw.bump()
        HabitsWidget().updateAll(context)
    }

    companion object {
        val PARAM_ID = ActionParameters.Key<String>("habit_id")
    }
}

private object HabitsPalette {
    val Background = ColorProvider(Color(0xFF04070C))
    val Surface1 = ColorProvider(Color(0xFF0E1822))
    val TextHi = ColorProvider(Color(0xFFE6EEF7))
    val TextMuted = ColorProvider(Color(0xFF93A6BA))
    val Accent = ColorProvider(Color(0xFF63F7FF))
}
