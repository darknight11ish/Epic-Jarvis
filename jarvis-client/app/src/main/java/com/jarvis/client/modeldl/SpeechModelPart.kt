package com.jarvis.client.modeldl

import androidx.compose.foundation.layout.Column
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.theme.LocalChrome

/**
 * The speech model's lines inside "Hear me on this phone while my PC is off"
 * on the Local AI screen, shown while Atlas's speech model is the chosen
 * engine: whether its files are here, a Download button (the owner's tap is
 * the only thing that starts it), progress with Cancel, and Remove.
 */
@Composable
fun SpeechModelPart() {
    val context = LocalContext.current
    // The phone's Offline switch: while on, a tap asks "Allow this once" first (offline/PhoneOffline.kt).
    val offlineGate = com.jarvis.client.offline.rememberOfflineGate()
    val chrome = LocalChrome.current
    val state by SpeechModelDownload.state.collectAsState()
    val settingsChanges by ModelDownloadSettings.changes.collectAsState()
    val wifiOnly = remember(settingsChanges) { ModelDownloadAndroid.settings(context).wifiOnly }
    val here = remember(state) { SpeechModelDownload.here(context) }
    val current = state

    Column {
        Gap(8)
        Text(SpeechModelWords.TITLE, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
        Gap(4)
        when {
            current is SpeechModelDownload.State.Downloading -> {
                com.jarvis.client.ui.parts.StatusArt(
                    com.jarvis.client.ui.theme.MotionArea.FILL,
                    size = 32.dp,
                    progress = current.total.takeIf { it > 0 }?.let { current.copied.toFloat() / it },
                )
                Gap(4)
                Text(
                    SpeechModelWords.progress(current.copied, current.total) +
                        current.pace?.words(System.nanoTime() / 1_000_000)?.let { " $it." }.orEmpty(),
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textHi,
                )
                Gap(6)
                Secondary(ModelDownloadWords.CANCEL, onClick = { SpeechModelDownload.cancel() })
            }
            here -> {
                Text(SpeechModelWords.here(), style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
                Gap(6)
                Secondary(SpeechModelWords.REMOVE, onClick = { SpeechModelDownload.remove(context) })
            }
            else -> {
                Text(SpeechModelWords.notHere(), style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
                if (wifiOnly) {
                    Gap(4)
                    Text(SpeechModelWords.WIFI_NOTE, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
                }
                Gap(6)
                Primary(SpeechModelWords.button(), onClick = {
                    offlineGate.run(com.jarvis.client.offline.PhoneOffline.Use.MODEL_DOWNLOAD) { SpeechModelDownload.download(context) }
                })
            }
        }
        val words = when (current) {
            is SpeechModelDownload.State.Done -> current.words
            is SpeechModelDownload.State.Failed -> current.words
            else -> null
        }
        if (words != null) {
            Gap(6)
            Text(words, style = MaterialTheme.typography.bodySmall, color = chrome.textHi)
        }
    }
}
