package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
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
import com.jarvis.client.net.LockSettings
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * Lock private files - the desktop's Settings line, here on Brain ([LockSettings]).
 *
 * The phone holds none of these files. It lists the PC's six private files with
 * the PC's own words and ONE button each, "Lock…" or "Unlock…". A tap only ASKS:
 * the PC raises an approval card and nothing changes unless a person says yes (and
 * then only at the next start of Atlas). While a card waits the list re-reads every
 * few seconds, so it never shows "locked" over a card nobody has answered.
 */
@Composable
internal fun LockFilesPlate() {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var view by remember { mutableStateOf<LockSettings.View?>(null) }
    var read by remember { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }
    var tick by remember { mutableStateOf(0) }

    LaunchedEffect(tick) {
        view = JarvisRuntime.lockView()
        read = true
    }
    // A card may be waiting: look again every 4 s while one is, until the PC answers.
    val waiting = view?.files?.any { it.said.startsWith("Waiting") } == true
    LaunchedEffect(waiting) {
        while (waiting) {
            delay(4000)
            view = JarvisRuntime.lockView()
        }
    }

    Section("Lock private files") {
        Plate {
            Text(
                "Scrambles one of Atlas's private files so nobody who copies it off the PC can read it.",
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textLo,
            )
            Text(LockSettings.ASK_NOTE, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            Gap(8)
            val v = view
            if (v == null) {
                Text(
                    if (read) "Your PC's Atlas has no file lock to show here yet." else "Reading…",
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textLo,
                )
            } else {
                if (v.libraryMissing) {
                    Text(LockSettings.LIBRARY_MISSING, style = MaterialTheme.typography.bodySmall, color = chrome.warnInk)
                    Gap(6)
                }
                v.notes.forEach { note ->
                    Text(note, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                    Gap(6)
                }
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    v.files.forEach { f ->
                        Column(Modifier.fillMaxWidth()) {
                            Text("${f.title} – ${f.stateLabel}", style = MaterialTheme.typography.bodyMedium,
                                color = chrome.textHi)
                            if (f.said.isNotEmpty()) {
                                Text(f.said, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                            }
                            Quiet(f.buttonLabel, enabled = !busy && f.canAct, onClick = {
                                busy = true
                                scope.launch {
                                    said = JarvisRuntime.requestLockChange(f.id, f.title, f.change)
                                    view = JarvisRuntime.lockView()
                                    busy = false
                                }
                            })
                        }
                    }
                }
            }
            said?.let {
                Gap(6)
                Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textHi,
                    modifier = Modifier.liveStatus())
            }
        }
    }
}
