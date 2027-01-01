package com.jarvis.client.ui.screens

import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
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
