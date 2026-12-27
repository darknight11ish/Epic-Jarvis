package com.jarvis.client.modeldl

import androidx.compose.foundation.layout.Column
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.ui.platform.LocalContext
import com.jarvis.client.localai.DeviceTiersAndroid
import com.jarvis.client.localai.ModelStoreAndroid
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

/**
 * The "Recommended models" plate on the Local AI screen: the two fixed
 * suggestions in [RecommendedModels], each with one Download button that
 * shows its size. A tap runs the same size and fit check as a pasted link and
 * downloads straight after when it fits ([ModelDownloadAndroid.getRecommended]).
 * Progress, cancel and the result show in the "Get a model from a link" plate
 * below, which reads the same download state.
 */
@Composable
fun RecommendedModelsPlate(enabled: Boolean, refresh: Long) {
    val context = LocalContext.current
    // The phone's Offline switch: while on, a tap asks "Allow this once" first (offline/PhoneOffline.kt).
    val offlineGate = com.jarvis.client.offline.rememberOfflineGate()
    val chrome = LocalChrome.current
    val state by ModelDownloadAndroid.state.collectAsState()
    val tier = remember(context) { DeviceTiersAndroid.read(context) }
    // Re-read the folder only when a download lands, not on every progress tick.
    val landed = (state as? ModelDownloadAndroid.State.Done)?.name
    val onPhone by produceState(initialValue = emptyList<String>(), refresh, landed) {
        value = withContext(Dispatchers.IO) {
            runCatching { ModelStoreAndroid.forApp(context).list().map { it.name } }.getOrDefault(emptyList())
        }
    }
    val running = state is ModelDownloadAndroid.State.Downloading || state == ModelDownloadAndroid.State.Checking

    Plate {
        Column {
            Text(RecommendedModelWords.TITLE, style = MaterialTheme.typography.bodyLarge, color = chrome.textHi)
            Gap(4)
            Text(RecommendedModelWords.HELP, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            for (row in RecommendedModels.rows(tier.maxModelBytes, onPhone)) {
                Gap(10)
                Text(row.entry.title, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                Text(row.entry.line, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                Text(
                    RecommendedModelWords.licenceLine(row.entry),
                    style = MaterialTheme.typography.labelSmall,
                    color = chrome.textMid,
                )
                Gap(4)
                when (row) {
                    is RecommendedModels.Row.Get -> Primary(
                        RecommendedModelWords.button(row.entry),
                        enabled = enabled && !running,
                        onClick = {
                            offlineGate.run(com.jarvis.client.offline.PhoneOffline.Use.MODEL_DOWNLOAD) {
                                ModelDownloadAndroid.getRecommended(context, row.entry)
                            }
                        },
                    )
                    is RecommendedModels.Row.Here -> Text(
                        RecommendedModelWords.HERE,
                        style = MaterialTheme.typography.bodySmall,
                        color = chrome.textHi,
                    )
                    is RecommendedModels.Row.TooBig -> Text(
                        RecommendedModelWords.tooBig(row.entry, tier.maxModelBytes),
                        style = MaterialTheme.typography.bodySmall,
                        color = chrome.textMid,
                    )
                }
            }
        }
    }
}
