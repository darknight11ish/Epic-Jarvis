package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.DayCounters
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.TextInput
import com.jarvis.client.ui.parts.Toggle
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/**
 * "Day counters" on Brain ([DayCounters], backend/jarvis_day_counters.py,
 * 2026-12-12) - beside Habits, matching the desktop's Brain -> Work.
 *
 * Each counter shows its number of days and the day it counts from or to, with
 * Start again (count-up only), a milestone-note switch and Remove (which asks
 * first, because a removed count cannot be brought back). A new counter takes a
 * name, the kind and an optional day. No score, no streak word, no approval
 * card; every change is held on a stale link ([canAct]). While "Hide memory
 * lists and chat history" is on, each counter's name is blanked and the new
 * counter field is not offered.
 */
@Composable
internal fun DayCountersSection(canAct: Boolean, privateHidden: Boolean) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var reads by remember { mutableIntStateOf(0) }
    var view by remember { mutableStateOf<DayCounters.View?>(null) }
    var unread by remember { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }
    var name by remember { mutableStateOf("") }
    var mode by remember { mutableStateOf("since") }
    var day by remember { mutableStateOf("") }
    var removing by remember { mutableStateOf<DayCounters.Counter?>(null) }

    LaunchedEffect(reads) {
        val v = JarvisRuntime.countersView()
        view = v
        unread = v == null
    }

    fun act(block: suspend () -> Unit) {
        if (!canAct || busy) return
        busy = true
        said = null
        scope.launch {
            try { block() } finally {
                busy = false
                reads += 1
            }
        }
    }

    Section(DayCounters.TITLE, trailing = { Quiet("Refresh", onClick = { reads += 1 }) }) {
        Plate {
            Text(DayCounters.UNDER, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            Gap(6)
            val v = view
            when {
                v == null && unread -> Text(DayCounters.MISSING, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                v == null -> Text("Reading…", style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
                else -> {
                    if (v.fileUnreadable) {
                        Text(
                            "Your PC could not read its saved counters, so it is keeping the file as it is and changing nothing.",
                            style = MaterialTheme.typography.bodySmall, color = chrome.warnInk,
                        )
                    }
                    if (v.counters.isEmpty()) {
                        Text(DayCounters.EMPTY, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                    }
                    v.counters.forEach { c ->
                        Gap(10)
                        val (big, under) = DayCounters.headline(c)
                        Text(DayCounters.nameOf(c, privateHidden), style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                        Text(big, style = MaterialTheme.typography.titleLarge, color = chrome.textHi)
                        Text(under, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                        DayCounters.runsWords(c)?.let {
                            Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                        }
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(12.dp),
                        ) {
                            if (c.mode == "since") {
                                Quiet("Start again", enabled = canAct && !busy, onClick = {
                                    act { said = JarvisRuntime.counterReset(c.id).second }
                                })
                            }
                            Quiet("Remove", color = chrome.textMid, enabled = canAct && !busy, onClick = { removing = c })
                        }
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text("Milestone notes", style = MaterialTheme.typography.bodySmall,
                                color = chrome.textMid, modifier = Modifier.weight(1f))
                            Toggle(
                                checked = c.milestones,
                                enabled = canAct && !busy,
                                onCheckedChange = { on -> act { said = JarvisRuntime.counterMilestones(c.id, on).second } },
                            )
                        }
                    }
                    if (!privateHidden && v.counters.size < v.max) {
                        Gap(12)
                        Text("New counter", style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
                        Row {
                            DayCounters.MODES.forEach { m ->
                                val chosen = m.id == mode
                                Quiet(
                                    if (chosen) "[${m.label}]" else m.label,
                                    color = if (chosen) chrome.okInk else chrome.textLo,
                                    onClick = { mode = m.id },
                                )
                            }
                        }
                        TextInput(name, { name = it.take(80) }, label = "Name, like no soda or trip to Japan")
                        TextInput(
                            day, { day = it.take(10) },
                            label = if (mode == "since") "From (YYYY-MM-DD, empty for today)" else "Until (YYYY-MM-DD)",
                            placeholder = "2027-03-05",
                        )
                        val dayOk = (day.isBlank() && mode == "since") || DayCounters.cleanDay(day) != null
                        Primary(
                            "Add counter",
                            enabled = canAct && !busy && name.isNotBlank() && dayOk,
                            busy = busy,
                            onClick = {
                                val n = name
                                val d = day
                                val k = mode
                                act {
                                    val (ok, s) = JarvisRuntime.counterCreate(n, k, d.ifBlank { null }, true)
                                    said = s
                                    if (ok) { name = ""; day = "" }
                                }
                            },
                        )
                    }
                }
            }
            said?.let {
                Gap(4)
                Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textMid,
                    modifier = Modifier.liveStatus())
            }
        }
    }

    removing?.let { c ->
        AlertDialog(
            onDismissRequest = { removing = null },
            title = { Text("Remove ${DayCounters.nameOf(c, privateHidden)}?") },
            text = { Text(DayCounters.REMOVE_ASK) },
            confirmButton = {
                TextButton(onClick = {
                    removing = null
                    act { said = JarvisRuntime.counterRemove(c.id).second }
                }) { Text("Remove it") }
            },
            dismissButton = { TextButton(onClick = { removing = null }) { Text("Keep it") } },
        )
    }
}
