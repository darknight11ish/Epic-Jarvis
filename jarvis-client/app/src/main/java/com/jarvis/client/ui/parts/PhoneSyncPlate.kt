package com.jarvis.client.ui.parts

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.offline.PhoneSyncList
import com.jarvis.client.offline.PhoneSyncWords
import com.jarvis.client.ui.theme.LocalChrome

/**
 * What is waiting to go to the PC, and the one "what synced" line after it
 * went (2026-12-27, `offline/PhoneSync.kt`). Draws nothing when there is
 * neither. A note the owner said no to on the PC, or one that may already be
 * there, is listed with "Try again"; anything else waits its turn by itself.
 */
@Composable
fun PhoneSyncPlate(canSend: Boolean) {
    val state by JarvisRuntime.phoneSync.state.collectAsState()
    if (state.items.isEmpty() && state.summary == null) return
    val chrome = LocalChrome.current
    Column(Modifier.fillMaxWidth().padding(bottom = 6.dp)) {
        state.summary?.let { line ->
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text(
                    line,
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textHi,
                    modifier = Modifier.weight(1f),
                )
                Quiet(PhoneSyncWords.OK, color = chrome.textMid, onClick = { JarvisRuntime.phoneSync.dismissSummary() })
            }
        }
        val waiting = state.items.filter { it.held == null }
        if (waiting.isNotEmpty()) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text(
                    PhoneSyncWords.waiting(waiting.map { it.kind }),
                    style = MaterialTheme.typography.labelMedium,
                    color = chrome.textMid,
                    modifier = Modifier.weight(1f),
                )
                Quiet(
                    PhoneSyncWords.SEND_NOW,
                    enabled = canSend,
                    color = chrome.textMid,
                    onClick = { JarvisRuntime.kickPhoneSync(byTap = true) },
                )
            }
        }
        val held = state.items.filter { it.held != null }
        if (held.any { it.held == PhoneSyncList.OTHER_PC }) {
            Quiet(
                PhoneSyncWords.SEND_HERE,
                enabled = canSend,
                color = chrome.textMid,
                onClick = {
                    JarvisRuntime.phoneSync.sendHeldHere()
                    JarvisRuntime.kickPhoneSync(byTap = true)
                },
            )
        }
        if (held.isNotEmpty()) HeldItems(held)
    }
}

@Composable
private fun HeldItems(held: List<PhoneSyncList.Item>) {
    val chrome = LocalChrome.current
    Column(Modifier.fillMaxWidth().heightIn(max = 132.dp).verticalScroll(rememberScrollState())) {
        held.forEach { item ->
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text(
                        item.text.ifBlank { item.kind },
                        style = MaterialTheme.typography.bodySmall,
                        color = chrome.textHi,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                    item.why?.let {
                        Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                    }
                }
                if (item.held == "refused" || item.held == "unsure") {
                    Quiet(
                        PhoneSyncWords.TRY_AGAIN,
                        color = chrome.textMid,
                        onClick = {
                            JarvisRuntime.phoneSync.tryAgain(item.id)
                            JarvisRuntime.kickPhoneSync(byTap = true)
                        },
                    )
                }
                Quiet(
                    PhoneSyncWords.DONT_SEND,
                    color = chrome.textLo,
                    onClick = { JarvisRuntime.phoneSync.forget(item.id) },
                )
            }
        }
    }
}
