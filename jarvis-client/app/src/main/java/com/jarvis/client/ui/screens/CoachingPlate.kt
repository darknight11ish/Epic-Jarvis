package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Row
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
import com.jarvis.client.net.ApiError
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.Coaching
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/**
 * "Coaching" ([Coaching], backend/jarvis_coaching.py): the push dial (Off,
 * Gentle, Firm) and the pause for every habit and goal nudge, in the PC's own
 * words - the same control the desktop's Settings -> Coaching card shows. It is
 * drawn inside "How Atlas talks" (no row of its own; "open coaching settings"
 * lands there through OpenPlace). Each tap posts ONE change and the plate is
 * re-read from the PC, so what is drawn is the PC's value, never the tap. No
 * approval card, but held on a stale link like every other change ([canAct]).
 */
@Composable
internal fun CoachingSection(canAct: Boolean = false) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var reads by remember { mutableIntStateOf(0) }
    var view by remember { mutableStateOf<Coaching.View?>(null) }
    var readError by remember { mutableStateOf<String?>(null) }
    var missing by remember { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(reads) {
        when (val r = JarvisRuntime.coaching()) {
            is ApiResult.Ok -> {
                view = Coaching.view(r.value)
                readError = null
                missing = false
            }
            is ApiResult.Failed -> {
                // An older PC has no such route: say so once, in words.
                missing = r.error is ApiError.NotFound || r.error is ApiError.NotAvailable
                readError = JarvisRuntime.noticeFor(r.error)
            }
        }
    }

    fun send(body: String?) {
        busy = true
        said = Coaching.ASKING
        scope.launch {
            try {
                said = JarvisRuntime.setCoaching(body)
            } finally {
                busy = false
                reads += 1
            }
        }
    }

    Section(Coaching.TITLE, trailing = { Quiet("Refresh", onClick = { reads += 1 }) }) {
        Plate {
            Text(Coaching.DETAIL, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            Gap(6)
            val v = view
            when {
                missing -> Text(Coaching.MISSING, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                v == null && readError != null -> Text(
                    "Couldn't read it: ${readError.orEmpty()}",
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.warnInk,
                )
                v == null -> Text("Reading…", style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
                !v.available -> Text(Coaching.UNREAD, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                else -> {
                    v.status?.let {
                        Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textHi)
                        Gap(6)
                    }
                    v.choices.forEach { choice ->
                        val chosen = choice.id == v.push
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            // "(in use)" as well as the colour: not by colour alone.
                            Text(
                                if (chosen) "${choice.label} (in use)" else choice.label,
                                style = MaterialTheme.typography.bodySmall,
                                color = if (chosen) chrome.okInk else chrome.textMid,
                                modifier = Modifier.weight(1f),
                            )
                            if (!chosen) {
                                Quiet(
                                    "Use this",
                                    enabled = canAct && !busy,
                                    onClick = { send(Coaching.pushBody(v, choice.id)) },
                                )
                            }
                        }
                    }
                    Gap(8)
                    Text(Coaching.PAUSE_TITLE, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
                    if (v.paused) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text(
                                v.pausedUntil?.let { "Paused through $it." } ?: "Paused until you turn it back on.",
                                style = MaterialTheme.typography.bodySmall,
                                color = chrome.okInk,
                                modifier = Modifier.weight(1f),
                            )
                            Quiet(
                                "Turn coaching back on",
                                enabled = canAct && !busy,
                                onClick = { send(Coaching.RESUME_BODY) },
                            )
                        }
                    } else {
                        Coaching.PAUSE_DAYS.forEach { days ->
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text(
                                    Coaching.pauseLabel(days),
                                    style = MaterialTheme.typography.bodySmall,
                                    color = chrome.textMid,
                                    modifier = Modifier.weight(1f),
                                )
                                Quiet(
                                    "Pause",
                                    enabled = canAct && !busy,
                                    onClick = { send(Coaching.pauseBody(v, days)) },
                                )
                            }
                        }
                    }
                }
            }
            said?.let {
                Gap(4)
                Text(
                    it,
                    style = MaterialTheme.typography.labelSmall,
                    color = chrome.textMid,
                    modifier = Modifier.liveStatus(),
                )
            }
        }
    }
}
