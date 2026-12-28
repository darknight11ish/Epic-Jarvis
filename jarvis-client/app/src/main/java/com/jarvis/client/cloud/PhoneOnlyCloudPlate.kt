package com.jarvis.client.cloud

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import com.jarvis.client.offline.PhoneOfflineAndroid
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.screens.StoryConfirm
import com.jarvis.client.ui.theme.LocalChrome

/**
 * "Cloud help" for a phone with no PC ([PhoneOnlyCloud]), on the Local AI
 * screen: the level, then the keys. Going down is one tap. Going up to Cloud
 * first asks twice: a sentence of what will be sent, then [ownerCheck] (the
 * fingerprint or PIN).
 */
@Composable
fun PhoneOnlyCloudPlate(ownerCheck: (then: () -> Unit, stopped: (String?) -> Unit) -> Unit) {
    val context = LocalContext.current
    val chrome = LocalChrome.current
    val changes by PhoneOnlyCloudAndroid.changes.collectAsState()
    val keysChanged by PhoneCloudAndroid.keysChanged.collectAsState()
    val level = remember(changes) { PhoneOnlyCloudAndroid.level(context) }
    val offline = remember(changes) { PhoneOfflineAndroid.isOn(context) }
    val hasKey = remember(keysChanged) { CloudRoutes.ALL.any { PhoneCloudAndroid.hasKey(context, it.id) } }
    var confirm by remember { mutableStateOf(false) }
    var note by remember { mutableStateOf("") }

    if (confirm) {
        StoryConfirm(PhoneOnlyCloud.CONFIRM, PhoneOnlyCloud.CONFIRM_YES, {
            ownerCheck(
                { PhoneOnlyCloudAndroid.setLevel(context, PhoneOnlyCloud.Level.FIRST) },
                { said -> note = said.orEmpty() },
            )
        }) { confirm = false }
    }

    Plate {
        Column {
            Text(PhoneOnlyCloud.TITLE, style = MaterialTheme.typography.bodyLarge, color = chrome.textHi)
            Gap(4)
            Text(PhoneOnlyCloud.HELP, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            Gap(10)
            for (choice in PhoneOnlyCloud.Level.entries) {
                val pick: () -> Unit = {
                    note = ""
                    if (choice == PhoneOnlyCloud.Level.FIRST && level != choice) {
                        confirm = true
                    } else {
                        PhoneOnlyCloudAndroid.setLevel(context, choice)
                    }
                }
                if (choice == level) Primary(choice.label, modifier = Modifier.fillMaxWidth(), onClick = pick)
                else Secondary(choice.label, modifier = Modifier.fillMaxWidth(), onClick = pick)
                Text(choice.why, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
                Gap(8)
            }
            Text(PhoneOnlyCloud.TASKS_NOT_BUILT, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            if (note.isNotEmpty()) {
                Gap(6)
                Text(note, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            }
            if (level != PhoneOnlyCloud.Level.OFF) {
                if (offline) {
                    Gap(8)
                    Text(PhoneOnlyCloud.OFFLINE_NOTE, style = MaterialTheme.typography.bodySmall, color = chrome.textHi)
                }
                if (!hasKey) {
                    Gap(8)
                    Text(PhoneOnlyCloud.NO_KEY_NOTE, style = MaterialTheme.typography.bodySmall, color = chrome.textHi)
                }
                CloudKeyBoxes()
            }
        }
    }
}
