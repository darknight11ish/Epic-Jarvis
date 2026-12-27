package com.jarvis.client.ui.screens

import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.selection.selectable
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.ReadingNew
import com.jarvis.client.ui.parts.FoldText
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import java.text.DateFormat
import java.util.Date
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * "Reading new things" on the phone's Settings (2026-12-26; [ReadingNew],
 * backend jarvis_reading_log.py). The PC's own three settings as choices, then
 * one block per thing Atlas reads there: pause, look now, read older ones
 * again, forget, and folders to leave out. The desktop's half is
 * `settings.html#reading-new` + `reading-new-settings.js`.
 *
 * No change raises a card, so the controls are held only by the link
 * ([canAct]). Nothing is read on the phone.
 */
@Composable
internal fun ReadingNewSection(canAct: Boolean) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var reads by remember { mutableIntStateOf(0) }
    var view by remember { mutableStateOf<ReadingNew.View?>(null) }
    var missing by remember { mutableStateOf(false) }
    var readError by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }
    var notes by remember { mutableStateOf<Map<String, ReadingNew.Notes>>(emptyMap()) }

    LaunchedEffect(reads) {
        notes = listOf(ReadingNew.CHATS, ReadingNew.EMAIL).mapNotNull { id ->
            val path = ReadingNew.notesPath(id) ?: return@mapNotNull null
            when (val n = JarvisRuntime.sourceNotes(path)) {
                is ApiResult.Ok -> id to ReadingNew.parseNotes(n.value)
                is ApiResult.Failed -> null
            }
        }.toMap()
        when (val r = JarvisRuntime.reading()) {
            is ApiResult.Ok -> {
                val problem = ReadingNew.problem(r.value)
                val v = ReadingNew.parse(r.value)
                if (problem != null) {
                    view = null
                    readError = problem
                } else if (v == null) {
                    missing = true
                } else {
                    view = v
                    missing = false
                    readError = null
                }
            }
            is ApiResult.Failed -> if (ReadingNew.missing(r.error)) {
                missing = true
                readError = null
            } else {
                readError = JarvisRuntime.noticeFor(r.error)
            }
        }
    }

    val enabled = canAct && !busy
    // ONE change at a time, to a setting or a source, or to one note.
    val run: (suspend () -> String) -> Unit = { call ->
        if (!busy) {
            busy = true
            said = null
            scope.launch {
                try {
                    said = call()
                } finally {
                    busy = false
                    reads += 1
                }
            }
        }
    }
    val send: (String) -> Unit = { body -> run { JarvisRuntime.changeReading(body) } }
    val sendNote: (String, String) -> Unit = { path, body ->
        run { JarvisRuntime.changeSourceNote(path, body) }
    }

    Section(ReadingNew.HEADING, trailing = { Quiet("Refresh", onClick = { reads += 1 }) }) {
        Plate {
            FoldText(ReadingNew.NOTE, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
            Gap(8)
            val v = view
            val err = readError
            when {
                missing -> Text(ReadingNew.MISSING, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
                v == null -> Text(
                    if (err != null) "Couldn't read this: $err" else "Reading…",
                    style = MaterialTheme.typography.bodySmall,
                    color = if (err != null) chrome.warnInk else chrome.textLo,
                )
                else -> {
                    for (setting in v.settings) {
                        Gap(8)
                        Text(setting.label, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
                        for (choice in setting.choices) {
                            ReadingChoiceRow(
                                name = choice.label,
                                detail = choice.help,
                                picked = setting.value == choice.id,
                                enabled = enabled,
                                onPick = {
                                    if (setting.value != choice.id) {
                                        send(ReadingNew.settingBody(setting.key, choice.id))
                                    }
                                },
                            )
                        }
                    }
                    for (source in v.sources) {
                        key(source.id) {
                            ReadingSourceBlock(source, enabled, send)
                            val path = ReadingNew.notesPath(source.id)
                            val shown = notes[source.id]
                            if (path != null && shown != null) {
                                SourceNotesList(shown, enabled) { body -> sendNote(path, body) }
                            }
                        }
                    }
                }
            }
            said?.let {
                Gap(4)
                Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textMid, modifier = Modifier.liveStatus())
            }
        }
    }
}

/** One thing Atlas reads: its line, pause, the three actions and folders left out. */
@Composable
private fun ReadingSourceBlock(source: ReadingNew.Source, enabled: Boolean, send: (String) -> Unit) {
    val chrome = LocalChrome.current
    var armed by remember { mutableStateOf(false) }
    var folder by remember { mutableStateOf("") }

    // "Forget" takes two taps: it also drops any correction the owner made.
    LaunchedEffect(armed) {
        if (armed) {
            delay(5_000)
            armed = false
        }
    }

    Gap(12)
    Text(source.label, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
    Text(
        ReadingNew.sourceLine(source) { at ->
            DateFormat.getDateTimeInstance(DateFormat.MEDIUM, DateFormat.SHORT).format(Date((at * 1000).toLong()))
        },
        style = MaterialTheme.typography.bodySmall,
        color = chrome.textMid,
    )
    if (source.switchable) {
        SwitchRow(
            title = "${source.label} on",
            detail = null,
            checked = source.on,
            enabled = enabled,
            onChange = { want -> send(ReadingNew.onBody(source.id, want)) },
        )
    }
    SwitchRow(
        title = "Read new ${source.things}",
        detail = null,
        checked = !source.paused,
        enabled = enabled,
        onChange = { want -> send(ReadingNew.pauseBody(source.id, !want)) },
    )
    Quiet("Look now", enabled = enabled && source.on, onClick = { send(ReadingNew.actionBody(source.id, "read")) })
    if (source.older > 0) {
        Quiet(
            "Read older ones again",
            enabled = enabled && source.on,
            onClick = { send(ReadingNew.actionBody(source.id, "redo")) },
        )
    }
    Quiet(
        if (armed) "Tap again to forget" else "Forget what it read",
        enabled = enabled && (source.read > 0 || source.couldNotRead > 0),
        onClick = {
            if (armed) {
                armed = false
                send(ReadingNew.actionBody(source.id, "forget"))
            } else {
                armed = true
            }
        },
    )
    for (left in source.leaveOut) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Text(
                "Left out: $left",
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textMid,
                modifier = Modifier.weight(1f),
            )
            Quiet("Read it again", enabled = enabled, onClick = { send(ReadingNew.leaveOutBody(source.id, left, false)) })
        }
    }
    if (source.leaveHint.isNotEmpty()) {
        OutlinedTextField(
            value = folder,
            onValueChange = { folder = it },
            singleLine = true,
            label = { Text(source.leaveHint) },
            modifier = Modifier.fillMaxWidth(),
        )
        Quiet(
            "Leave out",
            enabled = enabled && folder.isNotBlank(),
            onClick = {
                send(ReadingNew.leaveOutBody(source.id, folder.trim(), true))
                folder = ""
            },
        )
    }
}

/** A source's notes (chat topics, email by sender), each with Edit, Remove and, when held, Keep. */
@Composable
private fun SourceNotesList(notes: ReadingNew.Notes, enabled: Boolean, send: (String) -> Unit) {
    val chrome = LocalChrome.current
    var editing by remember { mutableStateOf("") }
    var draft by remember { mutableStateOf("") }
    if (notes.waiting) {
        Text("Waiting for your yes on the approval card.", style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
    }
    if (notes.hidden) {
        Text(
            "The notes are hidden while your memory lists are hidden.",
            style = MaterialTheme.typography.bodySmall,
            color = chrome.textMid,
        )
        return
    }
    for (topic in notes.topics) {
        Gap(8)
        Text(topic.topic, style = MaterialTheme.typography.labelLarge, color = chrome.textHi)
        for (line in topic.lines) {
            if (editing == line.id) {
                OutlinedTextField(
                    value = draft,
                    onValueChange = { draft = it },
                    label = { Text("What this note should say") },
                    modifier = Modifier.fillMaxWidth(),
                )
                Quiet(
                    "Save",
                    enabled = enabled && draft.isNotBlank(),
                    onClick = {
                        send(ReadingNew.noteBody(line.id, "edit", draft.trim()))
                        editing = ""
                    },
                )
                Quiet("Cancel", onClick = { editing = "" })
            } else {
                Text(
                    if (line.held) "${line.text} (sensitive: waiting for your yes)" else line.text,
                    style = MaterialTheme.typography.bodyMedium,
                    color = chrome.textHi,
                )
                if (line.held) {
                    Quiet("Keep", enabled = enabled, onClick = { send(ReadingNew.noteBody(line.id, "keep")) })
                }
                if (line.newer.isNotEmpty()) {
                    Text("Newer: ${line.newer}", style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                    Quiet("Use the newer one", enabled = enabled, onClick = { send(ReadingNew.noteBody(line.id, "use_newer")) })
                    Quiet("Keep mine", enabled = enabled, onClick = { send(ReadingNew.noteBody(line.id, "keep")) })
                }
                Quiet(
                    "Edit",
                    enabled = enabled,
                    onClick = {
                        editing = line.id
                        draft = line.text
                    },
                )
                Quiet("Remove", enabled = enabled, onClick = { send(ReadingNew.noteBody(line.id, "remove")) })
            }
        }
    }
}

/** One choice of one setting: a radio, the PC's name for it, and its line. */
@Composable
private fun ReadingChoiceRow(
    name: String,
    detail: String,
    picked: Boolean,
    enabled: Boolean,
    onPick: () -> Unit,
) {
    val chrome = LocalChrome.current
    Row(
        Modifier
            .fillMaxWidth()
            .heightIn(min = 48.dp)
            .selectable(
                selected = picked,
                interactionSource = remember { MutableInteractionSource() },
                // No ripple, like every other control built on `pressable`.
                indication = null,
                enabled = enabled,
                role = Role.RadioButton,
                onClick = onPick,
            )
            .padding(vertical = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        RadioButton(selected = picked, onClick = null, enabled = enabled)
        Gap(8)
        Column(Modifier.fillMaxWidth()) {
            Text(
                name,
                style = MaterialTheme.typography.bodyLarge,
                color = if (enabled) chrome.textHi else chrome.textLo,
            )
            if (detail.isNotBlank()) {
                Text(detail, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            }
        }
    }
}
