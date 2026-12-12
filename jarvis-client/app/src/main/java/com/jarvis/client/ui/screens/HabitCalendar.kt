package com.jarvis.client.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.LifeLog
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.theme.LocalChrome
import java.time.LocalDate
import java.time.YearMonth

private val TICKED = Color(0xFF3F9D5A)

/**
 * One habit's year grid and month calendar (2026-12-11, Streak step 1). Display only: it reads
 * the ticks the PC stored (`GET /api/habits/<id>?days=365`) and draws them, and sends nothing.
 * A tick is a filled square AND, in the month, a check mark - colour is never the only signal -
 * and "not ticked" is an outlined square. The desktop draws the same two views
 * (jarvis-desktop/src/brain.js habitCalendarBox).
 *
 * [refreshKey] goes up whenever the habit list was read again, so a tick made a moment ago shows.
 */
@Composable
internal fun HabitCalendar(habitId: String, label: String, refreshKey: Int) {
    val chrome = LocalChrome.current
    var days by remember(habitId) { mutableStateOf<Map<String, String>?>(null) }
    var pauses by remember(habitId) { mutableStateOf<List<LifeLog.PauseRange>>(emptyList()) }
    var error by remember(habitId) { mutableStateOf<String?>(null) }
    var month by remember(habitId) { mutableStateOf(YearMonth.now()) }

    LaunchedEffect(habitId, refreshKey) {
        when (val r = JarvisRuntime.habitDays(habitId)) {
            is ApiResult.Ok -> {
                val got = LifeLog.parseHabitDays(r.value)
                if (got == null) error = LifeLog.HABIT_CALENDAR_MISSING else {
                    days = got
                    pauses = LifeLog.parsePauses(r.value)
                    error = null
                }
            }
            is ApiResult.Failed -> error = if (LifeLog.missing(r.error)) {
                LifeLog.HABIT_CALENDAR_MISSING
            } else {
                JarvisRuntime.noticeFor(r.error)
            }
        }
    }

    val got = days
    if (got == null) {
        Text(
            error ?: "Reading…", style = MaterialTheme.typography.labelSmall,
            color = if (error != null) chrome.warnInk else chrome.textLo,
        )
        return
    }
    if (error != null) {
        Text(error.orEmpty(), style = MaterialTheme.typography.labelSmall, color = chrome.warnInk)
    }
    val today = LocalDate.now()
    val year = LifeLog.habitYearGrid(got, today, pauses = pauses)
    Text(
        "Ticked on ${year.ticked} of the last ${year.cells.size} days.",
        style = MaterialTheme.typography.labelSmall, color = chrome.textMid,
    )
    Gap(4)
    val padded = List(year.lead) { null } + year.cells
    Row(
        modifier = Modifier
            .horizontalScroll(rememberScrollState())
            .semantics { contentDescription = "$label: ticked on ${year.ticked} of the last ${year.cells.size} days." },
        horizontalArrangement = Arrangement.spacedBy(2.dp),
    ) {
        padded.chunked(7).forEach { week ->
            Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                week.forEach { c -> HabitSquare(c?.state, isToday = c?.day == today.toString(), blank = c == null) }
            }
        }
    }
    Text(LifeLog.HABIT_GRID_EMPTY + " Hatched: paused.", style = MaterialTheme.typography.labelSmall, color = chrome.textLo)

    Gap(8)
    val m = LifeLog.monthCalendar(got, month, today, pauses)
    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
        Quiet("‹ Earlier", onClick = { month = month.minusMonths(1) })
        Text(
            m.title, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi,
            textAlign = TextAlign.Center, modifier = Modifier.weight(1f),
        )
        Quiet("Later ›", onClick = { month = month.plusMonths(1) })
    }
    Column(
        verticalArrangement = Arrangement.spacedBy(3.dp),
        modifier = Modifier
            .widthIn(max = 320.dp)
            .semantics { contentDescription = "${m.title}: ticked on ${m.ticked} days." },
    ) {
        Row(horizontalArrangement = Arrangement.spacedBy(3.dp), modifier = Modifier.fillMaxWidth()) {
            LifeLog.WEEKDAY_LETTERS.forEach { w ->
                Text(
                    w, style = MaterialTheme.typography.labelSmall, color = chrome.textLo,
                    textAlign = TextAlign.Center, modifier = Modifier.weight(1f),
                )
            }
        }
        m.weeks.forEach { week ->
            Row(horizontalArrangement = Arrangement.spacedBy(3.dp), modifier = Modifier.fillMaxWidth()) {
                week.forEach { c ->
                    Box(Modifier.weight(1f), contentAlignment = Alignment.Center) {
                        if (c != null) MonthSquare(c, isToday = c.day == today.toString())
                    }
                }
            }
        }
    }
}

@Composable
private fun HabitSquare(state: String?, isToday: Boolean, blank: Boolean) {
    val chrome = LocalChrome.current
    val shape = RoundedCornerShape(3.dp)
    var m = Modifier.size(12.dp)
    m = when {
        blank -> m
        state == "done" -> m.background(TICKED, shape)
        state == "paused" -> m.background(chrome.hairline, shape).border(1.dp, chrome.textLo, shape)
        else -> m.border(1.dp, chrome.textLo, shape)
    }
    if (isToday) m = m.border(2.dp, chrome.textHi, shape)
    Box(m)
}

@Composable
private fun MonthSquare(c: LifeLog.MonthDay, isToday: Boolean) {
    val chrome = LocalChrome.current
    val shape = RoundedCornerShape(4.dp)
    var m = Modifier.size(34.dp)
    m = when (c.state) {
        "done" -> m.background(TICKED, shape)
        "future" -> m.border(1.dp, chrome.hairline, shape)
        "paused" -> m.background(chrome.hairline, shape).border(1.dp, chrome.textLo, shape)
        else -> m.border(1.dp, chrome.textLo, shape)
    }
    if (isToday) m = m.border(2.dp, chrome.textHi, shape)
    Box(m, contentAlignment = Alignment.Center) {
        val done = c.state == "done"
        Text(
            if (done) "${c.date} ✓" else c.date.toString(),
            fontSize = 11.sp, textAlign = TextAlign.Center,
            color = if (done) Color.White else if (c.state == "future") chrome.textLo else chrome.textMid,
        )
    }
}
