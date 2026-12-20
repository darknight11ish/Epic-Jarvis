package com.jarvis.client.localai

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Toggle
import com.jarvis.client.ui.theme.LocalChrome

/**
 * "While your PC is connected" on the Local AI screen: the two switches of
 * [ConnectedHelpSettings], both off until the owner turns them on. Turning
 * "Keep my key facts on this phone" off deletes the copy at once.
 */
@Composable
fun ConnectedHelpPlate() {
    val context = LocalContext.current
    val chrome = LocalChrome.current
    val changes by ConnectedHelpSettings.changes.collectAsState()
    val settings = remember(context) { ConnectedHelpSettings(SharedPrefsLocalAiFlags(context)) }
    val factsOn = remember(changes) { settings.keyFacts }
    val quickOn = remember(changes) { settings.quickAnswers }
    val kept = remember(changes) { if (factsOn) runCatching { KeyFactsStore(context).load().size }.getOrDefault(0) else 0 }

    Plate {
        Column {
            Text(ConnectedHelpWords.TITLE, style = MaterialTheme.typography.bodyLarge, color = chrome.textHi)
            Gap(4)
            Text(ConnectedHelpWords.HELP, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            Gap(10)
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text(ConnectedHelpWords.FACTS_LABEL, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                    Text(
                        if (factsOn) ConnectedHelpWords.FACTS_ON else ConnectedHelpWords.FACTS_OFF,
                        style = MaterialTheme.typography.labelSmall,
                        color = chrome.textMid,
                    )
                    if (factsOn) {
                        Text(ConnectedHelpWords.factsCount(kept), style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
                    }
                }
                Toggle(
                    checked = factsOn,
                    enabled = true,
                    onCheckedChange = { on -> com.jarvis.client.JarvisRuntime.setKeyFacts(on) },
                )
            }
            Gap(10)
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text(ConnectedHelpWords.QUICK_LABEL, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                    Text(
                        if (quickOn) ConnectedHelpWords.QUICK_ON else ConnectedHelpWords.QUICK_OFF,
                        style = MaterialTheme.typography.labelSmall,
                        color = chrome.textMid,
                    )
                }
                Toggle(
                    checked = quickOn,
                    enabled = true,
                    onCheckedChange = { on -> com.jarvis.client.JarvisRuntime.setQuickAnswers(on) },
                )
            }
        }
    }
}
