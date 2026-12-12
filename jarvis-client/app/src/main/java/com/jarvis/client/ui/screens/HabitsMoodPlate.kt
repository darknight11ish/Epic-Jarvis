package com.jarvis.client.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.sp
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.LifeLog
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Pill
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.TextInput
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch
import java.time.LocalDate

/**
 * "Habits" on Brain ([LifeLog], 2026-12-10; docs/JARVIS-API.md section 180) -
 * beside "Coming up", matching the desktop's Brain -> Work.
 *
 * The same store chat already writes ("I did stretching"), with buttons on it:
 * a row of the last days as filled and empty circles (a sign you can read
 * without colour), Done today, Undo and Stop tracking. No score, streak or
 * percentage anywhere, no approval card, nothing learned. Every change is held
 * on a stale link ([canAct]). While "Hide memory lists and chat history" is on,
 * a habit's own words are blanked ([LifeLog.hideHabits]) and the new-habit field
 * is not offered; ticking and Stop tracking keep working blind, because neither
 * needs the words on screen to be safe.
 */
@Composable
internal fun HabitsSection(
    canAct: Boolean,
    privateHidden: Boolean,
    showPrivateBusy: Boolean,
    onShowPrivate: () -> Unit,
) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    val tick by JarvisRuntime.lifeLogTick.collectAsState()
    var reads by remember { mutableIntStateOf(0) }
    var view by remember { mutableStateOf<LifeLog.HabitsView?>(null) }
    var missing by remember { mutableStateOf(false) }
    var readError by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }
    var newText by remember { mutableStateOf("") }

    LaunchedEffect(reads, tick) {
        when (val r = JarvisRuntime.habits()) {
            is ApiResult.Ok -> {
                val v = LifeLog.parseHabits(r.value)
                if (v == null) missing = true else {
                    view = v
                    missing = false
                }
                readError = null
            }
            is ApiResult.Failed -> if (LifeLog.missing(r.error)) {
                missing = true
                readError = null
            } else {
                readError = JarvisRuntime.noticeFor(r.error)
            }
        }
    }

    fun change(call: suspend () -> Pair<Boolean, String>, after: (Boolean) -> Unit = {}) {
        if (!canAct || busy) return
        busy = true
        said = null
        scope.launch {
            try {
                val (ok, sentence) = call()
                said = sentence
                after(ok)
            } finally {
                busy = false
                reads += 1
            }
        }
    }

    Section(LifeLog.HABITS_TITLE, trailing = { Quiet("Refresh", onClick = { reads += 1 }) }) {
        Plate {
            Text(LifeLog.HABITS_UNDER, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            Gap(6)
            val shown = view?.let { if (privateHidden) LifeLog.hideHabits(it) else it }
            val err = readError
            when {
                missing -> Text(LifeLog.HABITS_MISSING, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                shown == null -> Text(
                    if (err != null) "Couldn't read Habits: $err" else "Reading…",
                    style = MaterialTheme.typography.bodySmall,
                    color = if (err != null) chrome.warnInk else chrome.textLo,
                )
                else -> {
                    if (err != null) {
                        Text(
                            "Couldn't read it again: $err", style = MaterialTheme.typography.labelSmall,
                            color = chrome.warnInk,
                        )
                    }
                    if (privateHidden) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text(
                                LifeLog.HIDDEN, style = MaterialTheme.typography.labelSmall,
                                color = chrome.textMid, modifier = Modifier.weight(1f),
                            )
                            Quiet(
                                if (showPrivateBusy) "Checking…" else "Show",
                                enabled = !showPrivateBusy, onClick = onShowPrivate,
                            )
                        }
                    }
                    val today = LocalDate.now().toString()
                    val days = LifeLog.lastDays(LocalDate.now())
                    // Active habits first; a stopped one stays listed, because every tick stays.
                    val ordered = shown.habits.filter { it.active } + shown.habits.filter { !it.active }
                    if (ordered.isEmpty()) {
                        Gap(4)
                        Text(LifeLog.HABITS_EMPTY, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                    }
                    ordered.forEach { habit ->
                        Gap(10)
                        val doneToday = today in habit.doneDays
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            Text(
                                if (privateHidden) "A habit" else habit.text,
                                style = MaterialTheme.typography.bodyMedium, color = chrome.textHi,
                                modifier = Modifier.weight(1f),
                            )
                            if (!habit.active) Pill("stopped")
                        }
                        val ticked = days.count { it in habit.doneDays }
                        Text(
                            days.joinToString("") { if (it in habit.doneDays) "●" else "○" },
                            style = MaterialTheme.typography.labelSmall, color = chrome.textMid,
                            modifier = Modifier.clearAndSetSemantics {
                                contentDescription = "Ticked on $ticked of the last ${days.size} days."
                            },
                        )
                        var calendarOpen by remember(habit.id) { mutableStateOf(false) }
                        var pickPause by remember(habit.id) { mutableStateOf(false) }
                        if (habit.active) {
                            if (habit.paused) {
                                Text(
                                    LifeLog.pauseWords(habit), style = MaterialTheme.typography.labelSmall,
                                    color = chrome.textMid,
                                )
                            }
                            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                                if (habit.paused) {
                                    Quiet("Resume", enabled = canAct && !busy, onClick = {
                                        change({ JarvisRuntime.resumeHabit(habit.id) })
                                    })
                                } else if (doneToday) {
                                    Quiet("Undo today's tick", enabled = canAct && !busy, onClick = {
                                        change({ JarvisRuntime.untickHabit(habit.id) })
                                    })
                                } else {
                                    Quiet("Done today", enabled = canAct && !busy, onClick = {
                                        change({ JarvisRuntime.tickHabit(habit.id) })
                                    })
                                }
                                if (!habit.paused) {
                                    Quiet(if (pickPause) "Cancel" else "Pause…", color = chrome.textMid, onClick = { pickPause = !pickPause })
                                }
                                Quiet("Stop tracking", color = chrome.textMid, enabled = canAct && !busy, onClick = {
                                    change({ JarvisRuntime.stopHabit(habit.id) })
                                })
                            }
                            if (pickPause && !habit.paused) {
                                Row(
                                    horizontalArrangement = Arrangement.spacedBy(12.dp),
                                    modifier = Modifier.semantics { contentDescription = "How long to pause for" },
                                ) {
                                    LifeLog.PAUSE_CHOICES.forEach { choice ->
                                        Quiet(choice.label, enabled = canAct && !busy, onClick = {
                                            pickPause = false
                                            change({ JarvisRuntime.pauseHabit(habit.id, choice.days) })
                                        })
                                    }
                                }
                            }
                        }
                        Quiet(if (calendarOpen) "Hide calendar" else "Calendar", onClick = { calendarOpen = !calendarOpen })
                        if (calendarOpen) {
                            HabitCalendar(habit.id, if (privateHidden) "This habit" else habit.text, reads + tick)
                        }
                    }
                    Gap(14)
                    val activeCount = shown.habits.count { it.active }
                    val atLimit = activeCount >= shown.maxHabits
                    if (!privateHidden) {
                        TextInput(
                            value = newText,
                            onValueChange = { newText = it.take(shown.maxText) },
                            placeholder = LifeLog.HABIT_HINT,
                            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
                            keyboardActions = KeyboardActions(onDone = {
                                if (newText.isNotBlank() && !atLimit) {
                                    change({ JarvisRuntime.addHabit(newText) }, { ok -> if (ok) newText = "" })
                                }
                            }),
                        )
                        if (atLimit) {
                            Text(
                                "There are already ${shown.maxHabits} habits - stop one before adding another.",
                                style = MaterialTheme.typography.labelSmall, color = chrome.warnInk,
                            )
                        }
                        Quiet(
                            "Add habit",
                            enabled = canAct && !busy && newText.isNotBlank() && !atLimit,
                            onClick = {
                                change({ JarvisRuntime.addHabit(newText) }, { ok -> if (ok) newText = "" })
                            },
                        )
                    }
                }
            }
            said?.let {
                Text(
                    it, style = MaterialTheme.typography.labelSmall, color = chrome.textMid,
                    modifier = Modifier.liveStatus(),
                )
            }
            if (!missing && view != null && !canAct) {
                Text(
                    "Waiting for the link to catch up. Nothing can be changed until it does.",
                    style = MaterialTheme.typography.labelSmall, color = chrome.warnInk,
                )
            }
        }
    }
}

/**
 * "Mood" on Brain ([LifeLog], 2026-12-10): one tap a day, 1 to 5, with optional
 * words, and the last few days as plain rows ("2026-12-09: 4 of 5"). A second
 * tap the same day replaces the first; Clear today removes it. No average, no
 * chart of judgement, no card, never learned from, and never the crisis path.
 * Held on a stale link; the words are blanked while the private lists are hidden.
 */
@Composable
internal fun MoodSection(
    canAct: Boolean,
    privateHidden: Boolean,
    showPrivateBusy: Boolean,
    onShowPrivate: () -> Unit,
) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    val tick by JarvisRuntime.lifeLogTick.collectAsState()
    var reads by remember { mutableIntStateOf(0) }
    var view by remember { mutableStateOf<LifeLog.MoodView?>(null) }
    var missing by remember { mutableStateOf(false) }
    var readError by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }
    var words by remember { mutableStateOf("") }
    var range by remember { mutableStateOf(LifeLog.MoodRange.YEAR) }

    LaunchedEffect(reads, tick) {
        when (val r = JarvisRuntime.mood()) {
            is ApiResult.Ok -> {
                val v = LifeLog.parseMood(r.value)
                if (v == null) missing = true else {
                    view = v
                    missing = false
                }
                readError = null
            }
            is ApiResult.Failed -> if (LifeLog.missing(r.error)) {
                missing = true
                readError = null
            } else {
                readError = JarvisRuntime.noticeFor(r.error)
            }
        }
    }

    fun change(call: suspend () -> Pair<Boolean, String>, after: (Boolean) -> Unit = {}) {
        if (!canAct || busy) return
        busy = true
        said = null
        scope.launch {
            try {
                val (ok, sentence) = call()
                said = sentence
                after(ok)
            } finally {
                busy = false
                reads += 1
            }
        }
    }

    Section(LifeLog.MOOD_TITLE, trailing = { Quiet("Refresh", onClick = { reads += 1 }) }) {
        Plate {
            Text(LifeLog.MOOD_UNDER, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            Gap(6)
            val shown = view?.let { if (privateHidden) LifeLog.hideMood(it) else it }
            val err = readError
            when {
                missing -> Text(LifeLog.MOOD_MISSING, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                shown == null -> Text(
                    if (err != null) "Couldn't read Mood: $err" else "Reading…",
                    style = MaterialTheme.typography.bodySmall,
                    color = if (err != null) chrome.warnInk else chrome.textLo,
                )
                else -> {
                    if (err != null) {
                        Text(
                            "Couldn't read it again: $err", style = MaterialTheme.typography.labelSmall,
                            color = chrome.warnInk,
                        )
                    }
                    if (privateHidden) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text(
                                LifeLog.HIDDEN, style = MaterialTheme.typography.labelSmall,
                                color = chrome.textMid, modifier = Modifier.weight(1f),
                            )
                            Quiet(
                                if (showPrivateBusy) "Checking…" else "Show",
                                enabled = !showPrivateBusy, onClick = onShowPrivate,
                            )
                        }
                    }
                    val today = LocalDate.now().toString()
                    val entry = shown.rows.firstOrNull { it.day == today }
                    Text(
                        LifeLog.moodLine(entry, shown.max),
                        style = MaterialTheme.typography.bodyMedium, color = chrome.textHi,
                    )
                    Gap(6)
                    Row(
                        modifier = Modifier.semantics {
                            contentDescription = "Today's mood, ${shown.min} to ${shown.max}"
                        },
                        horizontalArrangement = Arrangement.spacedBy(14.dp),
                    ) {
                        (shown.min..shown.max).forEach { n ->
                            Quiet(
                                if (entry?.value == n) "✓ $n" else "$n",
                                enabled = canAct && !busy,
                                onClick = {
                                    change({ JarvisRuntime.logMood(n, if (privateHidden) "" else words) }, { ok ->
                                        if (ok) words = ""
                                    })
                                },
                            )
                        }
                    }
                    Gap(8)
                    MoodGrid(shown, range, today) { range = it }
                    if (!privateHidden) {
                        Gap(6)
                        TextInput(
                            value = words,
                            onValueChange = { words = it.take(shown.maxWords) },
                            placeholder = LifeLog.MOOD_HINT,
                            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
                            keyboardActions = KeyboardActions.Default,
                        )
                    }
                    if (entry != null) {
                        Quiet("Clear today", enabled = canAct && !busy, onClick = {
                            change({ JarvisRuntime.clearMood() })
                        })
                    }
                    val earlier = shown.rows.filter { it.day != today }.take(7)
                    if (earlier.isEmpty() && entry == null) {
                        Text(LifeLog.MOOD_EMPTY, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                    }
                    earlier.forEach { r ->
                        Text(
                            if (r.words.isNotEmpty()) "${r.day}: ${r.value} of ${shown.max} - ${r.words}"
                            else "${r.day}: ${r.value} of ${shown.max}",
                            style = MaterialTheme.typography.labelSmall, color = chrome.textLo,
                        )
                    }
                }
            }
            said?.let {
                Text(
                    it, style = MaterialTheme.typography.labelSmall, color = chrome.textMid,
                    modifier = Modifier.liveStatus(),
                )
            }
            if (!missing && view != null && !canAct) {
                Text(
                    "Waiting for the link to catch up. Nothing can be changed until it does.",
                    style = MaterialTheme.typography.labelSmall, color = chrome.warnInk,
                )
            }
        }
    }
}

/** Square colour for a mood number: red (awful) to dark green (great), grey for okay. */
private fun moodColor(value: Int): Color = when (value) {
    1 -> Color(0xFFC0392B)
    2 -> Color(0xFFD97B29)
    3 -> Color(0xFF7D8590)
    4 -> Color(0xFF3F9D5A)
    else -> Color(0xFF1B6B36)
}

@Composable
private fun MoodSquare(value: Int?, size: Int, fontSize: Int, isToday: Boolean, blank: Boolean = false) {
    val chrome = LocalChrome.current
    val shape = RoundedCornerShape(3.dp)
    var m = Modifier.size(size.dp)
    m = when {
        blank -> m
        value != null -> m.background(moodColor(value), shape)
        else -> m.border(1.dp, chrome.textLo, shape)
    }
    if (isToday) m = m.border(2.dp, chrome.textHi, shape)
    Box(m, contentAlignment = Alignment.Center) {
        if (value != null) {
            Text(value.toString(), color = Color.White, fontSize = fontSize.sp, textAlign = TextAlign.Center)
        }
    }
}

/**
 * The mood colour grid (2026-12-11): one small square per day, a Week / Month / Year switch and a
 * legend. Colour is never the only signal - every square carries its own number, and "nothing
 * logged" is an empty outlined square. Display only: nothing here sends anything.
 */
@Composable
private fun MoodGrid(view: LifeLog.MoodView, range: LifeLog.MoodRange, today: String, onRange: (LifeLog.MoodRange) -> Unit) {
    val chrome = LocalChrome.current
    Row(
        horizontalArrangement = Arrangement.spacedBy(14.dp),
        modifier = Modifier.semantics { contentDescription = "How much of the mood log to show" },
    ) {
        LifeLog.MoodRange.values().forEach { r ->
            Quiet(if (r == range) "✓ ${r.label}" else r.label, onClick = { onRange(r) })
        }
    }
    val grid = LifeLog.moodGrid(view.rows, range, LocalDate.now())
    val logged = grid.cells.count { it.value != null }
    val big = range != LifeLog.MoodRange.YEAR
    val size = if (big) 26 else 13
    val font = if (big) 12 else 8
    val padded = List(grid.lead) { null } + grid.cells
    Row(
        modifier = Modifier
            .horizontalScroll(rememberScrollState())
            .semantics { contentDescription = "Mood for the last ${grid.cells.size} days: $logged days have a number, the rest are blank." },
        horizontalArrangement = Arrangement.spacedBy(2.dp),
    ) {
        padded.chunked(7).forEach { week ->
            Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                week.forEach { c ->
                    MoodSquare(c?.value, size, font, isToday = c?.day == today, blank = c == null)
                }
            }
        }
    }
    Gap(4)
    Row(
        horizontalArrangement = Arrangement.spacedBy(10.dp),
        modifier = Modifier.semantics { contentDescription = "What each square means" },
    ) {
        (view.min..view.max).forEach { n ->
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(3.dp)) {
                MoodSquare(n, 16, 10, isToday = false)
                Text(LifeLog.MOOD_WORDS[n].orEmpty(), style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            }
        }
    }
    Text(LifeLog.MOOD_GRID_EMPTY, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
}
