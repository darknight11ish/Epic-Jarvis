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
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.Routines
import com.jarvis.client.ui.parts.FoldText
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/**
 * "Routines" on the phone's Settings (2026-12-13; [Routines], backend
 * jarvis_routines.py). The "Run routines by name" switch and each routine the
 * owner saved by chat or Atlas Live, with its steps and a Delete. The
 * desktop's half is `settings.html#routines` + `routines-settings.js`, and
 * "turn off running routines by name" or "delete my movie night routine" in
 * chat or Atlas Live changes the same things.
 *
 * Nothing here saves a routine. No change raises a card, so the controls are
 * held only by the link ([canAct]), the prompt coach's shape.
 */
@Composable
internal fun RoutinesSection(canAct: Boolean) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var reads by remember { mutableIntStateOf(0) }
    var view by remember { mutableStateOf<Routines.View?>(null) }
    var missing by remember { mutableStateOf(false) }
    var readError by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }

    fun send(block: suspend () -> String) {
        if (busy) return
        busy = true
        said = null
        scope.launch {
            try {
                said = block()
            } finally {
                busy = false
                reads += 1
            }
        }
    }

    LaunchedEffect(reads) {
        when (val r = JarvisRuntime.routines()) {
            is ApiResult.Ok -> {
                val v = Routines.parse(r.value)
                if (v == null) missing = true else {
                    view = v
                    missing = false
                }
                readError = null
            }
            is ApiResult.Failed -> if (Routines.missing(r.error)) {
                missing = true
                readError = null
            } else {
                readError = JarvisRuntime.noticeFor(r.error)
            }
        }
    }

    Section(Routines.HEADING, trailing = { Quiet("Refresh", onClick = { reads += 1 }) }) {
        Plate {
            FoldText(Routines.NOTE, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
            Gap(8)
            val v = view
            val err = readError
            when {
                missing -> Text(Routines.MISSING, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
                v == null -> Text(
                    if (err != null) "Couldn't read routines: $err" else "Reading…",
                    style = MaterialTheme.typography.bodySmall,
                    color = if (err != null) chrome.warnInk else chrome.textLo,
                )
                else -> {
                    SwitchRow(
                        title = Routines.SWITCH,
                        detail = null,
                        checked = v.enabled,
                        enabled = canAct && !busy,
                        onChange = { want -> send { JarvisRuntime.setRoutinesEnabled(want) } },
                    )
                    if (v.routines.isEmpty()) {
                        Text(Routines.EMPTY, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
                    }
                    for (r in v.routines) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.SpaceBetween,
                        ) {
                            Column(modifier = Modifier.weight(1f)) {
                                Text(r.name, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                                Text(Routines.stepsLine(r), style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
                            }
                            Quiet(
                                "Delete",
                                enabled = canAct && !busy,
                                onClick = { send { JarvisRuntime.deleteRoutine(r.name) } },
                            )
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
