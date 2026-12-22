package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.selection.toggleable
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.Role
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.SelfReview
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * "Atlas reviews itself", drawn under the Learning card on Settings
 * ([LearningSection]) - the desktop's Settings -> Learning block, and the same
 * route (2026-12-21; backend `jarvis_review_runner.py`, GET/POST /api/self_review).
 *
 * Suggestions only: the buttons are Run now / Stop, "I want this" and "Not for
 * me" (which only record the answer), and the ways to start it by itself. The
 * screen shows the PC's answer after every action, never the tap's, and
 * re-reads every few seconds while a run is going. No approval card.
 */
@Composable
internal fun SelfReviewPlate(canAct: Boolean) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var reads by remember { mutableIntStateOf(0) }
    var view by remember { mutableStateOf<SelfReview.View?>(null) }
    var missing by remember { mutableStateOf(false) }
    var readError by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(reads) {
        while (true) {
            when (val r = JarvisRuntime.selfReview()) {
                is ApiResult.Ok -> {
                    val v = SelfReview.parse(r.value)
                    if (v == null) missing = true else { view = v; missing = false }
                    readError = null
                }
                is ApiResult.Failed -> if (SelfReview.missing(r.error)) {
                    missing = true
                    readError = null
                } else {
                    readError = JarvisRuntime.noticeFor(r.error)
                }
            }
            if (view?.running != true) break
            delay(3000)
        }
    }

    fun act(json: String, done: String) {
        if (busy) return
        busy = true
        said = null
        scope.launch {
            try {
                said = JarvisRuntime.selfReviewDo(json, done)
            } finally {
                busy = false
                reads += 1
            }
        }
    }

    Gap(16)
    Text(SelfReview.TITLE, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
    Gap(4)
    val v = view
    val err = readError
    when {
        missing -> Text(SelfReview.MISSING, style = MaterialTheme.typography.bodySmall,
            color = chrome.textMid)
        v == null && err != null -> Text("Couldn't read it: $err",
            style = MaterialTheme.typography.bodySmall, color = chrome.warnInk)
        v == null -> Text("Reading…", style = MaterialTheme.typography.bodySmall,
            color = chrome.textLo)
        else -> {
            Text(SelfReview.DETAIL, style = MaterialTheme.typography.labelSmall,
                color = chrome.textLo)
            Gap(6)
            Text("Only when I ask is always on. Add more if you like:",
                style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            for (m in v.modes) {
                Gap(8)
                Row(
                    Modifier
                        .fillMaxWidth()
                        .toggleable(
                            value = m.on,
                            enabled = canAct && !busy,
                            role = Role.Switch,
                            onValueChange = { on -> act(SelfReview.modeBody(m.id, on), "Done.") },
                        ),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text(m.title, style = MaterialTheme.typography.bodyMedium,
                        color = chrome.textHi, modifier = Modifier.weight(1f))
                    Switch(checked = m.on, enabled = canAct && !busy, onCheckedChange = null)
                }
                if (m.detail.isNotBlank()) {
                    Text(m.detail, style = MaterialTheme.typography.bodySmall,
                        color = chrome.textMid)
                }
            }
            v.keyboardUnseen?.let {
                Gap(6)
                Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.warnInk)
            }
            Gap(8)
            OutlinedButton(
                onClick = {
                    if (v.running) act(SelfReview.stopBody(), "Stopping.")
                    else act(SelfReview.runBody(), "Started. It only suggests things.")
                },
                enabled = canAct && !busy,
            ) { Text(if (v.running) "Stop" else "Run now") }
            Gap(4)
            Text(if (v.running) "Running now…" else v.line,
                style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            if (v.findings.isEmpty()) {
                Text("No suggestions right now.", style = MaterialTheme.typography.bodySmall,
                    color = chrome.textLo)
            }
            for (f in v.findings) {
                Gap(8)
                Text(f.title, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                if (f.detail.isNotBlank()) {
                    Text(f.detail, style = MaterialTheme.typography.bodySmall,
                        color = chrome.textMid)
                }
                if (f.suggestion.isNotBlank()) {
                    Text(f.suggestion, style = MaterialTheme.typography.bodySmall,
                        color = chrome.textMid)
                }
                Row {
                    if (f.wanted) {
                        Text("You want this.", style = MaterialTheme.typography.bodySmall,
                            color = chrome.textLo, modifier = Modifier.weight(1f))
                    } else {
                        OutlinedButton(
                            onClick = { act(SelfReview.markBody(f.id, "want"), "Noted.") },
                            enabled = canAct && !busy,
                        ) { Text("I want this") }
                    }
                    OutlinedButton(
                        onClick = { act(SelfReview.markBody(f.id, "no"), "Okay, it will not come back.") },
                        enabled = canAct && !busy,
                    ) { Text("Not for me") }
                }
            }
        }
    }
    said?.let {
        Gap(6)
        Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
    }
}
