package com.jarvis.client.ui.parts

import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.ui.Modifier
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.ui.theme.LocalChrome
import com.jarvis.client.voice.Dictated
import kotlinx.coroutines.launch

/**
 * Tap to dictate into a text box, tap again to finish (2026-12-10; the owner's
 * "phone mic to PC"). The words come back from the PC (this app never turns
 * speech into text) and go to [onWords], which puts them in the box; nothing
 * is sent or saved. Not shown when the PC does not understand dictation.
 * [DictateWords.join] decides how the words meet the text already there.
 */
@Composable
fun DictateButton(
    onWords: (String) -> Unit,
    modifier: Modifier = Modifier,
    /** The same words with the PC's per-word rows, for [HeardWordsStrip]. */
    onHeard: (Dictated.Words) -> Unit = {},
    /** The whole clip was an edit command ("shorter", "undo"), for a [TidyBar]. */
    onCommand: (String) -> Unit = {},
    /** Picked from More: start listening at once, once. */
    startNow: Boolean = false,
    onStarted: () -> Unit = {},
) {
    val voice = JarvisRuntime.voice
    val status by voice.status.collectAsState()
    if (!status.dictateUsable) return
    val scope = rememberCoroutineScope()
    val chrome = LocalChrome.current
    var phase by remember { mutableStateOf(Phase.IDLE) }
    var said by remember { mutableStateOf<String?>(null) }
    // Read by the recorder's loop on its own thread, so it is a plain flag.
    val stop = remember { java.util.concurrent.atomic.AtomicBoolean(false) }

    fun record() {
        stop.set(false)
        said = null
        phase = Phase.RECORDING
        scope.launch {
            val got = voice.dictate(onLevel = {}, stopWhen = { stop.get() })
            phase = Phase.IDLE
            when (got) {
                is Dictated.Words -> {
                    onWords(got.text)
                    onHeard(got)
                }
                is Dictated.Command -> onCommand(got.how)
                is Dictated.Nothing -> said = got.why
            }
        }
    }
    LaunchedEffect(startNow) {
        if (startNow && phase == Phase.IDLE) {
            onStarted()
            record()
        }
    }
    // Closed or hidden mid-clip: let the recorder close the microphone.
    DisposableEffect(Unit) { onDispose { stop.set(true) } }

    Quiet(
        text = when (phase) {
            Phase.IDLE -> "Dictate"
            Phase.RECORDING -> "Done"
            Phase.WORKING -> "Writing it down…"
        },
        enabled = phase != Phase.WORKING,
        modifier = modifier,
        onClick = {
            if (phase == Phase.RECORDING) {
                // The recorder's loop sees the flag, closes the microphone and
                // sends the clip; the words arrive in the launch below.
                stop.set(true)
                phase = Phase.WORKING
                return@Quiet
            }
            record()
        },
    )
    said?.let {
        Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.warnInk)
    }
}

private enum class Phase { IDLE, RECORDING, WORKING }

/** How dictated words meet what is already in the box (pure, unit-tested). */
object DictateWords {
    fun join(existing: String, words: String): String {
        val w = words.trim()
        if (w.isEmpty()) return existing
        if (existing.isEmpty()) return w
        // A space after text on the same line; nothing extra after a line break.
        return if (existing.last().isWhitespace()) existing + w else "$existing $w"
    }
}
