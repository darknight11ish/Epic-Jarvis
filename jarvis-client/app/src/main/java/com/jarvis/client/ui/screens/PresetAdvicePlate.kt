package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.PresetAdvice
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Rule
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.TextInput
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/**
 * "Preset suggestions" on the phone (2026-12-12; words and shapes are
 * [PresetAdvice], the routes are docs/JARVIS-API.md section 160): what the PC
 * would change in its focus presets from the models it has already measured,
 * the owner's opinion on that, and a benchmark of one installed model.
 *
 * Nothing is asked for until the owner presses a button. Nothing is applied
 * here: applying a preset is the phone's existing preset control, which asks
 * first. [canAct] greys out the benchmark on a stale link; the runtime holds
 * it too.
 */
@Composable
internal fun PresetAdviceSection(canAct: Boolean) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var advice by remember { mutableStateOf<PresetAdvice.Advice?>(null) }
    var busy by remember { mutableStateOf(false) }
    var opinion by remember { mutableStateOf("") }
    var ref by remember { mutableStateOf("") }
    var measured by remember { mutableStateOf<PresetAdvice.Measured?>(null) }
    var measuring by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }

    Section(PresetAdvice.TITLE) {
        Plate {
            Text(PresetAdvice.SCOPE, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            Gap(8)
            Secondary(
                text = PresetAdvice.ASK,
                enabled = !busy,
                busy = busy,
                modifier = Modifier.fillMaxWidth(),
                onClick = {
                    busy = true
                    said = null
                    scope.launch {
                        advice = JarvisRuntime.presetSuggestions()
                        busy = false
                    }
                },
            )
            advice?.let { a ->
                a.suggestions.forEach { s ->
                    Gap(8)
                    Text(s.preset, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                    s.changes.forEach { c ->
                        Gap(2)
                        Text(PresetAdvice.changeLine(c), style = MaterialTheme.typography.bodySmall, color = chrome.textHi)
                        if (c.why.isNotEmpty()) {
                            Text(c.why, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
                        }
                    }
                }
                if (a.words.isNotEmpty()) {
                    Gap(6)
                    Text(a.words, style = MaterialTheme.typography.bodySmall, color = chrome.textMid, modifier = Modifier.liveStatus())
                }
                if (a.note.isNotEmpty()) {
                    Gap(4)
                    Text(a.note, style = MaterialTheme.typography.labelSmall, color = chrome.warnInk)
                }
                Gap(8)
                TextInput(
                    value = opinion,
                    onValueChange = { opinion = it.take(PresetAdvice.MAX_OPINION_CHARS) },
                    placeholder = PresetAdvice.OPINION_HINT,
                    singleLine = false,
                    maxLines = 3,
                    modifier = Modifier.fillMaxWidth(),
                )
                Gap(4)
                Secondary(
                    text = PresetAdvice.SEND_OPINION,
                    enabled = !busy,
                    modifier = Modifier.fillMaxWidth(),
                    onClick = {
                        if (opinion.isBlank()) {
                            said = PresetAdvice.EMPTY_OPINION
                        } else {
                            busy = true
                            said = null
                            scope.launch {
                                advice = JarvisRuntime.presetOpinion(opinion)
                                busy = false
                            }
                        }
                    },
                )
            }
            said?.let {
                Gap(4)
                Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.warnInk, modifier = Modifier.liveStatus())
            }

            Gap(10)
            Rule()
            Gap(8)
            TextInput(
                value = ref,
                onValueChange = { ref = it },
                placeholder = PresetAdvice.BENCH_HINT,
                modifier = Modifier.fillMaxWidth(),
            )
            Gap(4)
            Secondary(
                text = PresetAdvice.MEASURE,
                enabled = canAct && !measuring,
                busy = measuring,
                modifier = Modifier.fillMaxWidth(),
                onClick = {
                    if (ref.isBlank()) {
                        measured = PresetAdvice.Measured(false, PresetAdvice.EMPTY_REF, "")
                    } else {
                        measuring = true
                        measured = null
                        scope.launch {
                            measured = JarvisRuntime.benchmarkModel(ref)
                            measuring = false
                        }
                    }
                },
            )
            if (measuring) {
                Gap(4)
                Text(PresetAdvice.MEASURING, style = MaterialTheme.typography.bodySmall, color = chrome.textMid, modifier = Modifier.liveStatus())
            }
            measured?.let { m ->
                Gap(4)
                Text(
                    m.line,
                    style = MaterialTheme.typography.bodySmall,
                    color = if (m.ok) chrome.textHi else chrome.warnInk,
                    modifier = Modifier.liveStatus(),
                )
                if (m.note.isNotEmpty()) {
                    Gap(2)
                    Text(m.note, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
                }
            }
        }
    }
}
