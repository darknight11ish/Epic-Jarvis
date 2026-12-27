package com.jarvis.client.ui.screens

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.provider.AlarmClock
import android.provider.CalendarContract
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.data.UpcomingCache
import com.jarvis.client.net.AlsoOnPhone
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.Schedule
import com.jarvis.client.net.ScheduleEdit
import com.jarvis.client.net.Upcoming
import com.jarvis.client.service.UpcomingNudge
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.TextInput
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * "Coming up" on Mind ([Schedule], the owner's decisions of 2026-09-25):
 * timers counting down, alarms, reminders, the repeating ones with how often
 * and when next, and the to-do list - the desktop's Brain -> Work -> Coming
 * up, in the same words.
 *
 * Each row has its own Pause / Resume / Delete (a to-do item: Done /
 * Delete), ONE job per tap, asking nothing first and raising no card - none
 * of them can make Jarvis do more - and held while the link is down or
 * stale ([JarvisRuntime.scheduleAct]). There is no "delete all". A to-do
 * item can be added here, one at a time; timers and reminders are set by
 * saying or typing them to Jarvis.
 *
 * Read from the PC when Mind shows it, on Refresh, after every change, and
 * on every `schedule` event ([JarvisRuntime.scheduleTick]). A running timer
 * counts down once a second from what the PC last said.
 *
 * ONE LIST, BY DAY (the owner's pick of 2026-12-27; there were two sections
 * called "Coming up" before). The jobs and their buttons come from
 * `GET /api/schedule`; which day each belongs under comes from the PC's own
 * grouping, `GET /api/schedule/upcoming` ([Upcoming.grouped]) - the phone works
 * out no day itself. That second answer is also the copy kept on the phone
 * ([UpcomingCache]): with the PC out of reach the last copy is shown here
 * without buttons, saying when it was read, and the quiet "coming up soon"
 * nudge ([UpcomingNudge]) reads the same copy.
 *
 * "Hide memory lists and chat history" (Security) hides the words - a
 * reminder's and a to-do item's are the owner's own - but not the times, so
 * a timer still counts down; Show brings the words back.
 *
 * Since 2026-09-25: "Just went off" at the top - a timer, alarm or reminder
 * that went off in the last 24 hours, with Snooze ([Schedule.SNOOZE], ONE job,
 * no card, held on a stale link) and, since 2026-10-13, Delete (the same
 * word and the same route every other row's Delete uses, which reaches a job
 * that has already gone off; DEF-008); and under the to-do list the NAMED
 * lists ("shopping"), each with its items, an Add box, and "Clear list", which
 * asks "are you sure?" right there first ([Schedule.clearListQuestion]) and
 * sends how many items it showed ([JarvisRuntime.clearList], held on a stale
 * link). The to-do list itself has no Clear. The desktop does the same.
 *
 * Under the to-do list, the standby schedule ([Schedule.STANDBY_TITLE]):
 * Standby - the same one as the buttons under Doing - every day from one
 * time to another. Two times and Set up, which the PC sets up at once, with
 * no card since 2026-09-26 ([JarvisRuntime.addStandbySchedule], held on a
 * stale link). Once there is one, it is a row in the list above
 * (Pause, Delete) and the times are not offered again - the desktop's
 * Brain -> Work -> Coming up does the same.
 */
@Composable
internal fun ComingUpSection(
    canAct: Boolean,
    privateHidden: Boolean,
    showPrivateBusy: Boolean,
    onShowPrivate: () -> Unit,
) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    val tick by JarvisRuntime.scheduleTick.collectAsState()
    var reads by remember { mutableIntStateOf(0) }
    var view by remember { mutableStateOf<Schedule.View?>(null) }
    var readAt by remember { mutableLongStateOf(0L) }
    var doc by remember { mutableStateOf<Upcoming.Doc?>(null) }
    // The phone's saved copy and when it was read, only while the PC's own
    // grouping cannot be.
    var cached by remember { mutableStateOf<Pair<Long, Upcoming.Doc>?>(null) }
    val context = LocalContext.current
    var missing by remember { mutableStateOf(false) }
    var readError by remember { mutableStateOf<String?>(null) }
    var busyId by remember { mutableStateOf<String?>(null) }
    var said by remember { mutableStateOf<String?>(null) }
    var todoText by remember { mutableStateOf("") }
    var adding by remember { mutableStateOf(false) }
    var standbyStart by remember { mutableStateOf(Schedule.STANDBY_DEFAULT_START) }
    var standbyEnd by remember { mutableStateOf(Schedule.STANDBY_DEFAULT_END) }
    var settingUp by remember { mutableStateOf(false) }
    // A named list's Add box, by the list's name, and the list whose
    // "Clear list" is waiting for "are you sure?".
    var listText by remember { mutableStateOf(mapOf<String, String>()) }
    var confirmClear by remember { mutableStateOf<Schedule.ListPart?>(null) }
    // The list item whose note is being changed, and the box's words.
    var noteFor by remember { mutableStateOf<Schedule.Job?>(null) }
    var noteText by remember { mutableStateOf("") }
    var savingNote by remember { mutableStateOf(false) }
    val openNote: (Schedule.Job) -> Unit = { job ->
        noteFor = job
        noteText = job.note
    }
    var editing by remember { mutableStateOf<Schedule.Job?>(null) }
    var clearing by remember { mutableStateOf(false) }
    var now by remember { mutableLongStateOf(System.currentTimeMillis()) }

    LaunchedEffect(reads, tick) {
        val (r, at, days) = coroutineScope {
            val grouping = async { JarvisRuntime.upcoming() }
            val list = JarvisRuntime.schedule()
            Triple(list, System.currentTimeMillis(), grouping.await())
        }
        val fresh = (days as? ApiResult.Ok)?.let { Upcoming.parse(it.value) }
        if (fresh != null) {
            doc = fresh
            cached = null
            UpcomingCache.save(context, fresh)
        } else {
            // Days from an earlier read would sort a newer list wrongly.
            if (r is ApiResult.Ok) doc = null
            cached = UpcomingCache.load(context)
        }
        when (r) {
            is ApiResult.Ok -> {
                val v = Schedule.parse(r.value)
                if (v == null) {
                    missing = true
                } else {
                    view = v
                    readAt = at
                    missing = false
                }
                readError = null
            }
            is ApiResult.Failed -> if (Schedule.missing(r.error)) {
                missing = true
                readError = null
            } else {
                readError = JarvisRuntime.noticeFor(r.error)
            }
        }
    }
    // The ONE quiet nudge: WorkManager's periodic job, kept alive by the
    // screen that shows the list it reads.
    LaunchedEffect(Unit) { UpcomingNudge.ensure(context) }
    // A running timer counts down here, once a second, from what the PC said.
    val ticking = Schedule.anyTicking(view)
    LaunchedEffect(ticking) {
        while (ticking) {
            now = System.currentTimeMillis()
            delay(1000)
        }
    }

    fun act(job: Schedule.Job, action: String) {
        busyId = job.id
        said = null
        scope.launch {
            try {
                val (_, sentence) = JarvisRuntime.scheduleAct(job.id, action)
                said = sentence
            } finally {
                busyId = null
            }
        }
    }

    /**
     * ONE button of ONE part of a routine (2026-11-03): the same `answer` verb
     * as a question's own buttons, with the part's index added. A LOG, never an
     * approval - and held on a stale link like every other write here.
     */
    fun answer(job: Schedule.Job, part: Int, button: Int) {
        busyId = job.id
        said = null
        scope.launch {
            try {
                val (_, sentence) = JarvisRuntime.scheduleAnswer(job.id, button, part)
                said = sentence
            } finally {
                busyId = null
            }
        }
    }

    // "Why is this on the list?" (2026-12-15): ONE item's reason, saved as
    // the same ONE edit the desktop sends. An emptied box clears it.
    noteFor?.let { job ->
        AlertDialog(
            onDismissRequest = { if (!savingNote) noteFor = null },
            title = { Text(Schedule.NOTE_TITLE) },
            text = {
                Column {
                    Text(Schedule.titleOf(job), style = MaterialTheme.typography.bodySmall)
                    Gap(6)
                    TextInput(
                        value = noteText,
                        onValueChange = { noteText = it.take(Schedule.MAX_NOTE) },
                        placeholder = Schedule.NOTE_HINT,
                    )
                }
            },
            confirmButton = {
                TextButton(enabled = canAct && !savingNote, onClick = {
                    savingNote = true
                    said = null
                    scope.launch {
                        try {
                            val (_, sentence) = JarvisRuntime.scheduleNote(job.id, noteText)
                            said = sentence
                            noteFor = null
                        } finally {
                            savingNote = false
                        }
                    }
                }) { Text(Schedule.NOTE_SAVE) }
            },
            dismissButton = {
                TextButton(enabled = !savingNote, onClick = { noteFor = null }) {
                    Text(Schedule.NOTE_CANCEL)
                }
            },
        )
    }

    editing?.let { job ->
        ScheduleEditDialog(job, canAct, onSaid = { said = it }, onClose = { editing = null })
    }

    Section(Schedule.TITLE, trailing = { Quiet("Refresh", onClick = { reads += 1 }) }) {
        Plate {
            Text(Schedule.UNDER, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            Text(Schedule.PC_IS_THE_CLOCK, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            Gap(6)
            val shown = view?.let { if (privateHidden) Schedule.hide(it) else it }
            val err = readError
            val saved = cached
            when {
                missing -> Text(Schedule.MISSING, style = MaterialTheme.typography.bodySmall,
                    color = chrome.textMid)
                shown == null && err != null && saved != null -> {
                    Text("Couldn't read Coming up: $err", style = MaterialTheme.typography.labelSmall,
                        color = chrome.warnInk)
                    if (privateHidden) WordsHiddenRow(showPrivateBusy, onShowPrivate)
                    SavedCopy(saved.first, saved.second, privateHidden)
                }
                shown == null -> Text(
                    if (err != null) "Couldn't read Coming up: $err" else "Reading…",
                    style = MaterialTheme.typography.bodySmall,
                    color = if (err != null) chrome.warnInk else chrome.textLo,
                )
                else -> {
                    if (err != null) {
                        Text("Couldn't read it again: $err", style = MaterialTheme.typography.labelSmall,
                            color = chrome.warnInk)
                        Text(Upcoming.cachedSentence(readAt), style = MaterialTheme.typography.labelSmall,
                            color = chrome.warnInk)
                    }
                    if (privateHidden) WordsHiddenRow(showPrivateBusy, onShowPrivate)
                    // "A file from your PC" (2026-10-31, the owner's ask;
                    // docs/JARVIS-API.md section 172): a file Jarvis sent after
                    // its own approval card is waiting for this phone for ten
                    // minutes. It is drawn HERE - Coming up is the plate an
                    // owner actually looks at - and draws nothing at all when
                    // no file is waiting (SendFilePlate.kt).
                    SendFileWaitingBlock(canAct = canAct, privateHidden = privateHidden)
                    // Just went off (the last 24 hours): Snooze, ONE job per tap.
                    if (shown.wentOff.isNotEmpty()) {
                        Text(Schedule.WENT_OFF_TITLE, style = MaterialTheme.typography.labelMedium,
                            color = chrome.textMid)
                        Text(Schedule.WENT_OFF_DETAIL, style = MaterialTheme.typography.labelSmall,
                            color = chrome.textLo)
                        shown.wentOff.forEach {
                            WentOffRow(it, canAct && busyId == null,
                                onAnswer = { p, b -> answer(it, p, b) }) { a -> act(it, a) }
                        }
                        Gap(14)
                    }
                    if (shown.jobs.isEmpty()) {
                        Gap(4)
                        Text(Schedule.EMPTY_JOBS, style = MaterialTheme.typography.bodySmall,
                            color = chrome.textMid)
                    }
                    val groups = Upcoming.grouped(shown.jobs, shown.wentOff, doc)
                    groups.forEach { group ->
                        if (group.heading.isNotEmpty()) {
                            Gap(8)
                            Text(group.heading, style = MaterialTheme.typography.titleSmall,
                                color = if (group.heading == "Overdue") chrome.warnInk else chrome.textHi)
                        }
                        group.jobs.forEach {
                            ScheduleRow(it, now - readAt, canAct && busyId == null,
                                onSaid = { s -> said = s },
                                onAnswer = { p, b -> answer(it, p, b) }) { a -> act(it, a) }
                        }
                    }
                    if (doc?.truncated == true && groups.any { it.heading == Upcoming.REST }) {
                        Gap(6)
                        Text(Upcoming.TRUNCATED, style = MaterialTheme.typography.labelSmall,
                            color = chrome.textLo)
                    }
                    // "Also on my phone": the one line that says what it does and
                    // warns about two alarms and Google, once, while a row offers it.
                    if (AlsoOnPhone.anyOffered(shown.jobs, System.currentTimeMillis())) {
                        Gap(6)
                        Text(AlsoOnPhone.NOTE, style = MaterialTheme.typography.labelSmall,
                            color = chrome.textLo)
                    }
                    Gap(14)
                    // "Tell me when" - set up by saying or typing it (one card
                    // on the PC); its rows are in the list above.
                    Text(Schedule.TELLME_TITLE, style = MaterialTheme.typography.labelMedium,
                        color = chrome.textMid)
                    Text(Schedule.TELLME_HINT, style = MaterialTheme.typography.labelSmall,
                        color = chrome.textLo)
                    Gap(14)
                    // "Remind me next time I talk about ..." - set by saying or
                    // typing it (no card); its rows are in the list above.
                    Text(Schedule.NEXT_TIME_TITLE, style = MaterialTheme.typography.labelMedium,
                        color = chrome.textMid)
                    Text(Schedule.NEXT_TIME_HINT, style = MaterialTheme.typography.labelSmall,
                        color = chrome.textLo)
                    Gap(14)
                    Text(Schedule.TODO_TITLE, style = MaterialTheme.typography.labelMedium,
                        color = chrome.textMid)
                    val todoItems = Schedule.todoItems(shown)
                    if (todoItems.isEmpty()) {
                        Gap(4)
                        Text(Schedule.EMPTY_TODO, style = MaterialTheme.typography.bodySmall,
                            color = chrome.textMid)
                    }
                    // 2026-11-02 (JARVIS-API section 179; the owner's choice of
                    // both ways, daily rollover the default). ROLLOVER: every
                    // open item, each older one carrying the PC's own tag ("from
                    // yesterday", "from Friday (3d ago)"). DAY BY DAY: the same
                    // items, grouped under the day the PC says each was written -
                    // the heading already names the day, so no row repeats it.
                    if (shown.todoMode == Schedule.MODE_DAY) {
                        Schedule.todoDays(shown).forEach { day ->
                            Gap(6)
                            Text(day.label, style = MaterialTheme.typography.labelSmall,
                                color = chrome.textLo)
                            day.items.forEach {
                                ScheduleRow(it, now - readAt, canAct && busyId == null,
                                    onNote = openNote, onEdit = { editing = it }) { a -> act(it, a) }
                            }
                        }
                    } else {
                        todoItems.forEach {
                            ScheduleRow(it, now - readAt, canAct && busyId == null,
                                carry = Schedule.carryOf(it), onNote = openNote, onEdit = { editing = it }) { a -> act(it, a) }
                        }
                    }
                    Gap(8)
                    val add: () -> Unit = {
                        if (todoText.isNotBlank() && canAct && !adding) {
                            adding = true
                            said = null
                            scope.launch {
                                try {
                                    val (changed, sentence) = JarvisRuntime.addTodo(todoText)
                                    if (changed) todoText = ""
                                    said = sentence
                                } finally {
                                    adding = false
                                }
                            }
                        }
                    }
                    TextInput(
                        value = todoText,
                        onValueChange = { todoText = it.take(Schedule.MAX_TEXT) },
                        placeholder = Schedule.ADD_HINT,
                        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
                        keyboardActions = KeyboardActions(onDone = { add() }),
                    )
                    Quiet(
                        if (adding) "Adding…" else Schedule.ADD,
                        enabled = canAct && !adding && todoText.isNotBlank(),
                        onClick = { add() },
                    )
                    // The named lists ("shopping"), each with its items, an Add
                    // box and Clear list. While the lists are hidden only the
                    // rows show (no names, no words), and nothing is offered.
                    Schedule.namedLists(shown).forEach { part ->
                        Gap(14)
                        Text(part.title, style = MaterialTheme.typography.labelMedium, color = chrome.textMid)
                        part.items.forEach {
                            ScheduleRow(it, now - readAt, canAct && busyId == null,
                                carry = Schedule.carryOf(it), onNote = openNote, onEdit = { editing = it }) { a -> act(it, a) }
                        }
                        if (!shown.hidden) {
                            Gap(6)
                            val words = listText[part.name] ?: ""
                            val addHere: () -> Unit = {
                                if (words.isNotBlank() && canAct && !adding) {
                                    adding = true
                                    said = null
                                    scope.launch {
                                        try {
                                            val (changed, sentence) = JarvisRuntime.addTodo(words, part.name)
                                            if (changed) listText = listText - part.name
                                            said = sentence
                                        } finally {
                                            adding = false
                                        }
                                    }
                                }
                            }
                            TextInput(
                                value = words,
                                onValueChange = { listText = listText + (part.name to it.take(Schedule.MAX_TEXT)) },
                                placeholder = Schedule.addPlaceholder(part.title),
                                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
                                keyboardActions = KeyboardActions(onDone = { addHere() }),
                            )
                            Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                                Quiet(
                                    if (adding) "Adding…" else Schedule.ADD,
                                    enabled = canAct && !adding && words.isNotBlank(),
                                    onClick = { addHere() },
                                )
                                Quiet(
                                    Schedule.CLEAR_LIST,
                                    color = chrome.badInk,
                                    enabled = canAct && !clearing,
                                    onClick = { confirmClear = part },
                                )
                            }
                            // "Are you sure?" first, like Forget - right here.
                            if (confirmClear?.name == part.name) {
                                Text(
                                    Schedule.clearListQuestion(part.title, part.items.size),
                                    style = MaterialTheme.typography.bodySmall,
                                    color = chrome.warnInk,
                                )
                                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    Quiet(Schedule.CLEAR_YES, color = chrome.badInk,
                                        enabled = canAct && !clearing, onClick = {
                                            confirmClear = null
                                            clearing = true
                                            said = null
                                            scope.launch {
                                                try {
                                                    val (_, sentence) =
                                                        JarvisRuntime.clearList(part.name, part.items.size)
                                                    said = sentence
                                                } finally {
                                                    clearing = false
                                                }
                                            }
                                        })
                                    Quiet(Schedule.CLEAR_NO, onClick = { confirmClear = null })
                                }
                            }
                        }
                    }
                    if (!shown.hidden) {
                        Gap(6)
                        Text(Schedule.LISTS_NOTE, style = MaterialTheme.typography.labelSmall,
                            color = chrome.textLo)
                    }
                    Gap(14)
                    Text(Schedule.STANDBY_TITLE, style = MaterialTheme.typography.labelMedium,
                        color = chrome.textMid)
                    Text(Schedule.STANDBY_DETAIL, style = MaterialTheme.typography.labelSmall,
                        color = chrome.textLo)
                    Gap(6)
                    if (Schedule.standbyOf(shown) != null) {
                        Text(Schedule.STANDBY_IS_SET, style = MaterialTheme.typography.bodySmall,
                            color = chrome.textMid)
                    } else {
                        val times = Schedule.standbyTimes(standbyStart, standbyEnd)
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            TextInput(
                                value = standbyStart,
                                onValueChange = { standbyStart = it.take(5) },
                                label = Schedule.STANDBY_START_LABEL,
                                modifier = Modifier.weight(1f),
                                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Next),
                            )
                            TextInput(
                                value = standbyEnd,
                                onValueChange = { standbyEnd = it.take(5) },
                                label = Schedule.STANDBY_END_LABEL,
                                modifier = Modifier.weight(1f),
                                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
                            )
                        }
                        if (times == null) {
                            Text(Schedule.STANDBY_BAD_TIMES, style = MaterialTheme.typography.labelSmall,
                                color = chrome.warnInk)
                        }
                        Quiet(
                            if (settingUp) "Asking…" else Schedule.STANDBY_ADD,
                            enabled = canAct && !settingUp && times != null,
                            onClick = {
                                if (canAct && !settingUp && times != null) {
                                    settingUp = true
                                    said = null
                                    scope.launch {
                                        try {
                                            val (_, sentence) =
                                                JarvisRuntime.addStandbySchedule(standbyStart, standbyEnd)
                                            said = sentence
                                        } finally {
                                            settingUp = false
                                        }
                                    }
                                }
                            },
                        )
                    }
                }
            }
            said?.let {
                Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textMid,
                    modifier = Modifier.liveStatus())
            }
            if (!missing && shown != null && !canAct) {
                Text(
                    "Not connected to the desktop, so changes wait until the link is back.",
                    style = MaterialTheme.typography.labelSmall,
                    color = chrome.textLo,
                )
            }
            if (!missing) {
                Gap(6)
                Text(Upcoming.NUDGE_LEEWAY, style = MaterialTheme.typography.labelSmall,
                    color = chrome.textLo)
            }
        }
    }
    // "Offer a reminder when I promise something in chat" (PromiseSwitchPlate.kt).
    PromiseSwitchRow()
}

/** The one line said while the private lists are hidden, with its Show. */
@Composable
private fun WordsHiddenRow(busy: Boolean, onShow: () -> Unit) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text("Words hidden. Tap Show and confirm it is you.",
            style = MaterialTheme.typography.labelSmall, color = LocalChrome.current.textMid,
            modifier = Modifier.weight(1f))
        Quiet(if (busy) "Checking…" else "Show", enabled = !busy, onClick = onShow)
    }
}

/**
 * The copy kept on this phone, shown when the PC cannot be reached and nothing
 * was read since the screen opened: the same days, no buttons (a change needs
 * the PC), and when it was read.
 */
@Composable
private fun SavedCopy(savedAt: Long, doc: Upcoming.Doc, privateHidden: Boolean) {
    val chrome = LocalChrome.current
    Text(Upcoming.cachedSentence(savedAt), style = MaterialTheme.typography.labelSmall,
        color = chrome.warnInk)
    if (doc.empty) {
        Text(Upcoming.CACHED_EMPTY, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
    }
    for ((heading, rows) in Upcoming.groups(doc)) {
        Gap(8)
        Text(heading, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
        for (row in rows) {
            val kind = Schedule.tag(row.kind)
            Text(if (privateHidden) kind else row.text.ifBlank { kind },
                style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
            Text(row.whenWords.ifBlank { row.dueIso }, style = MaterialTheme.typography.labelSmall,
                color = if (row.overdue) chrome.warnInk else chrome.textLo)
        }
    }
    if (doc.truncated) {
        Text("More than 40 - the oldest are left out here; the PC has them all.",
            style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
    }
}

/**
 * Something that went off in the last 24 hours: its words, when, Snooze and
 * Delete - ONE job per tap. Delete is coloured like every other row's
 * ([ScheduleRow] below, `chrome.badInk`) and reaches a fired job since
 * 2026-10-13 (DEF-008; net/Schedule.kt's [Schedule.WENT_OFF_ACTIONS] says why
 * it is worded "Delete" and not "Clear this"). Neither asks anything first.
 *
 * A ROUTINE that went off draws its parts too ([PartsBlock], 2026-11-03): the
 * hour it sits here is exactly when its parts are ticked off, so a part's own
 * buttons are offered here as well as on its live row.
 *
 * Shared with the phone's own Reminders screen (ui/screens/RemindersScreen.kt,
 * 2026-11-02), like [ScheduleRow] below: a reminder that went off is drawn the
 * one way in both places.
 */
@Composable
internal fun WentOffRow(
    job: Schedule.Job,
    enabled: Boolean,
    onAnswer: ((part: Int, button: Int) -> Unit)? = null,
    onAct: (String) -> Unit,
) {
    val chrome = LocalChrome.current
    Gap(10)
    Column(Modifier.fillMaxWidth()) {
        Text(Schedule.tagOf(job), style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
        Text(Schedule.titleOf(job), style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
        Schedule.wentOffMeta(job).forEach {
            Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        }
        // A routine's parts (2026-11-03): a fired routine is still a routine,
        // and the hour it sits here is exactly when its parts are ticked off.
        if (job.steps.isNotEmpty() || job.stepsUnreadable) {
            PartsBlock(job, enabled, onAnswer)
        }
        Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            Schedule.WENT_OFF_ACTIONS.forEach { action ->
                Quiet(
                    Schedule.labelOf(action),
                    color = if (action == "delete") chrome.badInk else null,
                    enabled = enabled,
                    onClick = { onAct(action) },
                )
            }
        }
    }
}

/**
 * One job: its kind, its title, its lines, and its own buttons - ONE job per tap.
 *
 * A ROUTINE draws its parts under its lines ([PartsBlock], 2026-11-03), each
 * with the PC's own mark and its own buttons.
 *
 * Shared with the phone's own Reminders screen (ui/screens/RemindersScreen.kt,
 * 2026-11-02): the owner's reminders are drawn by the ONE row here, so the
 * Brain plate and the dedicated screen cannot say a different thing about the
 * same job or offer a different button for it.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun ScheduleRow(
    job: Schedule.Job,
    sinceMs: Long,
    enabled: Boolean,
    onSaid: (String) -> Unit = {},
    // The PC's own age tag for a to-do item ("from yesterday"), or "" - the
    // rollover list only: the day-labelled view puts the day on its heading
    // instead (2026-11-02; Schedule.carryOf).
    carry: String = "",
    // ONE button of ONE part of a routine (2026-11-03), as (part, button)
    // indexes. Null where the surface cannot answer - the row still DRAWS the
    // parts it was handed, it just offers no button it could not send.
    onAnswer: ((part: Int, button: Int) -> Unit)? = null,
    // "Help with this" (2026-12-02), to-do rows only: hands the chat box the
    // item's words. Null where the surface cannot reach the chat box.
    onHelp: ((String) -> Unit)? = null,
    // "Note" (2026-12-15), to-do and list rows only: opens the box that
    // changes the owner's reason for the item. Null where the surface does
    // not offer it.
    onNote: ((Schedule.Job) -> Unit)? = null,
    // "Edit" (2026-12-23): opens the box that changes this row. Null where the
    // surface does not offer it.
    onEdit: ((Schedule.Job) -> Unit)? = null,
    onAct: (String) -> Unit,
) {
    val chrome = LocalChrome.current
    val context = LocalContext.current
    val offer = AlsoOnPhone.offer(job, System.currentTimeMillis())
    Gap(10)
    Column(Modifier.fillMaxWidth()) {
        Text(
            Schedule.tagOf(job),
            style = MaterialTheme.typography.labelSmall,
            color = chrome.textLo,
        )
        Text(Schedule.titleOf(job), style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
        Schedule.metaOf(job, sinceMs, carry).forEach {
            Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        }
        // A routine's parts (2026-11-03), each with the PC's own mark on it and
        // its own buttons. Read and act per part; never created or edited here.
        if (job.steps.isNotEmpty() || job.stepsUnreadable) {
            PartsBlock(job, enabled, onAnswer)
        }
        if (offer is AlsoOnPhone.Offer.Later) {
            Text(offer.why, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
        }
        // A timer has four buttons: they wrap rather than squeeze off the screen.
        FlowRow(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            Schedule.actionsOf(job).forEach { action ->
                Quiet(
                    Schedule.labelOf(action),
                    color = if (action == "delete") chrome.badInk else null,
                    enabled = enabled,
                    onClick = { onAct(action) },
                )
            }
            val help = if (onHelp != null && job.state != "done") Schedule.helpWords(job) else ""
            if (help.isNotEmpty()) {
                Quiet(Schedule.HELP_LABEL, enabled = enabled, onClick = { onHelp?.invoke(help) })
            }
            if (onEdit != null && ScheduleEdit.canEdit(job)) {
                Quiet(ScheduleEdit.LABEL, enabled = enabled, onClick = { onEdit(job) })
            }
            if (onNote != null && Schedule.canNote(job)) {
                Quiet(Schedule.NOTE_LABEL, enabled = enabled, onClick = { onNote(job) })
            }
            // The owner's tap is the approval: it only opens the phone's own
            // Clock app or calendar, filled in, and the owner saves it there.
            // Nothing is sent to the PC, so it is not held on a stale link.
            val handOver: AlsoOnPhone.Offer? =
                offer?.takeIf { it is AlsoOnPhone.Offer.ToClock || it is AlsoOnPhone.Offer.ToCalendar }
            if (handOver != null) {
                Quiet(AlsoOnPhone.LABEL, onClick = { handToPhone(context, handOver)?.let(onSaid) })
            }
        }
    }
}

/**
 * ONE routine's parts, under its row (2026-11-03).
 *
 * A reminder can be a routine of up to 12 parts, timed or one after another
 * (the owner's ask; the rulings' Q8/Q9). Each part is drawn with the PC's own
 * words for its moment and the PC's own mark on it - done, or the part on now -
 * and with the buttons the PC handed out for that part: its own question's, or
 * the ONE implicit Done a plain checklist line gets.
 *
 * THIS IS READ AND ACT ONLY. Nothing here creates a part, edits one, renames
 * one or moves one: a part's destination can be the Obsidian vault on the PC or
 * a goal/habit id, so making one belongs on the PC exactly as making a question
 * does (docs/ARCHITECTURE.md section 8, "One-sided on purpose").
 *
 * A button is offered only on a part the PC has SURFACED and has not already
 * been ticked ([Schedule.Part.canAnswer]): `Scheduler.answer` refuses anything
 * else with "That part has not come up yet.", so no control that could only be
 * refused is drawn. A press is ONE part's ONE button, never "all parts" - the
 * same one-job-per-tap rule every other row keeps - and it raises no card: an
 * answer is a log line, like ticking a to-do item.
 */
@Composable
internal fun PartsBlock(
    job: Schedule.Job,
    enabled: Boolean,
    onAnswer: ((part: Int, button: Int) -> Unit)?,
) {
    val chrome = LocalChrome.current
    // A surface that cannot answer (no handler) draws the parts READ-ONLY: the
    // buttons are disabled rather than drawn live and doing nothing, which is
    // the one thing this project never ships.
    val canPress = enabled && onAnswer != null
    if (job.stepsUnreadable) {
        // The PC has parts for this row and could not read them: it fires as an
        // ordinary reminder, and this says so rather than drawing half a
        // routine. Never a guessed part.
        Gap(4)
        Text(
            Schedule.PARTS_UNREADABLE,
            style = MaterialTheme.typography.labelSmall,
            color = chrome.warnInk,
        )
        return
    }
    val line = Schedule.partCountLine(job)
    if (line.isNotEmpty()) {
        Gap(4)
        Text(line, style = MaterialTheme.typography.labelMedium, color = chrome.textMid)
    }
    job.steps.forEachIndexed { index, part ->
        Gap(6)
        Text(
            Schedule.partLine(part),
            style = MaterialTheme.typography.bodySmall,
            color = if (part.done) chrome.textLo else chrome.textHi,
        )
        if (part.whenWords.isNotEmpty()) {
            Text(part.whenWords, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
        }
        if (part.canAnswer && part.buttons.isNotEmpty()) {
            Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                part.buttons.forEachIndexed { at, button ->
                    Quiet(
                        button.label,
                        enabled = canPress,
                        onClick = { onAnswer?.invoke(index, at) },
                    )
                }
            }
        }
    }
    val missed = Schedule.missedPartsLine(job.missedParts)
    if (missed.isNotEmpty()) {
        Gap(4)
        Text(missed, style = MaterialTheme.typography.labelSmall, color = chrome.warnInk)
    }
}

/**
 * Opens the phone's own Clock app or calendar for an [AlsoOnPhone] offer -
 * only ever from the owner's tap. Returns a sentence to show when no app on
 * the phone takes it, else null.
 */
internal fun handToPhone(context: Context, offer: AlsoOnPhone.Offer): String? {
    val intent = when (offer) {
        is AlsoOnPhone.Offer.ToClock -> Intent(AlarmClock.ACTION_SET_ALARM).apply {
            putExtra(AlarmClock.EXTRA_HOUR, offer.alarm.hour)
            putExtra(AlarmClock.EXTRA_MINUTES, offer.alarm.minute)
            if (offer.alarm.message.isNotEmpty()) putExtra(AlarmClock.EXTRA_MESSAGE, offer.alarm.message)
            if (offer.alarm.days.isNotEmpty()) {
                putIntegerArrayListExtra(AlarmClock.EXTRA_DAYS, ArrayList(offer.alarm.days))
            }
            // The Clock app shows its own screen: the owner saves it there.
            putExtra(AlarmClock.EXTRA_SKIP_UI, false)
        }
        is AlsoOnPhone.Offer.ToCalendar -> Intent(Intent.ACTION_INSERT).apply {
            data = CalendarContract.Events.CONTENT_URI
            putExtra(CalendarContract.EXTRA_EVENT_BEGIN_TIME, offer.event.beginMs)
            putExtra(CalendarContract.EXTRA_EVENT_END_TIME, offer.event.endMs)
            putExtra(CalendarContract.Events.TITLE, offer.event.title)
            offer.event.rrule?.let { putExtra(CalendarContract.Events.RRULE, it) }
        }
        is AlsoOnPhone.Offer.Later -> return null
    }
    val missing = if (offer is AlsoOnPhone.Offer.ToClock) AlsoOnPhone.NO_CLOCK else AlsoOnPhone.NO_CALENDAR
    return try {
        context.startActivity(intent)
        null
    } catch (e: ActivityNotFoundException) {
        missing
    } catch (e: SecurityException) {
        missing
    }
}
