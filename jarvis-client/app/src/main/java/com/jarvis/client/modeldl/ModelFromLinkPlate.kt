package com.jarvis.client.modeldl

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.TextInput
import com.jarvis.client.ui.parts.Toggle
import com.jarvis.client.ui.theme.LocalChrome

/**
 * The "Get a model from a link" plate on the Local AI screen: a link, an
 * optional fingerprint, Check size, then (only if it fits) the owner's tap to
 * fetch it. [onLanded] runs once a model has been kept, so the screen's list
 * re-reads the folder.
 */
@Composable
fun ModelFromLinkPlate(enabled: Boolean, onLanded: () -> Unit) {
    val context = LocalContext.current
    // The phone's Offline switch: while on, a tap asks "Allow this once" first (offline/PhoneOffline.kt).
    val offlineGate = com.jarvis.client.offline.rememberOfflineGate()
    val chrome = LocalChrome.current
    val state by ModelDownloadAndroid.state.collectAsState()
    val settingsChanges by ModelDownloadSettings.changes.collectAsState()
    val settings = remember(context) { ModelDownloadAndroid.settings(context) }
    val wifiOnly = remember(settingsChanges) { settings.wifiOnly }
    var link by rememberSaveable { mutableStateOf("") }
    var fingerprint by rememberSaveable { mutableStateOf("") }

    // A suggestion's own button shows its own progress (RecommendedModelsPlate).
    val about by ModelDownloadAndroid.link.collectAsState()
    val suggested = RecommendedModels.ALL.any { it.link == about }
    val current = if (suggested) ModelDownloadAndroid.State.Idle else state
    LaunchedEffect(state) {
        if (state is ModelDownloadAndroid.State.Done) onLanded()
    }
    val running = state is ModelDownloadAndroid.State.Downloading || state == ModelDownloadAndroid.State.Checking

    Plate {
        Column {
            Text(ModelDownloadWords.TITLE, style = MaterialTheme.typography.bodyLarge, color = chrome.textHi)
            Gap(4)
            Text(ModelDownloadWords.HELP, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            Gap(10)
            TextInput(
                value = link,
                onValueChange = {
                    link = it
                    ModelDownloadAndroid.reset()
                },
                placeholder = ModelDownloadWords.LINK_HINT,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
            )
            Gap(6)
            TextInput(
                value = fingerprint,
                onValueChange = {
                    fingerprint = it
                    ModelDownloadAndroid.reset()
                },
                placeholder = ModelDownloadWords.SHA_HINT,
                supportingText = ModelDownloadWords.SHA_HELP,
            )
            Gap(10)
            when (current) {
                is ModelDownloadAndroid.State.Downloading -> DownloadProgress(current)
                is ModelDownloadAndroid.State.Checked -> {
                    Text(current.words, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                    if (current.fingerprint == null) {
                        Gap(4)
                        Text(ModelDownloadWords.UNCHECKED, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
                    }
                    Gap(6)
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Primary(
                            ModelDownloadWords.DOWNLOAD,
                            enabled = enabled,
                            // The check already took this download's "allow this once".
                            onClick = { ModelDownloadAndroid.download(context) },
                        )
                    }
                }
                else -> {
                    Primary(
                        ModelDownloadWords.CHECK,
                        enabled = enabled && !running && link.isNotBlank(),
                        busy = current == ModelDownloadAndroid.State.Checking,
                        onClick = {
                            offlineGate.run(com.jarvis.client.offline.PhoneOffline.Use.MODEL_DOWNLOAD) {
                                ModelDownloadAndroid.check(context, link, fingerprint)
                            }
                        },
                    )
                    when (current) {
                        is ModelDownloadAndroid.State.Failed -> {
                            Gap(6)
                            Text(current.words, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                        }
                        is ModelDownloadAndroid.State.Done -> {
                            Gap(6)
                            Text(current.words, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                        }
                        else -> Unit
                    }
                }
            }
            Gap(10)
            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
                Column(Modifier.weight(1f)) {
                    Text(ModelDownloadWords.WIFI_LABEL, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                    Text(ModelDownloadWords.WIFI_DETAIL, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
                }
                Toggle(
                    checked = wifiOnly,
                    enabled = !running,
                    onCheckedChange = { on -> settings.wifiOnly = on },
                )
            }
        }
    }
}

/** The bar, the amount with speed and time left, and Cancel: under the button that started it. */
@Composable
internal fun DownloadProgress(current: ModelDownloadAndroid.State.Downloading) {
    val chrome = LocalChrome.current
    com.jarvis.client.ui.parts.StatusArt(
        com.jarvis.client.ui.theme.MotionArea.FILL,
        size = 32.dp,
        progress = current.total?.takeIf { it > 0 }?.let { current.copied.toFloat() / it },
    )
    Gap(4)
    Text(
        ModelDownloadWords.progressWithPace(current.copied, current.total, current.pace),
        style = MaterialTheme.typography.bodyMedium,
        color = chrome.textHi,
    )
    Gap(6)
    Secondary(ModelDownloadWords.CANCEL, onClick = { ModelDownloadAndroid.cancel() })
}
