package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.jarvis.client.localai.LocalAiSettings
import com.jarvis.client.localai.SharedPrefsLocalAiFlags
import com.jarvis.client.offline.PhoneOnlyWords
import com.jarvis.client.offline.speech.PhoneSpeechSettings
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.Toggle
import com.jarvis.client.ui.theme.LocalChrome

/**
 * The first screen (phone-only plan, step 1 part C, 2026-12-26): "How do you
 * want to use Atlas?" - Connect to my PC (today's pairing screen, unchanged) or
 * Just this phone. Help stays reachable.
 */
@Composable
fun WelcomeScreen(
    onConnect: () -> Unit,
    onThisPhone: () -> Unit,
    onOpenHelp: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val chrome = LocalChrome.current
    Column(modifier.verticalScroll(rememberScrollState()).padding(20.dp)) {
        Gap(24)
        Text(PhoneOnlyWords.WELCOME_TITLE, style = MaterialTheme.typography.headlineSmall, color = chrome.textHi)
        Gap(20)
        Plate {
            Text(PhoneOnlyWords.CONNECT, style = MaterialTheme.typography.titleMedium, color = chrome.textHi)
            Gap(4)
            Text(PhoneOnlyWords.CONNECT_WHY, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            Gap(10)
            Primary(PhoneOnlyWords.CONNECT, modifier = Modifier.fillMaxWidth(), onClick = onConnect)
        }
        Gap(12)
        Plate {
            Text(PhoneOnlyWords.THIS_PHONE, style = MaterialTheme.typography.titleMedium, color = chrome.textHi)
            Gap(4)
            Text(PhoneOnlyWords.THIS_PHONE_WHY, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            Gap(6)
            Text(com.jarvis.client.offline.PhoneCan.WORKS_LINE, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            Gap(4)
            Text(com.jarvis.client.offline.PhoneCan.NEEDS_PC_LINE, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            Gap(10)
            Secondary(PhoneOnlyWords.THIS_PHONE, modifier = Modifier.fillMaxWidth(), onClick = onThisPhone)
        }
        Gap(12)
        // "Make Atlas yours" and three examples, on first launch (the owner's
        // ask, 2026-12-27). A tap only shows how; nothing is sent.
        MakeTeaser()
        Gap(16)
        Secondary(PhoneOnlyWords.HELP, onClick = onOpenHelp)
    }
}

/**
 * Set-up for Just this phone: two questions, both can be skipped. Nothing is
 * downloaded or switched on without the owner's own tap. [onDone] turns
 * Offline on and opens Home.
 */
@Composable
fun PhoneOnlySetUpScreen(onDone: () -> Unit, modifier: Modifier = Modifier) {
    val context = LocalContext.current
    val chrome = LocalChrome.current
    val localAi = remember(context) { LocalAiSettings(SharedPrefsLocalAiFlags(context)) }
    val localAiChanges by LocalAiSettings.changes.collectAsState()
    val localAiOn = remember(localAiChanges) { localAi.enabled }
    val speech = remember(context) { PhoneSpeechSettings(SharedPrefsLocalAiFlags(context)) }
    var engine by rememberSaveable { mutableStateOf(speech.engine) }

    Column(modifier.verticalScroll(rememberScrollState()).padding(20.dp)) {
        Gap(16)
        Text(PhoneOnlyWords.SET_UP_TITLE, style = MaterialTheme.typography.headlineSmall, color = chrome.textHi)
        Gap(4)
        Text(PhoneOnlyWords.SET_UP_LEAD, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        Gap(16)

        Text(PhoneOnlyWords.CHAT_Q, style = MaterialTheme.typography.titleMedium, color = chrome.textHi)
        Gap(4)
        Text(PhoneOnlyWords.CHAT_HELP, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        Gap(8)
        // The same suggestion, size and fit check the Local AI screen shows.
        com.jarvis.client.modeldl.RecommendedModelsPlate(enabled = true, refresh = 0L)
        Gap(8)
        Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
            Text(
                PhoneOnlyWords.LOCAL_AI_SWITCH,
                style = MaterialTheme.typography.bodyMedium,
                color = chrome.textHi,
                modifier = Modifier.weight(1f),
            )
            Toggle(checked = localAiOn, onCheckedChange = { on -> localAi.setEnabled(on) })
        }
        Gap(20)

        Text(PhoneOnlyWords.TALK_Q, style = MaterialTheme.typography.titleMedium, color = chrome.textHi)
        Gap(4)
        Text(PhoneOnlyWords.TALK_HELP, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        Gap(8)
        for ((label, choice) in listOf(
            PhoneOnlyWords.TALK_OWN to PhoneSpeechSettings.Engine.PHONE_MODEL,
            PhoneOnlyWords.TALK_ANDROID to PhoneSpeechSettings.Engine.ANDROID_OFFLINE,
            PhoneOnlyWords.TALK_NOT_NOW to PhoneSpeechSettings.Engine.PC_ONLY,
        )) {
            val picked = engine == choice
            val pick = {
                engine = choice
                speech.setEngine(choice)
                // Choosing Atlas's own speech model is the tap that gets its files.
                if (choice == PhoneSpeechSettings.Engine.PHONE_MODEL &&
                    !com.jarvis.client.modeldl.SpeechModelDownload.here(context)
                ) {
                    com.jarvis.client.modeldl.SpeechModelDownload.download(context)
                }
            }
            if (picked) Primary(label, modifier = Modifier.fillMaxWidth(), onClick = pick)
            else Secondary(label, modifier = Modifier.fillMaxWidth(), onClick = pick)
            Gap(6)
        }
        if (engine == PhoneSpeechSettings.Engine.PHONE_MODEL) com.jarvis.client.modeldl.SpeechModelPart()
        Gap(20)
        Primary(PhoneOnlyWords.DONE, modifier = Modifier.fillMaxWidth(), onClick = onDone)
        Gap(24)
    }
}

/** What a screen marked "needs a PC" shows on a phone with no PC: why, and a way to add one. */
@Composable
fun NeedsPcScreen(
    onConnect: () -> Unit,
    onBack: () -> Unit,
    onWhatWorks: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val chrome = LocalChrome.current
    Column(modifier.padding(20.dp)) {
        Gap(24)
        Text(PhoneOnlyWords.NEEDS_PC_TITLE, style = MaterialTheme.typography.headlineSmall, color = chrome.textHi)
        Gap(8)
        Text(PhoneOnlyWords.NEEDS_PC_LINE, style = MaterialTheme.typography.bodyMedium, color = chrome.textMid)
        Gap(16)
        Primary(PhoneOnlyWords.BACK, modifier = Modifier.fillMaxWidth(), onClick = onBack)
        Gap(8)
        Secondary(PhoneOnlyWords.ADD_PC, modifier = Modifier.fillMaxWidth(), onClick = onConnect)
        Gap(8)
        Secondary(com.jarvis.client.offline.PhoneCan.TITLE, modifier = Modifier.fillMaxWidth(), onClick = onWhatWorks)
    }
}
