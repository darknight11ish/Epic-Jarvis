package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TimePicker
import androidx.compose.material3.rememberTimePickerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.Limits
import com.jarvis.client.net.NotifyRows
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.Toggle
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonPrimitive

/**
 * Where the PC's own notification rows live on the phone now (2026-11-16).
 * ONE home: the card under Settings' "Notifications from Atlas" row
 * ([PcNotifySection]) owns all eight switches, so this plate names that row
 * instead of drawing a second live copy of the same controls.
 */
private const val NOTIFY_HOME =
    "Your PC's notification settings are under Notifications from Atlas."

/**
 * Atlas Live's own section in Settings (2026-12-14, the owner's answer "2b":
 * "Atlas Live gets its own section in Settings"). It is THIS plate drawn a
 * second time with `liveOnly = true`: the same read of the PC's limits, the
 * same rows, the same controls and the same write, but only the `live_*`
 * rows ([LimitsGroups.LIVE]). The Limits card then leaves those rows out and
 * says where they went ([LIVE_HOME]) - ONE home per setting, the rule
 * [NOTIFY_HOME] already follows, so no switch is drawn twice.
 */
internal const val LIVE_SECTION_TITLE = "Atlas Live"
internal const val LIVE_SECTION_DETAIL =
    "How long Atlas Live listens, waits and holds while you talk. These are your PC's " +
        "settings, so they apply to Live in both apps."

/** Live's two switches that are this phone's own, and where they are drawn. */
internal const val LIVE_SECTION_VOICE =
    "Interrupting Atlas while it talks, and starting Live on a locked phone, are under Voice."

/** The button that opens and closes Live's finer settings (2026-12-29). */
internal const val LIVE_ADVANCED = "Advanced settings"
internal const val LIVE_ADVANCED_HIDE = "Hide advanced settings"

/** Older PCs send no `live_*` rows: said plainly rather than an empty card. */
internal const val LIVE_SECTION_EMPTY = "Your PC has no Atlas Live settings to change yet."

/** Where the Limits card's Atlas Live rows went (the twin of [NOTIFY_HOME]). */
internal const val LIVE_HOME =
    "Atlas Live's settings have their own section, Atlas Live, near the top of Settings."

/**
 * "Limits and how often Atlas does things" - the phone's Settings row for the
 * PC's own limit table (`backend/jarvis_limits.py`, 2026-10-08; [Limits]).
 *
 * ONE row per limit, each with a control that fits its `kind`: the fixed
 * choices as chips, any other number as a step down / value / step up, a bool
 * as the app's own [Toggle], and a clock time as the app's own [TimePicker]
 * (Material's clock, 24-hour, started where the value in force is). Every
 * control carries the owner's words for TalkBack ([Limits.rowWords],
 * [Limits.upWords], [Limits.choiceWords], [Limits.timeWords]) - the same
 * deliberate habit the switches on "How Atlas talks" already have, so a step
 * is never just a "-" and a clock is never just "Change".
 *
 * THE PC'S OWN NOTIFICATIONS USED TO BE ROWS HERE (the owner's decision of
 * 2026-10-08), and since 2026-11-16 they are not. The same eight switches were
 * drawn twice in Settings - once here and once in the Notifications card that
 * is named for them ([PcNotifySection], under Settings' "Notifications from
 * Atlas" row), both reading the one limits read and both writing the one
 * limits settings write - so one setting had two live controls and each
 * screen was silent about the other. ONE home, the rule the spoken-interruption
 * mute already follows: that card keeps every one of the eight rows, its own
 * three subheadings and its Test button, and this plate leaves them out and
 * says where they went ([NOTIFY_HOME]). Nothing else about them changed - same
 * route, same switches, same permission model, no new call; this file only
 * stops drawing what that card already draws. While quiet hours are off the PC
 * still says so on every row (`quiet_on`), and the two clock rows still show
 * their value with a line saying the hour decides nothing rather than a picker
 * that would change nothing - on the card that now owns them.
 *
 * WHAT IT WILL NOT PRETEND. A change applies at once, or it is a loosening and
 * the PC puts ONE approval card to the owner and writes nothing until it is
 * answered THERE. WHICH ONE IS THE ROW'S OWN BUSINESS, and the plate never says
 * it in the blanket: most rows ask when a number goes up, and the voice check's
 * bar asks when it goes DOWN, so the line above the rows promises nothing about
 * direction and each row's own note (the PC's words) says which. So the plate
 * says that once, plainly, and every change re-reads the rows afterwards: a 2xx
 * can mean "a card is waiting", never "it is done". The sentence is always the
 * PC's own ([JarvisRuntime.setLimit]), and a refusal goes into the shared notice
 * too.
 *
 * A SAVE THAT DID NOT HAPPEN SAYS SO, IN PLAIN WORDS, WHERE THE OWNER IS
 * LOOKING (fixed 2026-10-10). This screen's clock control is the one that
 * showed the bug item 9 found: choosing a new time and tapping "Use this time"
 * closed the picker and the screen looked exactly as it had, because the PC's
 * own limits write route is not there on that install (404, measured on the
 * owner's PC) and a 404 was read as the PC's own sentence ([Limits.classifyPost]).
 * Two things are fixed here, not one: the sentence is now the plain "this PC
 * has no such setting" line, and it is drawn UNDER THE ROW the change was made
 * on - the PC's sentence is only useful beside the control that produced it,
 * and this list is longer than one screen, so any single fixed place is off the
 * screen for some row. Measured on the owner's phone: with the answer drawn at
 * the top of the card, tapping "Use this time" on Quiet hours start STILL
 * looked like nothing had happened. A sentence that changed nothing is drawn in
 * the warning colour; one that went through (or that is now waiting on the PC)
 * keeps the ordinary one.
 *
 * [Limits.offered] is what is drawn, minus [NotifyRows.KEYS] - the PC's own
 * notification rows, which have their own card - so a row the PC marks
 * `pc_only` cannot appear here even if a PC sends one.
 */
@Composable
internal fun LimitsSection(canAct: Boolean, liveOnly: Boolean = false) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var reads by remember { mutableIntStateOf(0) }
    var rows by remember { mutableStateOf<List<Limits.Row>?>(null) }
    var missing by remember { mutableStateOf(false) }
    var readError by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }
    /**
     * The row [said] belongs to ([Limits.Row.key]). The sentence is drawn UNDER
     * that row, which is where the owner is looking: this list is longer than
     * one screen, so a sentence at the top of the card is off the screen for a
     * change made near the bottom (the quiet-hours clock) exactly as one at the
     * bottom was for a change near the top. Measured on the owner's phone
     * 2026-10-10: with the answer at the top of the card, tapping "Use this
     * time" on Quiet hours start still looked like nothing had happened.
     */
    var saidFor by remember { mutableStateOf<String?>(null) }
    /** Nothing was written: [said] is a refusal, or the PC has no such route. */
    var saidFailed by remember { mutableStateOf(false) }
    /** The key of the clock row whose picker is open, if any. */
    var picking by remember { mutableStateOf<String?>(null) }
    /** Atlas Live's finer settings are folded away until asked for. */
    var advanced by rememberSaveable { mutableStateOf(false) }
    /** The PC offered at least one of its own notification rows here. */
    var notifMoved by remember { mutableStateOf(false) }
    /** The PC offered Atlas Live rows, which the Atlas Live section draws instead. */
    var liveMoved by remember { mutableStateOf(false) }

    LaunchedEffect(reads) {
        when (val r = JarvisRuntime.limits()) {
            is ApiResult.Ok -> {
                // ONE home for the PC's own notification rows (2026-11-16): the
                // Notifications card takes them, so this plate must not draw a
                // second live copy. Asked of the answer, not assumed, so the
                // pointer below is only shown when a row was really taken out.
                val offered = Limits.offered(r.value)
                notifMoved = offered.any { it.key in NotifyRows.KEYS }
                // ONE home for Atlas Live's rows too (2026-12-14): the Atlas Live
                // section draws them, and this card does not.
                val isLive = com.jarvis.client.ui.LimitsGroups::isLive
                liveMoved = !liveOnly && offered.any { it.key !in NotifyRows.KEYS && isLive(it.key) }
                rows = offered.filterNot { it.key in NotifyRows.KEYS }
                    .filter { isLive(it.key) == liveOnly }
                missing = false
                readError = null
            }
            is ApiResult.Failed -> if (Limits.missing(r.error)) {
                missing = true
                readError = null
                rows = null
            } else {
                readError = JarvisRuntime.noticeFor(r.error)
            }
        }
    }

    fun change(key: String, value: JsonElement) {
        if (busy) return
        busy = true
        said = null
        saidFor = null
        saidFailed = false
        scope.launch {
            try {
                // Both halves: the PC's sentence, and whether anything was
                // written. A save that did not happen must not close as if it
                // had (item 9, the quiet-hours clock).
                val a = JarvisRuntime.setLimit(key, value)
                said = a.sentence
                saidFor = key
                saidFailed = !a.changed
            } finally {
                busy = false
                // Re-read whatever the answer was: a raise that was approved on
                // the PC is written there, and one still waiting is not.
                reads += 1
            }
        }
    }

    Section(
        if (liveOnly) LIVE_SECTION_TITLE else Limits.TITLE,
        trailing = { Quiet("Refresh", onClick = { reads += 1 }) },
    ) {
        Plate {
            Text(
                if (liveOnly) LIVE_SECTION_DETAIL else Limits.DETAIL,
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textLo,
            )
            Gap(4)
            if (liveOnly) {
                Text(LIVE_SECTION_VOICE, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                Gap(4)
            }
            // Said ONCE, above the rows: what a tap up does, and what a tap down
            // does not. Never repeated per row, never softened.
            Text(Limits.LOOSEN_NOTE, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            Gap(6)
            // The rows this plate no longer draws, pointed at by name. Shown
            // only when the PC really offered one of them: a line saying "they
            // are over there" while the other card has nothing to show would be
            // a promise this screen cannot keep.
            if (notifMoved && !liveOnly) {
                Text(NOTIFY_HOME, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                Gap(6)
            }
            if (liveMoved) {
                Text(LIVE_HOME, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                Gap(6)
            }
            val v = rows
            val err = readError
            when {
                missing -> Text(Limits.MISSING, style = MaterialTheme.typography.bodySmall,
                    color = chrome.textMid)
                v == null -> Text(
                    if (err != null) "Couldn't read the limits: $err" else Limits.READING,
                    style = MaterialTheme.typography.bodySmall,
                    color = if (err != null) chrome.warnInk else chrome.textLo,
                )
                v.isEmpty() -> Text(if (liveOnly) LIVE_SECTION_EMPTY else Limits.EMPTY, style = MaterialTheme.typography.bodySmall,
                    color = chrome.textMid)
                // Under small headings since 2026-12-14 (LimitsGroups): Atlas
                // Live first, then approvals, quiet hours and the rest, each in
                // the PC's own order. Only the drawing is grouped; every row is
                // the same row, with the same control and the same write.
                else -> com.jarvis.client.ui.LimitsGroups.group(v) { it.key }.forEachIndexed { i, (title, inGroup) ->
                    // The Atlas Live section is one heading already, so it draws
                    // no second "Atlas Live" heading above its rows.
                    if (!liveOnly) {
                        if (i > 0) Gap(12)
                        Text(
                            title,
                            style = MaterialTheme.typography.labelLarge,
                            color = chrome.textHi,
                            modifier = Modifier.semantics { heading() },
                        )
                        Gap(4)
                    }
                    // Atlas Live's section shows the four rows people reach for;
                    // the rest sit under Advanced (LimitsGroups.LIVE_MAIN).
                    val (main, extra) = if (liveOnly) {
                        com.jarvis.client.ui.LimitsGroups.splitLive(inGroup) { it.key }
                    } else {
                        inGroup to emptyList()
                    }
                    val draw: @Composable (Limits.Row) -> Unit = { r ->
                        LimitRow(
                            row = r,
                            enabled = canAct && !busy,
                            // The answer belongs to the row it was asked for, and is
                            // drawn under that row's own control - the one place the
                            // owner is certainly looking at, whatever the scroll.
                            said = if (saidFor == r.key) said else null,
                            saidFailed = saidFailed,
                            onChange = { value -> change(r.key, value) },
                            onPickTime = { picking = r.key },
                        )
                    }
                    main.forEach { draw(it) }
                    if (extra.isNotEmpty()) {
                        Gap(8)
                        Quiet(
                            if (advanced) LIVE_ADVANCED_HIDE else "$LIVE_ADVANCED (${extra.size})",
                            onClick = { advanced = !advanced },
                        )
                        if (advanced) extra.forEach { draw(it) }
                    }
                }
            }
        }
    }

    // The picker is drawn OUTSIDE the card, and only for the row whose button
    // was tapped: opening a clock is not a change, and nothing is sent until
    // "Use this time" is tapped.
    val open = rows?.firstOrNull { it.key == picking }
    if (open != null && open.isTime) {
        TimeRowDialog(
            row = open,
            onDismiss = { picking = null },
            onChosen = { text ->
                picking = null
                change(open.key, Limits.timeJson(text))
            },
        )
    }
    if (open != null && open.isWords) {
        WordsRowDialog(
            row = open,
            onDismiss = { picking = null },
            onChosen = { text ->
                picking = null
                change(open.key, Limits.wordsJson(text))
            },
        )
    }
}

/**
 * ONE limit: the PC's title, the value in the PC's words, and its control.
 *
 * `internal` rather than private since 2026-10-10: the PC's own notification
 * rows are drawn by a second card ([PcNotifySection], the desktop's
 * "Notifications" card on the phone), and the two must not grow separate
 * copies of the same switch, step and clock. Every control here is the same
 * one, wired to the same `Limits.Row` and the same write.
 *
 * [said] is the PC's sentence for the change just made TO THIS ROW, drawn under
 * the row's own control so it cannot be missed whatever the scroll position;
 * [saidFailed] says nothing was written, and draws it in the warning colour.
 */
@Composable
internal fun LimitRow(
    row: Limits.Row,
    enabled: Boolean,
    said: String?,
    saidFailed: Boolean,
    onChange: (JsonElement) -> Unit,
    onPickTime: () -> Unit,
) {
    val chrome = LocalChrome.current
    Column(Modifier.fillMaxWidth().padding(top = 12.dp)) {
        Text(
            row.title,
            style = MaterialTheme.typography.titleSmall,
            color = chrome.textHi,
            modifier = Modifier.semantics { heading() },
        )
        // A switch says On or Off beside itself, so nothing is repeated here.
        if (!Limits.switchSaysItAll(row)) {
            Text(Limits.valueWords(row), style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        }
        if (row.note.isNotBlank()) {
            Text(row.note, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
        }
        Gap(4)
        when {
            // A fixed set: the choices as small chips. The one in force says so.
            row.kind == "int" && row.choices.isNotEmpty() -> Row(
                verticalAlignment = Alignment.CenterVertically,
            ) {
                row.choices.forEach { c ->
                    Quiet(
                        choiceLabel(row, c),
                        modifier = Modifier.semantics { contentDescription = Limits.choiceWords(row, c) },
                        enabled = enabled && c != row.number,
                        onClick = { onChange(JsonPrimitive(c)) },
                    )
                }
            }
            // A number with no fixed set: down, the value, up.
            row.kind == "int" -> Column {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Quiet(
                        "−",
                        modifier = Modifier.semantics { contentDescription = Limits.downWords(row) },
                        enabled = enabled && row.down != null,
                        onClick = { row.down?.let { onChange(JsonPrimitive(it)) } },
                    )
                    Text(
                        row.words,
                        style = MaterialTheme.typography.titleSmall,
                        color = chrome.textHi,
                        modifier = Modifier.padding(horizontal = 10.dp),
                    )
                    Quiet(
                        "+",
                        modifier = Modifier.semantics { contentDescription = Limits.upWords(row) },
                        enabled = enabled && row.up != null,
                        onClick = { row.up?.let { onChange(JsonPrimitive(it)) } },
                    )
                }
                val range = Limits.rangeLine(row)
                if (range.isNotBlank()) {
                    Text(range, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                }
            }
            // A clock time: the value is already above, so the control is the
            // button that opens the app's own picker. While quiet hours are off
            // the PC says the hour decides nothing, and the button is not
            // offered - a control that changes nothing is worse than none.
            row.isTime -> Row(
                Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                if (!row.quietOn) {
                    Text(
                        Limits.TIME_QUIET_OFF,
                        style = MaterialTheme.typography.labelSmall,
                        color = chrome.textLo,
                    )
                } else {
                    Quiet(
                        Limits.CHANGE_TIME,
                        modifier = Modifier.semantics { contentDescription = Limits.timeWords(row) },
                        enabled = enabled,
                        onClick = onPickTime,
                    )
                }
            }
            // A line of words: they are already above (the row's words), so the
            // control is the button that opens a dialog to type them.
            row.isWords -> Row(
                Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Quiet(
                    Limits.CHANGE_WORDS,
                    modifier = Modifier.semantics { contentDescription = Limits.wordsWords(row) },
                    enabled = enabled,
                    onClick = onPickTime,
                )
            }
            // On or off: the app's own switch, with its words for TalkBack.
            else -> Row(
                Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    if (row.on) "On" else "Off",
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textMid,
                    modifier = Modifier.weight(1f),
                )
                Toggle(
                    checked = row.on,
                    onCheckedChange = { onChange(JsonPrimitive(it)) },
                    enabled = enabled,
                    modifier = Modifier.semantics { contentDescription = Limits.rowWords(row) },
                )
            }
        }
        // The answer to the change made on THIS row, under this row's control.
        // A save that did not happen says so here, in the PC's plain words (or
        // this app's own "your PC does not have these settings yet"), instead
        // of the screen closing as if it had worked.
        said?.let {
            Gap(4)
            Text(
                it,
                style = MaterialTheme.typography.bodySmall,
                color = if (saidFailed) chrome.warnInk else chrome.textMid,
                modifier = Modifier.liveStatus(),
            )
        }
    }
}

/**
 * The app's own time picker for one clock-time row: Material's clock, started
 * where the value in force is, and a 24-hour face because the value the PC holds
 * and the owner reads is 24-hour ("22:00").
 *
 * The dialog hands back the same shape the PC takes, "HH:MM", through
 * [Limits.validTime] - so a time can never leave this phone in a shape the PC
 * would refuse, and it is never turned into a number of minutes anywhere.
 *
 * `internal` beside [LimitRow], for the same reason: the quiet-hours times on
 * the PC's Notifications card are these two rows, and one picker serves both.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
internal fun TimeRowDialog(
    row: Limits.Row,
    onDismiss: () -> Unit,
    onChosen: (String) -> Unit,
) {
    val chrome = LocalChrome.current
    val (hour, minute) = Limits.hourMinute(row.clock.orEmpty())
    val state = rememberTimePickerState(initialHour = hour, initialMinute = minute, is24Hour = true)
    Dialog(onDismissRequest = onDismiss) {
        Plate {
            Text(row.title, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
            Gap(8)
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .verticalScroll(rememberScrollState()),
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                TimePicker(state = state)
            }
            Gap(10)
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(top = 4.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Quiet("Cancel", onClick = onDismiss)
                Gap(8)
                Quiet(
                    "Use this time",
                    onClick = {
                        val text = Limits.validTime("%02d:%02d".format(state.hour, state.minute))
                        if (text != null) onChosen(text)
                    },
                )
            }
        }
    }
}

/**
 * The dialog for one words row (2026-12-13: the owner's own phrases that start
 * Atlas Live). One line to type, started with the words in force; nothing is
 * sent until Save, and the PC decides whether the words can be used - its
 * answer is drawn under the row like any other row's.
 */
@Composable
internal fun WordsRowDialog(
    row: Limits.Row,
    onDismiss: () -> Unit,
    onChosen: (String) -> Unit,
) {
    val chrome = LocalChrome.current
    var typed by remember { mutableStateOf(row.text.orEmpty()) }
    Dialog(onDismissRequest = onDismiss) {
        Plate {
            Text(row.title, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
            if (row.note.isNotBlank()) {
                Gap(4)
                Text(row.note, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            }
            Gap(8)
            Box(Modifier.fillMaxWidth().heightIn(min = 48.dp)) {
                if (typed.isEmpty()) {
                    Text("let's chat; we need to talk", style = MaterialTheme.typography.bodyMedium,
                        color = chrome.textLo)
                }
                BasicTextField(
                    value = typed,
                    onValueChange = { if (it.length <= 600) typed = it },
                    textStyle = MaterialTheme.typography.bodyMedium.copy(color = chrome.textHi),
                    cursorBrush = SolidColor(chrome.textHi),
                    modifier = Modifier.fillMaxWidth().semantics { contentDescription = row.title },
                )
            }
            Gap(10)
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(top = 4.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Quiet("Cancel", onClick = onDismiss)
                Gap(8)
                Quiet(Limits.SAVE_WORDS, onClick = { onChosen(typed) })
            }
        }
    }
}

/** A chip's own label: the number and, when the PC gave one, its unit. */
private fun choiceLabel(row: Limits.Row, choice: Long): String = Limits.choiceName(row, choice)
