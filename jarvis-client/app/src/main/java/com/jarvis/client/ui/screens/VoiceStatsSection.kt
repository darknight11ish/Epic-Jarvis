package com.jarvis.client.ui.screens

import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.VoiceStats
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * "How Atlas is doing" ([VoiceStats]): the button under the speed lines and
 * the page it opens, as stacked cards. Read when opened; nothing is kept.
 */
@Composable
internal fun VoiceStatsSection(canAct: Boolean) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var open by remember { mutableStateOf(false) }
    var view by remember { mutableStateOf<VoiceStats.View?>(null) }
    var problem by remember { mutableStateOf<String?>(null) }
    var asking by remember { mutableStateOf(false) }

    fun load() {
        scope.launch {
            view = null
            problem = "Reading…"
            val got = JarvisRuntime.voiceStats()
            view = got.first
            problem = got.second
        }
    }

    Quiet(if (open) "Close: ${VoiceStats.BUTTON}" else VoiceStats.BUTTON, onClick = {
        open = !open
        if (open) load()
    })
    if (!open) return

    problem?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textMid) }
    val v = view ?: return
    v.recording?.let { r ->
        val state = if (r.waiting) VoiceStats.WAITING else if (r.on) VoiceStats.ON else VoiceStats.OFF
        Text(state, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
        Gap(4)
        Text(r.explain, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        if (!r.waiting) {
            Quiet(if (r.on) VoiceStats.TURN_OFF else VoiceStats.TURN_ON, enabled = canAct || r.on, onClick = {
                scope.launch {
                    val said = JarvisRuntime.setUsageRecording(!r.on)
                    view = JarvisRuntime.voiceStats().first
                    problem = said
                }
            })
        }
        Gap(8)
    }
    Text(v.sentence, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
    Gap(6)
    Plate {
        Text("Last 7 days / the 7 days before", style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
        v.figures.forEach {
            Gap(4)
            Text("${it.label}: ${it.now} / ${it.before}", style = MaterialTheme.typography.bodySmall, color = chrome.textHi)
        }
    }
    v.cards.forEach { card ->
        Gap(8)
        Plate {
            Text(card.title, style = MaterialTheme.typography.labelMedium, color = chrome.textMid)
            card.lines.forEach {
                Gap(4)
                Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textHi)
            }
        }
    }
    Gap(6)
    v.footer.forEach {
        Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
        Gap(4)
    }
    Quiet("Delete the timing history", enabled = canAct, color = chrome.textMid, onClick = { asking = true })
    if (asking) {
        AlertDialog(
            onDismissRequest = { asking = false },
            text = { Text(VoiceStats.DELETE_ASK) },
            confirmButton = {
                TextButton(onClick = {
                    asking = false
                    scope.launch {
                        problem = JarvisRuntime.deleteVoiceStats()
                        view = JarvisRuntime.voiceStats().first
                    }
                }) { Text("Delete") }
            },
            dismissButton = { TextButton(onClick = { asking = false }) { Text("Cancel") } },
        )
    }
}

private const val NOTICE_TRIES = 5
private const val NOTICE_RETRY_MS = 5_000L

/**
 * Says once, after pairing (and once to a phone paired before), that nothing
 * is recorded unless the owner turns it on. Defaults to off; "Not now" leaves
 * it off. [wait] while a card is on screen.
 */
@Composable
internal fun UsageHistoryNoticeHost(wait: Boolean) {
    var notice by remember { mutableStateOf<VoiceStats.Recording?>(null) }
    val scope = rememberCoroutineScope()
    LaunchedEffect(Unit) {
        repeat(NOTICE_TRIES) {
            if (JarvisRuntime.settings.usageNoticeSeen) return@LaunchedEffect
            if (JarvisRuntime.isPaired()) {
                val r = JarvisRuntime.usageRecording()
                if (r != null) {
                    // Already on: the owner has chosen, so there is nothing to tell.
                    if (r.on) JarvisRuntime.settings.usageNoticeSeen = true else notice = r
                    return@LaunchedEffect
                }
            }
            delay(NOTICE_RETRY_MS)
        }
    }
    val r = notice ?: return
    if (wait) return
    LaunchedEffect(r) { JarvisRuntime.settings.usageNoticeSeen = true }
    AlertDialog(
        onDismissRequest = { notice = null },
        title = { Text(VoiceStats.NOTICE_TITLE) },
        text = { Text(r.explain + " " + VoiceStats.NOTICE_WHERE) },
        confirmButton = { TextButton(onClick = { notice = null }) { Text("Not now") } },
        dismissButton = {
            TextButton(onClick = {
                notice = null
                scope.launch { JarvisRuntime.setUsageRecording(true) }
            }) { Text("Turn on") }
        },
    )
}

/** This phone's own wake word counts: off until turned on, off at once. */
@Composable
internal fun WakeCountingSwitch() {
    var on by remember { mutableStateOf(JarvisRuntime.settings.wakeCountingOn) }
    var asking by remember { mutableStateOf(false) }
    Quiet(
        if (on) "Stop counting how often it hears you" else "Count how often it hears you",
        onClick = {
            if (on) {
                JarvisRuntime.settings.wakeCountingOn = false
                on = false
            } else {
                asking = true
            }
        },
    )
    if (asking) {
        AlertDialog(
            onDismissRequest = { asking = false },
            text = { Text(VoiceStats.WAKE_COUNT_ASK) },
            confirmButton = {
                TextButton(onClick = {
                    asking = false
                    JarvisRuntime.settings.wakeCountingOn = true
                    on = true
                }) { Text("Turn on") }
            },
            dismissButton = { TextButton(onClick = { asking = false }) { Text("Cancel") } },
        )
    }
}
