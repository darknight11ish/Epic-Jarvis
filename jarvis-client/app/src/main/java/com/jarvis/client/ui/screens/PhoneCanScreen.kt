package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.jarvis.client.localai.LocalAiSettings
import com.jarvis.client.localai.SharedPrefsLocalAiFlags
import com.jarvis.client.offline.PhoneCan
import com.jarvis.client.offline.speech.PhoneSpeechSettings
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.theme.LocalChrome

/** "What this phone can do" (offline/PhoneCan.kt), with the way to each thing. */
@Composable
fun PhoneCanScreen(
    onBack: () -> Unit,
    onOpenLocalAi: () -> Unit,
    onOpenMyDay: () -> Unit,
    onOpenHowYouLike: () -> Unit,
    onOpenChecks: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val context = LocalContext.current
    val chrome = LocalChrome.current
    val localAiChanges by LocalAiSettings.changes.collectAsState()
    val speechChanges by PhoneSpeechSettings.changes.collectAsState()
    val cloudChanges by com.jarvis.client.cloud.PhoneOnlyCloudAndroid.changes.collectAsState()
    val setup = remember(localAiChanges, speechChanges, cloudChanges) {
        PhoneCan.Setup(
            modelOn = LocalAiSettings(SharedPrefsLocalAiFlags(context)).enabled,
            speechChosen = PhoneSpeechSettings(SharedPrefsLocalAiFlags(context)).engine !=
                PhoneSpeechSettings.Engine.PC_ONLY,
            cloudOn = com.jarvis.client.cloud.PhoneOnlyCloudAndroid.level(context) !=
                com.jarvis.client.cloud.PhoneOnlyCloud.Level.OFF,
        )
    }
    Column(modifier.fillMaxSize()) {
        TopBar(PhoneCan.TITLE, onBack, subtitle = PhoneCan.LEAD)
        Column(Modifier.verticalScroll(rememberScrollState()).padding(16.dp)) {
            Secondary("My day", modifier = Modifier.fillMaxWidth(), onClick = onOpenMyDay)
            Gap(6)
            Secondary("How you like your phone", modifier = Modifier.fillMaxWidth(), onClick = onOpenHowYouLike)
            Gap(6)
            Secondary("Phone model, speech and cloud", modifier = Modifier.fillMaxWidth(), onClick = onOpenLocalAi)
            Gap(14)
            for (status in PhoneCan.Status.entries) {
                val rows = PhoneCan.ALL.filter { it.status(setup) == status }
                if (rows.isEmpty()) continue
                Text(status.label, style = MaterialTheme.typography.titleMedium, color = chrome.textHi)
                Gap(4)
                Plate {
                    rows.forEachIndexed { index, ability ->
                        if (index > 0) Gap(10)
                        Text(ability.name, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                        Text(ability.note, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                    }
                }
                Gap(14)
            }
            Text(PhoneCan.BACKUP, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            Gap(10)
            Secondary("Checks", modifier = Modifier.fillMaxWidth(), onClick = onOpenChecks)
            Gap(24)
        }
    }
}
