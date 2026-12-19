package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.TrashSettings
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * Atlas's trash bin - the desktop's Settings block, here on Brain ([TrashSettings]).
 *
 * The keep times (the default, then one line per type that can follow it), then
 * one row per item with the PC's own words: Restore, "Keep for…" (its own keep
 * time; only for what Atlas put there) and "Delete for good…", and "Empty trash…"
 * at the end. Restoring and a longer keep time happen at once. Deleting for good,
 * emptying and a shorter keep time only ASK: the PC raises ONE approval card and
 * nothing goes unless a person says yes. While a card waits the list re-reads
 * every few seconds, so it never shows a change nobody has approved.
 */
@Composable
internal fun TrashPlate() {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var view by remember { mutableStateOf<TrashSettings.View?>(null) }
    var read by remember { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }
    var open by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(Unit) {
        view = JarvisRuntime.trashView()
        read = true
    }
    // A card may be waiting: look again every 4 s while one is, until the PC answers.
    val waiting = view?.waiting == true
    LaunchedEffect(waiting) {
        while (waiting) {
            delay(4000)
            view = JarvisRuntime.trashView()
        }
    }

    fun send(body: String) {
        busy = true
        scope.launch {
            try {
                said = JarvisRuntime.trashChange(body)
                view = JarvisRuntime.trashView()
            } finally {
                busy = false
            }
        }
    }

    Section("Trash") {
        Plate {
            Text(
                "Anything Atlas deletes, notes or files, waits here first and is deleted for good when its keep time is up. You get a heads-up the day before.",
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textLo,
            )
            Text(TrashSettings.ASK_NOTE, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            Gap(8)
            val v = view
            if (v == null) {
                Text(
                    if (read) "Your PC's Atlas has no trash bin to show here yet." else "Reading…",
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textLo,
                )
            } else {
                Setting("Keep deleted things for") {
                    Choices(
                        options = TrashSettings.choicesWith(v.defaultKeep),
                        isSelected = { it == v.defaultKeep },
                        label = { TrashSettings.words(it) },
                        enabled = !busy,
                        onPick = { k -> if (k != v.defaultKeep) send(TrashSettings.defaultBody(k)) },
                    )
                }
                v.types.forEach { t ->
                    Gap(8)
                    Setting(t.words) {
                        Choices(
                            options = listOf<TrashSettings.Keep?>(null) + TrashSettings.choicesWith(t.keep),
                            isSelected = { it == t.keep },
                            label = { if (it == null) "Default" else TrashSettings.words(it) },
                            enabled = !busy,
                            onPick = { k -> if (k != t.keep) send(TrashSettings.typeBody(t.type, k)) },
                        )
                    }
                }
                Gap(10)
                Text(
                    if (v.count == 0) "The trash is empty." else "${v.count} item${if (v.count == 1) "" else "s"}, ${v.sizeWords}.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = chrome.textHi,
                )
                if (v.waiting) {
                    Text("A trash card is waiting for your yes on the PC.", style = MaterialTheme.typography.bodySmall,
                        color = chrome.warnInk)
                }
                if (v.vaultProblem.isNotEmpty()) {
                    Text(v.vaultProblem, style = MaterialTheme.typography.bodySmall, color = chrome.warnInk)
                }
                Gap(6)
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    v.items.forEach { item ->
                        Column(Modifier.fillMaxWidth()) {
                            Text("${item.name} – ${item.typeWords}, ${item.sizeWords}, ${item.ageWords}",
                                style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                            val line = listOf(item.said, if (item.from.isNotEmpty()) "From ${item.from}." else "")
                                .filter { it.isNotEmpty() }.joinToString(" ")
                            if (line.isNotEmpty()) {
                                Text(line, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                            }
                            Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                                Quiet("Restore", enabled = !busy, onClick = { send(TrashSettings.restoreBody(item.id)) })
                                if (item.byAtlas) {
                                    Quiet("Keep for…", enabled = !busy, onClick = {
                                        open = if (open == item.id) null else item.id
                                    })
                                }
                                Quiet("Delete for good…", color = chrome.badInk, enabled = !busy,
                                    onClick = { send(TrashSettings.deleteBody(listOf(item.id))) })
                            }
                            if (open == item.id && item.byAtlas) {
                                Choices(
                                    options = listOf<TrashSettings.Keep?>(null) + TrashSettings.choicesWith(item.keep),
                                    isSelected = { it == item.keep },
                                    label = { if (it == null) "Its type" else TrashSettings.words(it) },
                                    enabled = !busy,
                                    onPick = { k ->
                                        open = null
                                        if (k != item.keep) send(TrashSettings.keepItemBody(item.id, k))
                                    },
                                )
                            }
                        }
                    }
                }
                if (v.truncated) {
                    Text("Only the newest 500 are listed here.", style = MaterialTheme.typography.labelSmall,
                        color = chrome.textLo)
                }
                Gap(8)
                Quiet("Empty trash…", color = chrome.badInk, enabled = !busy && v.count > 0,
                    onClick = { send(TrashSettings.emptyBody()) })
            }
            said?.let {
                Gap(6)
                Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textHi,
                    modifier = Modifier.liveStatus())
            }
        }
    }
}
