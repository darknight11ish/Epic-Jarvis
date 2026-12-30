package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Meter
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import com.jarvis.client.voice.MicTest
import kotlinx.coroutines.launch
import java.util.concurrent.atomic.AtomicBoolean

/**
 * Settings, Voice, "Test my microphone" ([MicTest]): stay quiet, talk, read one
 * plain verdict. Leaving the screen closes the microphone.
 *
 * @param test `VoiceSession.testMicrophone`.
 */
@Composable
internal fun MicTestPlate(
    test: suspend (stopWhen: () -> Boolean, onNow: (MicTest.Now) -> Unit) -> MicTest.Outcome,
    onAskMicrophone: () -> Unit,
) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    val stop = remember { AtomicBoolean(false) }
    var running by remember { mutableStateOf(false) }
    var now by remember { mutableStateOf<MicTest.Now?>(null) }
    var outcome by remember { mutableStateOf<MicTest.Outcome?>(null) }

    DisposableEffect(Unit) {
        onDispose { stop.set(true) }
    }

    fun start() {
        if (running) return
        running = true
        outcome = null
        stop.set(false)
        scope.launch {
            try {
                val ended = test({ stop.get() }, { now = it })
                // Stopped by the owner: there is nothing to say.
                outcome = ended.takeUnless { stop.get() }
            } finally {
                running = false
                now = null
            }
        }
    }

    Plate {
        Text(MicTest.TITLE, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
        Gap(6)
        Text(MicTest.DETAIL, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        Gap(10)
        val step = now
        val ended = outcome
        if (step != null) {
            // Only the step is announced; the countdown would be read every second.
            Text(
                step.part.words,
                style = MaterialTheme.typography.bodyMedium,
                color = chrome.textHi,
                modifier = Modifier.liveStatus(),
            )
            if (step.part != MicTest.Part.OPENING) {
                Gap(4)
                Text(
                    MicTest.secondsLine(step.secondsLeft),
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textMid,
                )
            }
            Gap(8)
            Meter(step.level)
            Gap(10)
        } else if (ended != null) {
            Text(
                ended.words,
                style = MaterialTheme.typography.bodyMedium,
                color = chrome.textHi,
                modifier = Modifier.liveStatus(),
            )
            Gap(10)
        }
        if (running) {
            Secondary("Stop the test", modifier = Modifier.fillMaxWidth(), onClick = { stop.set(true) })
        } else {
            if (ended?.needsPermission == true) {
                Primary("Allow the microphone", modifier = Modifier.fillMaxWidth(), onClick = onAskMicrophone)
                Gap(8)
            }
            Secondary(
                if (ended == null) MicTest.TITLE else "Test again",
                modifier = Modifier.fillMaxWidth(),
                onClick = { start() },
            )
        }
    }
}
