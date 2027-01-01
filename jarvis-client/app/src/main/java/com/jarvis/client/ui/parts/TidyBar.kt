package com.jarvis.client.ui.parts

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.TidyText
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/** A spoken edit command for a box; a new [at] runs the same word again. */
data class TidyAsk(val how: String?, val at: Long = System.nanoTime())

private data class Tidied(val before: String, val after: String)

private const val SHOWN = 12

/**
 * "Tidy up" under a text box (2026-12-27): the PC fixes spelling, grammar and
 * punctuation, the changes are listed, and Undo puts the words back. It sends
 * and saves nothing. [ask] carries a spoken "make it shorter" from Dictate.
 * Not shown when the PC cannot tidy.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun TidyBar(text: String, onText: (String) -> Unit, modifier: Modifier = Modifier, ask: TidyAsk? = null) {
    val status by JarvisRuntime.voice.status.collectAsState()
    if (!status.dictate.tidy) return
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    val now = rememberUpdatedState(text)
    val put = rememberUpdatedState(onText)
    var busy by remember { mutableStateOf(false) }
    var kept by remember { mutableStateOf<Tidied?>(null) }
    var done by remember { mutableStateOf<TidyText.Result.Done?>(null) }
    var said by remember { mutableStateOf<String?>(null) }

    fun undo() {
        val last = kept
        if (last == null || now.value != last.after) {
            said = "There is nothing to undo."
            return
        }
        put.value(last.before)
        kept = null
        done = null
        said = "Put back as it was."
    }

    fun run(how: String?) {
        if (how == "undo") return undo()
        if (busy) return
        val before = now.value
        if (before.isBlank()) {
            said = TidyText.EMPTY
            return
        }
        busy = true
        kept = null
        done = null
        said = null
        scope.launch {
            val got = JarvisRuntime.tidy(before, how)
            busy = false
            if (now.value != before) {
                said = TidyText.MOVED
                return@launch
            }
            when (got) {
                is TidyText.Result.No -> said = got.why
                is TidyText.Result.Done -> {
                    if (got.text != before) {
                        kept = Tidied(before, got.text)
                        put.value(got.text)
                    }
                    done = got
                    said = got.said.ifBlank { null }
                }
            }
        }
    }

    LaunchedEffect(ask?.at) { ask?.let { run(it.how) } }

    Column(modifier) {
        Quiet(if (busy) "Tidying…" else "Tidy up", enabled = !busy, onClick = { run(null) })
        // Once the words move on, the old list and Undo no longer mean anything.
        val last = kept?.takeIf { it.after == text }
        if (last != null) {
            val changes = done?.changes.orEmpty()
            changes.take(SHOWN).forEach { change ->
                Text(
                    if (change.after.isEmpty()) "Took out: ${change.before}"
                    else if (change.before.isEmpty()) "Added: ${change.after}"
                    else "${change.before} → ${change.after}",
                    style = MaterialTheme.typography.labelSmall,
                    color = chrome.textMid,
                )
            }
            if (changes.size > SHOWN) {
                Text("and ${changes.size - SHOWN} more", style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            }
            FlowRow { Quiet("Undo", onClick = { undo() }) }
        }
        said?.let {
            Text(
                it,
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textMid,
                modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite },
            )
        }
    }
}
