package com.jarvis.client.cloud

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.TextInput
import com.jarvis.client.ui.parts.Toggle
import com.jarvis.client.ui.theme.LocalChrome

/**
 * "Free cloud when your PC is off" on the Local AI screen: the switch (off
 * until the owner turns it on), the first-use question of which answers first
 * (asked once, kept as a setting, changeable here), and one key box per free
 * service. A key is masked as it is typed and never shown again.
 */
@Composable
fun PhoneCloudPlate() {
    val context = LocalContext.current
    val chrome = LocalChrome.current
    val changes by PhoneCloudSettings.changes.collectAsState()
    val keysChanged by PhoneCloudAndroid.keysChanged.collectAsState()
    val settings = remember(context) { PhoneCloudAndroid.settings(context) }
    val on = remember(changes) { settings.enabled }
    val asked = remember(changes) { settings.firstAsked }
    val cloudFirst = remember(changes) { settings.cloudFirst }
    val typed = remember { mutableStateMapOf<String, String>() }

    Plate {
        Column {
            Text(CloudWords.TITLE, style = MaterialTheme.typography.bodyLarge, color = chrome.textHi)
            Gap(4)
            Text(CloudWords.HELP, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            Gap(10)
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text(CloudWords.SWITCH, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                    Text(
                        if (on) CloudWords.SWITCH_ON else CloudWords.SWITCH_OFF,
                        style = MaterialTheme.typography.labelSmall,
                        color = chrome.textMid,
                    )
                }
                Toggle(checked = on, onCheckedChange = { PhoneCloudAndroid.setEnabled(context, it) })
            }
            if (on) {
                Gap(12)
                Text(CloudWords.FIRST_QUESTION, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                if (asked) {
                    Text(
                        if (cloudFirst) CloudWords.FIRST_CHOSEN_CLOUD else CloudWords.FIRST_CHOSEN_PHONE,
                        style = MaterialTheme.typography.labelSmall,
                        color = chrome.textMid,
                    )
                }
                Gap(4)
                Choice(CloudWords.FIRST_PHONE, CloudWords.FIRST_PHONE_WHY, picked = asked && !cloudFirst) {
                    settings.setCloudFirst(false)
                }
                Choice(CloudWords.FIRST_CLOUD, CloudWords.FIRST_CLOUD_WHY, picked = asked && cloudFirst) {
                    settings.setCloudFirst(true)
                }
                Gap(12)
                Text(CloudWords.KEYS_TITLE, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                for (route in CloudRoutes.ALL) {
                    val has = remember(keysChanged, route.id) { PhoneCloudAndroid.hasKey(context, route.id) }
                    Gap(8)
                    Text(route.name, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                    Text(CloudWords.keyFrom(route), style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
                    Text(
                        when {
                            !has -> CloudWords.KEY_NONE
                            PhoneCloudAndroid.keyRefused(route.id) -> CloudWords.KEY_REFUSED
                            else -> CloudWords.KEY_SAVED
                        },
                        style = MaterialTheme.typography.labelSmall,
                        color = chrome.textMid,
                    )
                    Gap(4)
                    TextInput(
                        value = typed[route.id].orEmpty(),
                        onValueChange = { typed[route.id] = it },
                        placeholder = CloudWords.KEY_HINT,
                        password = true,
                    )
                    Row {
                        Secondary(
                            CloudWords.SAVE,
                            enabled = typed[route.id].orEmpty().isNotBlank(),
                            onClick = {
                                PhoneCloudAndroid.saveKey(context, route.id, typed[route.id].orEmpty())
                                typed[route.id] = ""
                            },
                        )
                        if (has) {
                            Quiet(CloudWords.REMOVE, color = chrome.textMid) { PhoneCloudAndroid.removeKey(context, route.id) }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun Choice(label: String, why: String, picked: Boolean, onPick: () -> Unit) {
    val chrome = LocalChrome.current
    Column {
        Quiet(if (picked) "✓ $label" else label, onClick = onPick)
        Text(why, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
    }
}
