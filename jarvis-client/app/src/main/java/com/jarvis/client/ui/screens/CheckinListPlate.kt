package com.jarvis.client.ui.screens

import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.CheckinList
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * Check-ins you write yourself - the desktop's Settings card, here on Brain ([CheckinList]).
 *
 * The phone keeps no copy of the list. It shows what the PC says, and each button
 * sends ONE change. "Turn on…" only asks (one approval card on the PC); "Turn off"
 * is at once. While a card waits the card re-reads every few seconds, so it never
 * shows "on" over a card nobody has answered.
 */
@Composable
internal fun CheckinListPlate() {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var view by remember { mutableStateOf<CheckinList.View?>(null) }
    var read by remember { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }
    var draft by remember { mutableStateOf("") }

    LaunchedEffect(Unit) {
        view = JarvisRuntime.checkinListView()
        read = true
    }
    val waiting = view?.waiting == true
    LaunchedEffect(waiting) {
        while (waiting) {
            delay(4000)
            view = JarvisRuntime.checkinListView()
        }
    }

    fun send(body: String) {
        busy = true
        scope.launch {
            said = JarvisRuntime.changeCheckinList(body)
            view = JarvisRuntime.checkinListView()
            busy = false
        }
    }

    Section("Check-ins you write yourself") {
        Plate {
            Text(CheckinList.ABOUT, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            Gap(8)
            val v = view
            if (v == null) {
                Text(
                    if (read) "Your PC's Atlas has no check-in list to show here yet." else "Reading…",
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textLo,
                )
            } else {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Text(v.stateLabel, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi,
                        modifier = Modifier.weight(1f))
                    Quiet(v.buttonLabel, enabled = !busy && v.canToggle, onClick = {
                        send(CheckinList.enabledBody(!v.enabled))
                    })
                }
                Gap(6)
                Text("How often", style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                // Eight choices are wider than a narrow phone, so the row scrolls sideways.
                Row(
                    Modifier.horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(4.dp),
                ) {
                    v.everyChoices.forEach { h ->
                        val label = if (h == v.everyHours) "• ${h}h" else "${h}h"
                        Quiet(label, enabled = !busy && h != v.everyHours, onClick = {
                            send(CheckinList.everyBody(h))
                        })
                    }
                }
                Gap(6)
                Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    if (v.items.isEmpty()) {
                        Text("Nothing on the list yet.", style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
                    }
                    v.items.forEach { item ->
                        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                            Column(Modifier.weight(1f)) {
                                Text(item.text, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                                if (item.what.isNotEmpty()) {
                                    Text(item.what, style = MaterialTheme.typography.labelSmall,
                                        color = if (item.canCheck) chrome.textLo else chrome.warnInk)
                                }
                            }
                            Quiet("Remove", enabled = !busy, onClick = { send(CheckinList.removeBody(item.id)) })
                        }
                    }
                }
                Gap(6)
                OutlinedTextField(
                    value = draft,
                    onValueChange = { draft = it.take(CheckinList.MAX_TEXT) },
                    label = { Text("Something for Atlas to check") },
                    placeholder = { Text("email from Sam") },
                    singleLine = true,
                    enabled = !busy,
                    modifier = Modifier.fillMaxWidth(),
                )
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Quiet("Add", enabled = !busy && draft.isNotBlank(), onClick = {
                        val text = draft.trim()
                        draft = ""
                        send(CheckinList.addBody(text))
                    })
                    Quiet("Check now", enabled = !busy, onClick = { send(CheckinList.runBody()) })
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
