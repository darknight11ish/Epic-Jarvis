package com.jarvis.client.ui.screens

import androidx.compose.runtime.key
import com.jarvis.client.ui.parts.rememberSwitchMove
import com.jarvis.client.ui.parts.chargeSweep
import com.jarvis.client.ui.parts.Toggle
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.selection.toggleable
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
import androidx.compose.ui.semantics.Role
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.SmartMemory
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/**
 * "Smart memory", drawn under the Learning card on Settings ([LearningSection])
 * - the desktop's Settings -> Learning -> Smart memory, and the same route
 * (2026-12-13; backend `jarvis_smart_memory.py`, GET/POST /api/memory/smart).
 *
 * Five switches, each in the PC's own title and detail. One tap is one change,
 * held on a stale link ([JarvisRuntime.setSmartMemory]) and re-read after every
 * write, so the screen shows the PC's truth and never the tap's. It re-reads on
 * the PC's own `smart_memory` event too ([JarvisRuntime.smartMemoryTick]), so a
 * chat or Live sentence reaches an open plate. No approval card either way.
 */
@Composable
internal fun SmartMemoryPlate(canAct: Boolean) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    val tick by JarvisRuntime.smartMemoryTick.collectAsState()
    var reads by remember { mutableIntStateOf(0) }
    var view by remember { mutableStateOf<SmartMemory.View?>(null) }
    var missing by remember { mutableStateOf(false) }
    var readError by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(reads, tick) {
        when (val r = JarvisRuntime.smartMemory()) {
            is ApiResult.Ok -> {
                val v = SmartMemory.parse(r.value)
                if (v == null) missing = true else { view = v; missing = false }
                readError = null
            }
            is ApiResult.Failed -> if (SmartMemory.missing(r.error)) {
                missing = true
                readError = null
            } else {
                readError = JarvisRuntime.noticeFor(r.error)
            }
        }
    }

    fun write(id: String, on: Boolean) {
        if (busy) return
        busy = true
        said = null
        scope.launch {
            try {
                said = JarvisRuntime.setSmartMemory(id, on)
            } finally {
                busy = false
                reads += 1
            }
        }
    }

    Gap(16)
    Text(SmartMemory.TITLE, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
    Gap(4)
    val v = view
    val err = readError
    when {
        missing -> Text(SmartMemory.MISSING, style = MaterialTheme.typography.bodySmall,
            color = chrome.textMid)
        v == null && err != null -> Text("Couldn't read it: $err",
            style = MaterialTheme.typography.bodySmall, color = chrome.warnInk)
        v == null -> Text("Reading…", style = MaterialTheme.typography.bodySmall,
            color = chrome.textLo)
        else -> {
            Text(SmartMemory.DETAIL, style = MaterialTheme.typography.labelSmall,
                color = chrome.textLo)
            for (sw in v.switches) {
                Gap(8)
                val move = key(sw.id) { rememberSwitchMove(sw.on, big = false) }
                Row(
                    Modifier.chargeSweep(move)
                        .fillMaxWidth()
                        .toggleable(
                            value = sw.on,
                            enabled = canAct && !busy,
                            role = Role.Switch,
                            onValueChange = { on -> write(sw.id, on) },
                        ),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text(sw.title, style = MaterialTheme.typography.bodyMedium,
                        color = chrome.textHi, modifier = Modifier.weight(1f))
                    Toggle(
                        checked = sw.on,
                        onCheckedChange = null,
                        enabled = canAct && !busy,
                        move = move,
                    )
                }
                if (sw.detail.isNotBlank()) {
                    Text(sw.detail, style = MaterialTheme.typography.bodySmall,
                        color = chrome.textMid)
                }
            }
            v.tidyNote?.let {
                Gap(6)
                Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.warnInk)
            }
        }
    }
    said?.let {
        Gap(6)
        Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
    }
}
