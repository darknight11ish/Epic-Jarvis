package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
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
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.LifeLog
import com.jarvis.client.net.Trackers
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.TextInput
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/**
 * "Trackers" on Brain ([Trackers], 2026-12-15) - beside Mood, matching the
 * desktop's Brain -> Work -> Trackers card.
 *
 * The same store chat already writes ("log 40 dollars of gas"), with buttons on
 * it: start a tracker, log a number with an optional note, remove one entry,
 * rename, and delete a whole tracker after an "are you sure". The month line is
 * the PC's plain sum - no score, goal or comment. No approval card, nothing
 * learned. Every change is held on a stale link ([canAct]). While "Hide memory
 * lists and chat history" is on, the notes are blanked ([Trackers.hide]) and the
 * note field is not offered; names and numbers stay, like the habit rows.
 */
@Composable
internal fun TrackersSection(
    canAct: Boolean,
    privateHidden: Boolean,
    showPrivateBusy: Boolean,
    onShowPrivate: () -> Unit,
) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    val tick by JarvisRuntime.lifeLogTick.collectAsState()
    var reads by remember { mutableIntStateOf(0) }
    var view by remember { mutableStateOf<Trackers.View?>(null) }
    var missing by remember { mutableStateOf(false) }
    var readError by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }
    var newName by remember { mutableStateOf("") }
    var newUnit by remember { mutableStateOf("") }
    val amounts = remember { mutableStateMapOf<String, String>() }
    val notes = remember { mutableStateMapOf<String, String>() }
    var renaming by remember { mutableStateOf<String?>(null) }
    var renameTo by remember { mutableStateOf("") }
    var confirmDelete by remember { mutableStateOf<Trackers.Tracker?>(null) }

    LaunchedEffect(reads, tick) {
        when (val r = JarvisRuntime.trackers()) {
            is ApiResult.Ok -> {
                val v = Trackers.parse(r.value)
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

    fun change(json: String, after: (Boolean) -> Unit = {}) {
        if (!canAct || busy) return
        busy = true
        said = null
        scope.launch {
            try {
                val (ok, sentence) = JarvisRuntime.trackerChange(json)
                said = sentence
                after(ok)
            } finally {
                busy = false
                reads += 1
            }
        }
    }

    Section(Trackers.TITLE, trailing = { Quiet("Refresh", onClick = { reads += 1 }) }) {
        Plate {
            Text(Trackers.UNDER, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            Gap(6)
            val shown = view?.let { if (privateHidden) Trackers.hide(it) else it }
            val err = readError
            when {
                missing -> Text(Trackers.MISSING, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                shown == null -> Text(
                    if (err != null) "Couldn't read Trackers: $err" else "Reading…",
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
                                Trackers.HIDDEN, style = MaterialTheme.typography.labelSmall,
                                color = chrome.textMid, modifier = Modifier.weight(1f),
                            )
                            Quiet(
                                if (showPrivateBusy) "Checking…" else "Show",
                                enabled = !showPrivateBusy, onClick = onShowPrivate,
                            )
                        }
                    }
                    if (shown.trackers.isEmpty()) {
                        Text(Trackers.EMPTY, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                    }
                    shown.trackers.forEach { t ->
                        Gap(8)
                        Text(
                            if (t.unit.isNotEmpty()) "${t.title} (${t.unit})" else t.title,
                            style = MaterialTheme.typography.bodyMedium, color = chrome.textHi,
                        )
                        Text(Trackers.monthLine(t), style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
                        t.recent.forEach { e ->
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text(
                                    Trackers.entryLine(e), style = MaterialTheme.typography.labelSmall,
                                    color = chrome.textLo, modifier = Modifier.weight(1f),
                                )
                                Quiet("Remove", enabled = canAct && !busy, onClick = {
                                    change(Trackers.removeBody(e.id))
                                })
                            }
                        }
                        Gap(4)
                        TextInput(
                            value = amounts[t.key].orEmpty(),
                            onValueChange = { amounts[t.key] = it.take(20) },
                            placeholder = Trackers.AMOUNT_HINT,
                            keyboardOptions = KeyboardOptions(
                                keyboardType = KeyboardType.Decimal, imeAction = ImeAction.Next,
                            ),
                            keyboardActions = KeyboardActions.Default,
                        )
                        if (!privateHidden) {
                            TextInput(
                                value = notes[t.key].orEmpty(),
                                onValueChange = { notes[t.key] = it.take(shown.maxNote) },
                                placeholder = Trackers.NOTE_HINT,
                                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
                                keyboardActions = KeyboardActions.Default,
                            )
                        }
                        Row(horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                            Quiet("Log", enabled = canAct && !busy, onClick = {
                                val value = Trackers.amount(amounts[t.key].orEmpty())
                                if (value == null) {
                                    said = "Type the number to log."
                                } else {
                                    val note = if (privateHidden) "" else notes[t.key].orEmpty()
                                    change(Trackers.logBody(t.key, value, note)) { ok ->
                                        if (ok) {
                                            amounts.remove(t.key)
                                            notes.remove(t.key)
                                        }
                                    }
                                }
                            })
                            Quiet("Rename", enabled = canAct && !busy, onClick = {
                                renaming = if (renaming == t.key) null else t.key
                                renameTo = ""
                            })
                            Quiet("Delete", enabled = canAct && !busy, onClick = { confirmDelete = t })
                        }
                        if (renaming == t.key) {
                            TextInput(
                                value = renameTo,
                                onValueChange = { renameTo = it.take(shown.maxName) },
                                placeholder = "New name for ${t.title}",
                                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
                                keyboardActions = KeyboardActions.Default,
                            )
                            Quiet("Save name", enabled = canAct && !busy && renameTo.isNotBlank(), onClick = {
                                change(Trackers.renameBody(t.key, renameTo)) { ok -> if (ok) renaming = null }
                            })
                        }
                    }
                    Gap(10)
                    Text("Start a tracker", style = MaterialTheme.typography.labelMedium, color = chrome.textMid)
                    TextInput(
                        value = newName,
                        onValueChange = { newName = it.take(shown.maxName) },
                        placeholder = Trackers.NAME_HINT,
                        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Next),
                        keyboardActions = KeyboardActions.Default,
                    )
                    TextInput(
                        value = newUnit,
                        onValueChange = { newUnit = it.take(20) },
                        placeholder = Trackers.UNIT_HINT,
                        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
                        keyboardActions = KeyboardActions.Default,
                    )
                    Quiet("Start", enabled = canAct && !busy && newName.isNotBlank(), onClick = {
                        change(Trackers.createBody(newName, newUnit)) { ok ->
                            if (ok) {
                                newName = ""
                                newUnit = ""
                            }
                        }
                    })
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

    // Deleting a whole tracker cannot be undone, so it is asked about first.
    // "Delete" sends the ONE request; "Cancel" only puts the question away.
    confirmDelete?.let { t ->
        AlertDialog(
            onDismissRequest = { confirmDelete = null },
            text = { Text(Trackers.deleteQuestion(t)) },
            confirmButton = {
                TextButton(onClick = {
                    confirmDelete = null
                    change(Trackers.deleteBody(t.key))
                }) { Text("Delete") }
            },
            dismissButton = {
                TextButton(onClick = { confirmDelete = null }) { Text("Cancel") }
            },
        )
    }
}
