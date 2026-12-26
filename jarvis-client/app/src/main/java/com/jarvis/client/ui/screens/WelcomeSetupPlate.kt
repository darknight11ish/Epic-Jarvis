package com.jarvis.client.ui.screens

import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.toggleable
import androidx.compose.material3.Checkbox
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.RadioButton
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
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.WelcomeSetup
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonObject

/**
 * "Welcome setup" on Settings (docs/JARVIS-API.md section 275; the PC's module
 * is `backend/jarvis_welcome.py`; [WelcomeSetup] holds the routes and bodies).
 *
 * The same flow as the desktop's card, in the owner's order: ask to scan, the
 * questions after the scan with every option's own words, the plan, saving the
 * presets as jobs, downloads and tests (each asks on the PC's own approval
 * card), the check against what others measured (a web search only after its
 * card), and the fixes. A confirm is sent only from a button the owner pressed.
 */
@Composable
internal fun WelcomeSetupSection() {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var reads by remember { mutableIntStateOf(0) }
    var view by remember { mutableStateOf<WelcomeSetup.View?>(null) }
    var missing by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    var picks by remember { mutableStateOf<Map<String, List<String>>>(emptyMap()) }
    var limit by remember { mutableStateOf<Int?>(null) }
    var findings by remember { mutableStateOf<List<WelcomeSetup.Finding>>(emptyList()) }

    LaunchedEffect(reads) {
        when (val result = JarvisRuntime.welcome()) {
            is ApiResult.Ok -> {
                val got = WelcomeSetup.parse(result.value)
                view = got
                missing = got == null
                if (got != null && picks.isEmpty()) picks = WelcomeSetup.initialPicks(got)
            }
            is ApiResult.Failed -> {
                missing = true
                said = JarvisRuntime.noticeFor(result.error)
            }
        }
    }

    fun step(path: String, body: String, after: (JsonObject?) -> Unit = {}) {
        if (busy) return
        busy = true
        scope.launch {
            try {
                when (val answer = JarvisRuntime.welcomeStep(path, body)) {
                    is ApiResult.Ok -> {
                        said = WelcomeSetup.said(answer.value)
                        after(answer.value)
                    }
                    is ApiResult.Failed -> said = JarvisRuntime.noticeFor(answer.error)
                }
            } finally {
                busy = false
                reads += 1
            }
        }
    }

    Section(
        WelcomeSetup.HEADING,
        trailing = { Quiet("Refresh", onClick = { reads += 1 }) },
    ) {
        Plate {
            Text(WelcomeSetup.KICKER, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            val got = view
            when {
                missing -> {
                    Gap(6)
                    Text(WelcomeSetup.MISSING, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
                }
                got == null -> Text("Reading…", style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
                got.step == "offer" && got.jobs.isEmpty() -> {
                    val q = got.questions.firstOrNull()
                    if (q != null) {
                        Gap(8)
                        Text(q.title, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
                        Text(q.help, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                        for (o in q.options) {
                            Gap(4)
                            Text("${o.label}: ${o.detail}", style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
                        }
                        Gap(8)
                        Secondary(text = q.options.getOrNull(0)?.label ?: "Yes", enabled = !busy, busy = busy,
                            onClick = { step(WelcomeSetup.SCAN_PATH, WelcomeSetup.scanBody(true)) })
                        Quiet(q.options.getOrNull(1)?.label ?: "Not now",
                            onClick = { step(WelcomeSetup.DISMISS_PATH, WelcomeSetup.plainBody()) })
                    }
                }
                got.step == "ask" -> {
                    if (got.scanWords.isNotBlank()) {
                        Gap(8)
                        Text(got.scanWords, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                    }
                    for (note in got.cardNotes) {
                        Text(note, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
                    }
                    for (q in got.questions) {
                        Gap(10)
                        Text(q.title, style = MaterialTheme.typography.labelLarge, color = chrome.textHi)
                        if (q.help.isNotBlank()) {
                            Text(q.help, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                        }
                        val now = picks[q.id].orEmpty()
                        for (o in q.options) {
                            if (q.multi) {
                                WelcomeCheckRow(o.label, o.detail, o.id in now, !busy) {
                                    val next = if (o.id in now) now - o.id else now + o.id
                                    picks = picks + (q.id to next)
                                }
                            } else {
                                WelcomeRadioRow(o.label, o.detail, now.firstOrNull() == o.id, !busy) {
                                    picks = picks + (q.id to listOf(o.id))
                                }
                            }
                        }
                        if (q.multi) {
                            Quiet(WelcomeSetup.ALL_OF_THE_ABOVE, onClick = {
                                picks = picks + (q.id to q.options.map { it.id })
                            })
                        }
                        if (q.id == "download" && picks["download"]?.firstOrNull() == "disk_limit") {
                            Gap(4)
                            Text("Disk limit: ${limit ?: 0} GB", style = MaterialTheme.typography.bodySmall,
                                color = chrome.textMid)
                            Row {
                                for (gb in listOf(20, 40, 80, 160)) {
                                    Quiet("$gb GB", onClick = { limit = gb })
                                }
                            }
                        }
                    }
                    Gap(12)
                    Secondary(text = "See the plan", enabled = !busy, busy = busy, onClick = {
                        step(WelcomeSetup.ANSWERS_PATH, WelcomeSetup.answersBody(picks, limit))
                    })
                }
                got.step == "review" && got.planJobs.isNotEmpty() -> {
                    Gap(8)
                    Text("What Atlas would set up", style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
                    for (j in got.planJobs) {
                        Gap(4)
                        Text("${j.title}: ${j.words}", style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                    }
                    if (got.planDownloadWords.isNotBlank()) {
                        Gap(4)
                        Text(got.planDownloadWords, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
                    }
                    Gap(8)
                    Secondary(text = "Save these presets", enabled = !busy, busy = busy, onClick = {
                        step(WelcomeSetup.ACCEPT_PATH, WelcomeSetup.confirmedBody())
                    })
                    Quiet("Change my answers", onClick = {
                        step(WelcomeSetup.RESTART_PATH, WelcomeSetup.plainBody())
                    })
                }
            }
            if (got != null && got.jobs.isNotEmpty()) {
                Gap(12)
                Text("Your presets as jobs", style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
                for (j in got.jobs) {
                    val extra = listOfNotNull(
                        got.statusOf["download:${j.model}"]?.let { "download: $it" },
                        got.statusOf["test:${j.model}"]?.let { "test: $it" },
                    ).joinToString(" - ")
                    Gap(4)
                    Text("${j.title}: ${j.label}" + if (extra.isNotEmpty()) " - $extra" else "",
                        style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                    Quiet("Use ${j.title}", onClick = {
                        step(WelcomeSetup.APPLY_JOB_PATH, WelcomeSetup.plainBody(mapOf("job" to j.job)))
                    })
                }
                Gap(4)
                Text(WelcomeSetup.CARDS_NOTE, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
                Gap(6)
                Secondary(text = "Download now", enabled = !busy, busy = busy, onClick = {
                    step(WelcomeSetup.DOWNLOAD_PATH, WelcomeSetup.confirmedBody())
                })
                Secondary(text = "Test the models", enabled = !busy, onClick = {
                    step(WelcomeSetup.TEST_PATH, WelcomeSetup.confirmedBody())
                })
                Quiet("Check the results", onClick = {
                    step(WelcomeSetup.CHECK_PATH, WelcomeSetup.plainBody())
                })
                for (note in got.checkNotes) {
                    Text(note, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                }
                if (got.checkQuestion.isNotBlank()) {
                    Gap(6)
                    Text(got.checkQuestion, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                    for (l in got.lookups) {
                        Text("Words to search: ${l.words}", style = MaterialTheme.typography.bodySmall,
                            color = chrome.textLo)
                    }
                    Secondary(text = "Search the web", enabled = !busy, onClick = {
                        step(WelcomeSetup.LOOKUP_PATH, WelcomeSetup.confirmedBody())
                    })
                }
                for (f in got.found) {
                    Text(f.said, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                }
                if (WelcomeSetup.bigDifference(got)) {
                    Quiet("Look into why", onClick = {
                        step(WelcomeSetup.DIAGNOSE_PATH, WelcomeSetup.plainBody()) { body ->
                            findings = WelcomeSetup.findings(body)
                        }
                    })
                }
                for (f in findings) {
                    Gap(4)
                    Text(f.words, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                    for (x in f.fixes) {
                        Text(x.words, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                        if (x.command.isNotBlank()) {
                            Text(x.command, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                        }
                        if (x.kind == "atlas" && x.id != "retest") {
                            Quiet("Make this change", onClick = {
                                step(WelcomeSetup.FIX_PATH,
                                    WelcomeSetup.confirmedBody(mapOf("job" to x.job, "fix" to x.id)))
                            })
                        }
                    }
                }
                Quiet("Start again", onClick = {
                    step(WelcomeSetup.RESTART_PATH, WelcomeSetup.plainBody())
                })
            }
            said?.takeIf { it.isNotBlank() }?.let {
                Gap(4)
                Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textMid,
                    modifier = Modifier.liveStatus())
            }
        }
    }
}

@Composable
private fun WelcomeRadioRow(label: String, detail: String, picked: Boolean, enabled: Boolean, onPick: () -> Unit) {
    val chrome = LocalChrome.current
    Row(
        Modifier
            .fillMaxWidth()
            .heightIn(min = 48.dp)
            .selectable(
                selected = picked,
                interactionSource = remember { MutableInteractionSource() },
                indication = null,
                enabled = enabled,
                role = Role.RadioButton,
                onClick = onPick,
            )
            .padding(vertical = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        RadioButton(selected = picked, onClick = null, enabled = enabled)
        Column(Modifier.fillMaxWidth().padding(start = 8.dp)) {
            Text(label, style = MaterialTheme.typography.bodyLarge,
                color = if (enabled) chrome.textHi else chrome.textLo)
            if (detail.isNotBlank()) {
                Text(detail, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            }
        }
    }
}

@Composable
private fun WelcomeCheckRow(label: String, detail: String, picked: Boolean, enabled: Boolean, onPick: () -> Unit) {
    val chrome = LocalChrome.current
    Row(
        Modifier
            .fillMaxWidth()
            .heightIn(min = 48.dp)
            .toggleable(
                value = picked,
                interactionSource = remember { MutableInteractionSource() },
                indication = null,
                enabled = enabled,
                role = Role.Checkbox,
                onValueChange = { onPick() },
            )
            .padding(vertical = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Checkbox(checked = picked, onCheckedChange = null, enabled = enabled)
        Column(Modifier.fillMaxWidth().padding(start = 8.dp)) {
            Text(label, style = MaterialTheme.typography.bodyLarge,
                color = if (enabled) chrome.textHi else chrome.textLo)
            if (detail.isNotBlank()) {
                Text(detail, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            }
        }
    }
}
