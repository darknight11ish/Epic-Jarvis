package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.width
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
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.Workout
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.TextInput
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/**
 * "Workout coach" on Brain ([Workout], 2026-12-12; docs/JARVIS-API.md section
 * 243) - beside Habits and Mood, matching the desktop's Brain -> Work card of
 * the same name.
 *
 * Step 1 of seven: the owner's own description of how they train, and the
 * settings the coach reads - weights in lb or kg, days a week, rest between
 * sets, how to move forward, and things to stay away from. No built-in plan, no
 * approval card, nothing learned. Every change is held on a stale link
 * ([canAct]). While "Hide memory lists and chat history" is on, the two word
 * fields are blanked ([Workout.hide]) and not offered; the settings still work.
 *
 * Step 2 ([WorkoutLogPart]): log what you did, and see the last week's entries
 * with a Delete on each. Notes are blanked while the private lists are hidden.
 *
 * Step 3 ([WorkoutProgressPart]): bests and history per exercise, read only.
 * Step 4 ([WorkoutIdeasPart]): ideas for next time, read only; the owner decides.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun WorkoutSection(
    canAct: Boolean,
    privateHidden: Boolean,
    showPrivateBusy: Boolean,
    onShowPrivate: () -> Unit,
) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    val tick by JarvisRuntime.workoutTick.collectAsState()
    var reads by remember { mutableIntStateOf(0) }
    var view by remember { mutableStateOf<Workout.View?>(null) }
    var edit by remember { mutableStateOf<Workout.Profile?>(null) }
    var missing by remember { mutableStateOf(false) }
    var readError by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(reads, tick) {
        when (val r = JarvisRuntime.workout()) {
            is ApiResult.Ok -> {
                val v = Workout.parse(r.value)
                if (v == null) missing = true else {
                    view = v
                    edit = v.profile
                    missing = false
                }
                readError = null
            }
            is ApiResult.Failed -> if (Workout.missing(r.error)) {
                missing = true
                readError = null
            } else {
                readError = JarvisRuntime.noticeFor(r.error)
            }
        }
    }

    fun change(call: suspend () -> Pair<Boolean, String>) {
        if (!canAct || busy) return
        busy = true
        said = null
        scope.launch {
            try {
                said = call().second
            } finally {
                busy = false
                reads += 1
            }
        }
    }

    Section(Workout.TITLE, trailing = { Quiet("Refresh", onClick = { reads += 1 }) }) {
        Plate {
            Text(Workout.UNDER, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            Gap(6)
            val shown = view?.let { if (privateHidden) Workout.hide(it) else it }
            val draft = edit
            val err = readError
            when {
                missing -> Text(Workout.MISSING, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                shown == null || draft == null -> Text(
                    if (err != null) "Couldn't read the workout coach: $err" else "Reading…",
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
                                Workout.HIDDEN, style = MaterialTheme.typography.labelSmall,
                                color = chrome.textMid, modifier = Modifier.weight(1f),
                            )
                            Quiet(
                                if (showPrivateBusy) "Checking…" else "Show",
                                enabled = !showPrivateBusy, onClick = onShowPrivate,
                            )
                        }
                    }
                    Text(
                        Workout.summary(shown.profile),
                        style = MaterialTheme.typography.bodyMedium, color = chrome.textHi,
                    )
                    if (!privateHidden) {
                        Gap(6)
                        TextInput(
                            value = draft.words,
                            onValueChange = { edit = draft.copy(words = it.take(shown.limits.words)) },
                            placeholder = Workout.WORDS_HINT,
                            singleLine = false,
                            maxLines = 6,
                        )
                    }
                    Gap(8)
                    Choices("Weights in", shown.limits.units.map { it to it }, draft.units, canAct && !busy) {
                        edit = draft.copy(units = it)
                    }
                    Choices(
                        "Days a week",
                        listOf("" to "Not set") + (0..7).map { "$it" to "$it" },
                        draft.daysPerWeek?.toString() ?: "",
                        canAct && !busy,
                    ) { edit = draft.copy(daysPerWeek = it.toIntOrNull()) }
                    val rests = Workout.REST_CHOICES.filter { it in shown.limits.restMin..shown.limits.restMax }
                        .let { if (draft.restSeconds in it) it else it + draft.restSeconds }
                    Choices(
                        "Rest between sets",
                        rests.map { "$it" to Workout.restWords(it) },
                        draft.restSeconds.toString(),
                        canAct && !busy,
                    ) { edit = draft.copy(restSeconds = it.toIntOrNull() ?: draft.restSeconds) }
                    Choices(
                        "Move forward",
                        shown.limits.progress.map { it to (Workout.PROGRESS_LABELS[it] ?: it) },
                        draft.progress,
                        canAct && !busy,
                    ) { edit = draft.copy(progress = it) }
                    Text(
                        shown.choices[draft.progress].orEmpty(),
                        style = MaterialTheme.typography.labelSmall, color = chrome.textLo,
                    )
                    if (!privateHidden) {
                        Gap(6)
                        TextInput(
                            value = draft.avoid,
                            onValueChange = { edit = draft.copy(avoid = it.take(shown.limits.avoid)) },
                            placeholder = Workout.AVOID_HINT,
                            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
                            keyboardActions = KeyboardActions.Default,
                        )
                    }
                    Gap(6)
                    Row(horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                        Quiet("Save", enabled = canAct && !busy, onClick = {
                            val (body, problem) = Workout.changedBody(
                                view!!.profile, draft, shown.limits, hidden = privateHidden,
                            )
                            when {
                                problem != null -> said = problem
                                body == null -> said = "Nothing changed."
                                else -> change { JarvisRuntime.saveWorkout(body) }
                            }
                        })
                        if (shown.profile.set) {
                            Quiet("Clear", color = chrome.warnInk, enabled = canAct && !busy, onClick = {
                                change { JarvisRuntime.clearWorkout() }
                            })
                        }
                    }
                    Gap(6)
                    Text(Workout.CHAT_TIP, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                    WorkoutLogPart(canAct = canAct, privateHidden = privateHidden, tick = tick)
                    WorkoutProgressPart(tick = tick)
                    WorkoutIdeasPart(tick = tick)
                    Text(Workout.SAFETY, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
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

/** One labelled row of choices: the chosen one carries a check mark, so colour is never the only sign. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun Choices(
    label: String,
    options: List<Pair<String, String>>,
    chosen: String,
    enabled: Boolean,
    onPick: (String) -> Unit,
) {
    val chrome = LocalChrome.current
    Text(label, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
    FlowRow(
        modifier = Modifier.semantics { contentDescription = label },
        horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        options.forEach { (value, text) ->
            Quiet(
                if (value == chosen) "✓ $text" else text,
                enabled = enabled,
                onClick = { onPick(value) },
            )
        }
    }
    Gap(4)
}

/**
 * Step 2 (docs/JARVIS-API.md section 244): the log form and the last week's
 * entries. Only the numbers the owner types are sent; adding and deleting are
 * held on a stale link, with no card.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun WorkoutLogPart(canAct: Boolean, privateHidden: Boolean, tick: Int) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var reads by remember { mutableIntStateOf(0) }
    var log by remember { mutableStateOf<Workout.Log?>(null) }
    var form by remember { mutableStateOf(Workout.EntryForm()) }
    var readError by remember { mutableStateOf<String?>(null) }
    var missing by remember { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(reads, tick) {
        when (val r = JarvisRuntime.workoutLog()) {
            is ApiResult.Ok -> {
                val l = Workout.parseLog(r.value)
                if (l == null) missing = true else {
                    log = l
                    missing = false
                }
                readError = null
            }
            is ApiResult.Failed -> if (Workout.missing(r.error)) {
                missing = true
                readError = null
            } else {
                readError = JarvisRuntime.noticeFor(r.error)
            }
        }
    }

    fun change(clearForm: Boolean, call: suspend () -> Pair<Boolean, String>) {
        if (!canAct || busy) return
        busy = true
        said = null
        scope.launch {
            try {
                val (ok, line) = call()
                said = line
                if (ok && clearForm) form = Workout.EntryForm()
            } finally {
                busy = false
                reads += 1
            }
        }
    }

    Gap(10)
    Text(Workout.LOG_TITLE, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
    val shown = log?.let { if (privateHidden) Workout.hideLog(it) else it }
    val err = readError
    when {
        missing -> Text(Workout.MISSING, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        shown == null -> Text(
            if (err != null) "Couldn't read your workout log: $err" else "Reading…",
            style = MaterialTheme.typography.bodySmall,
            color = if (err != null) chrome.warnInk else chrome.textLo,
        )
        else -> {
            val on = canAct && !busy
            TextInput(
                value = form.exercise,
                onValueChange = { form = form.copy(exercise = it.take(shown.limits.exercise)) },
                placeholder = Workout.LOG_HINT,
                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Next),
                keyboardActions = KeyboardActions.Default,
            )
            Gap(4)
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                NumberBox("Sets", form.sets) { form = form.copy(sets = it) }
                NumberBox("Reps", form.reps) { form = form.copy(reps = it) }
                NumberBox("Weight (${shown.units})", form.weight) { form = form.copy(weight = it) }
                NumberBox("Minutes", form.minutes) { form = form.copy(minutes = it) }
                NumberBox("Rounds", form.rounds) { form = form.copy(rounds = it) }
            }
            Choices(
                "Felt",
                listOf("" to "Not said") + shown.limits.feels.map { it to (Workout.FEEL_LABELS[it] ?: it) },
                form.feel,
                on,
            ) { form = form.copy(feel = it) }
            if (!privateHidden) {
                TextInput(
                    value = form.note,
                    onValueChange = { form = form.copy(note = it.take(shown.limits.note)) },
                    placeholder = Workout.LOG_NOTE_HINT,
                    keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
                    keyboardActions = KeyboardActions.Default,
                )
                Gap(4)
            }
            Quiet("Log it", enabled = on, onClick = {
                val (body, problem) = Workout.entryBody(form, shown.limits, hidden = privateHidden)
                if (problem != null || body == null) said = problem
                else change(clearForm = true) { JarvisRuntime.logWorkout(body) }
            })
            said?.let {
                Text(
                    it, style = MaterialTheme.typography.labelSmall, color = chrome.textMid,
                    modifier = Modifier.liveStatus(),
                )
            }
            Gap(6)
            val days = Workout.byDay(shown.entries)
            if (days.isEmpty()) {
                Text(Workout.LOG_EMPTY, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
            }
            days.forEach { (day, entries) ->
                Text(
                    Workout.dayLabel(day, shown.today),
                    style = MaterialTheme.typography.labelSmall, color = chrome.textLo,
                )
                entries.forEach { e ->
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                    ) {
                        Text(
                            if (e.note.isNotEmpty()) "${e.summary} ${e.note}" else e.summary,
                            style = MaterialTheme.typography.bodySmall, color = chrome.textHi,
                            modifier = Modifier.weight(1f),
                        )
                        Quiet("Delete", color = chrome.warnInk, enabled = on, onClick = {
                            change(clearForm = false) { JarvisRuntime.deleteWorkoutEntry(e.id) }
                        })
                    }
                }
                Gap(4)
            }
            Text(Workout.LOG_CHAT_TIP, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            Gap(6)
        }
    }
}

/** One small labelled number box. */
@Composable
private fun NumberBox(label: String, value: String, onChange: (String) -> Unit) {
    TextInput(
        value = value,
        onValueChange = { t -> onChange(t.filter { it.isDigit() || it == '.' }.take(7)) },
        modifier = Modifier.width(104.dp),
        label = label,
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal, imeAction = ImeAction.Next),
        keyboardActions = KeyboardActions.Default,
    )
}

/**
 * Step 3 (docs/JARVIS-API.md section 245): bests and history per exercise,
 * from the log only. Read only, so nothing here waits on the link. The tick
 * moves when an entry is added or deleted, so the list follows the log.
 */
@Composable
private fun WorkoutProgressPart(tick: Int) {
    val chrome = LocalChrome.current
    var reads by remember { mutableIntStateOf(0) }
    var progress by remember { mutableStateOf<Workout.Progress?>(null) }
    var readError by remember { mutableStateOf<String?>(null) }
    var missing by remember { mutableStateOf(false) }
    var open by remember { mutableStateOf(setOf<String>()) }

    LaunchedEffect(reads, tick) {
        when (val r = JarvisRuntime.workoutProgress()) {
            is ApiResult.Ok -> {
                val p = Workout.parseProgress(r.value)
                if (p == null) missing = true else {
                    progress = p
                    missing = false
                }
                readError = null
            }
            is ApiResult.Failed -> if (Workout.missing(r.error)) {
                missing = true
                readError = null
            } else {
                readError = JarvisRuntime.noticeFor(r.error)
            }
        }
    }

    Text(Workout.PROGRESS_TITLE, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
    val p = progress
    val err = readError
    when {
        missing -> Text(Workout.MISSING, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        p == null -> Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Text(
                if (err != null) "Couldn't read your progress: $err" else "Reading…",
                style = MaterialTheme.typography.bodySmall,
                color = if (err != null) chrome.warnInk else chrome.textLo,
            )
            if (err != null) Quiet("Retry", onClick = { reads += 1 })
        }
        p.exercises.isEmpty() -> Text(
            Workout.PROGRESS_EMPTY, style = MaterialTheme.typography.bodySmall, color = chrome.textLo,
        )
        else -> {
            Text(Workout.progressHeader(p), style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            Gap(4)
            p.exercises.forEach { g ->
                val isOpen = g.key in open
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                    Text(
                        Workout.progressLine(g, p.today),
                        style = MaterialTheme.typography.bodySmall, color = chrome.textHi,
                        modifier = Modifier.weight(1f),
                    )
                    Quiet(if (isOpen) "Hide" else "History", onClick = {
                        open = if (isOpen) open - g.key else open + g.key
                    })
                }
                if (isOpen) {
                    g.history.forEach { h ->
                        Text(
                            "${Workout.dayLabel(h.day, p.today)}: ${h.summary}",
                            style = MaterialTheme.typography.labelSmall, color = chrome.textMid,
                        )
                    }
                    Gap(4)
                }
            }
        }
    }
    Gap(6)
}

/**
 * Step 4 (docs/JARVIS-API.md section 245.1): ideas for next time, from the
 * owner's own last sessions and the progress setting they picked. Read only:
 * nothing is logged or changed, and it says the owner decides. The tick moves
 * when an entry is added or deleted, so the ideas follow the log.
 */
@Composable
private fun WorkoutIdeasPart(tick: Int) {
    val chrome = LocalChrome.current
    var reads by remember { mutableIntStateOf(0) }
    var ideas by remember { mutableStateOf<Workout.Ideas?>(null) }
    var readError by remember { mutableStateOf<String?>(null) }
    var missing by remember { mutableStateOf(false) }

    LaunchedEffect(reads, tick) {
        when (val r = JarvisRuntime.workoutIdeas()) {
            is ApiResult.Ok -> {
                val v = Workout.parseIdeas(r.value)
                if (v == null) missing = true else {
                    ideas = v
                    missing = false
                }
                readError = null
            }
            is ApiResult.Failed -> if (Workout.missing(r.error)) {
                missing = true
                readError = null
            } else {
                readError = JarvisRuntime.noticeFor(r.error)
            }
        }
    }

    Text(Workout.IDEAS_TITLE, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
    val v = ideas
    val err = readError
    when {
        missing -> Text(Workout.MISSING, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        v == null -> Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Text(
                if (err != null) "Couldn't read the ideas: $err" else "Reading…",
                style = MaterialTheme.typography.bodySmall,
                color = if (err != null) chrome.warnInk else chrome.textLo,
            )
            if (err != null) Quiet("Retry", onClick = { reads += 1 })
        }
        v.off || v.ideas.isEmpty() -> Text(v.said, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
        else -> {
            v.ideas.forEach { i ->
                Text(Workout.ideaLine(i), style = MaterialTheme.typography.bodySmall, color = chrome.textHi)
            }
            if (v.rest.isNotEmpty()) {
                Text(v.rest, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            }
            Text(v.decide, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
        }
    }
    Gap(6)
}
