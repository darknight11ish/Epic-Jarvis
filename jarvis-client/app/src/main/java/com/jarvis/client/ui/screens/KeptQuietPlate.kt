package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.AutoLearn
import com.jarvis.client.net.KeptQuiet
import com.jarvis.client.net.MemoryFeedback
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch
import java.time.LocalDate
import java.time.ZoneId

/**
 * "Kept quiet" (2026-12-13; [KeptQuiet], docs/JARVIS-API.md section 19),
 * drawn right under "About you", where "Don't bring this up" says it can be
 * switched back. Every current fact the owner marked quiet, with "Bring it
 * up again" beside each - the same feedback call with `on: false`, held on a
 * stale link like every memory write. An older PC that cannot list them
 * says so ([KeptQuiet.MISSING]). Read when Brain shows it and on Refresh;
 * nothing of it is kept on the phone. BrainScreen draws it only while the
 * memory lists are not hidden, like About you.
 */
@Composable
internal fun KeptQuietSection(canAct: Boolean) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    val aboutTick by JarvisRuntime.aboutTick.collectAsState()
    var reads by remember { mutableIntStateOf(0) }
    var facts by remember { mutableStateOf<List<AutoLearn.Fact>?>(null) }
    var missing by remember { mutableStateOf(false) }
    var readError by remember { mutableStateOf<String?>(null) }
    var busyId by remember { mutableStateOf<Long?>(null) }
    var said by remember { mutableStateOf<String?>(null) }
    val zone = remember { ZoneId.systemDefault() }
    val today = LocalDate.now(zone)

    LaunchedEffect(reads, aboutTick) {
        when (val r = JarvisRuntime.quietFacts()) {
            is ApiResult.Ok -> {
                val got = KeptQuiet.facts(r.value)
                missing = got == null
                facts = got.orEmpty()
                readError = null
            }
            is ApiResult.Failed -> readError = AutoLearn.listFailure(r.error) ?: JarvisRuntime.noticeFor(r.error)
        }
    }

    Section(KeptQuiet.TITLE, trailing = { Quiet("Refresh", onClick = { reads += 1 }) }) {
        Plate {
            Text(KeptQuiet.NOTE, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            Gap(6)
            val shown = facts
            val err = readError
            when {
                shown == null -> Text(
                    if (err != null) "Couldn't read this list: $err" else "Reading…",
                    style = MaterialTheme.typography.bodySmall,
                    color = if (err != null) chrome.warnInk else chrome.textLo,
                )
                missing -> Text(KeptQuiet.MISSING, style = MaterialTheme.typography.bodySmall,
                    color = chrome.textMid)
                shown.isEmpty() -> Text(KeptQuiet.EMPTY, style = MaterialTheme.typography.bodySmall,
                    color = chrome.textMid)
            }
            said?.let {
                Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textMid,
                    modifier = Modifier.liveStatus())
            }
            shown.orEmpty().forEach { fact ->
                Gap(10)
                Column(Modifier.fillMaxWidth()) {
                    Text(fact.text, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                    Text(AutoLearn.rowLine(fact, zone, today), style = MaterialTheme.typography.labelSmall,
                        color = chrome.textLo)
                    KeptQuiet.saidLine(fact)?.let {
                        Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
                    }
                    Quiet(
                        KeptQuiet.UNQUIET_LABEL,
                        enabled = canAct && busyId == null,
                        onClick = {
                            busyId = fact.id
                            said = null
                            scope.launch {
                                try {
                                    val (done, sentence) =
                                        JarvisRuntime.memoryFeedback(fact.id, MemoryFeedback.QUIET, on = false)
                                    if (done) facts = facts?.filterNot { it.id == fact.id }
                                    said = sentence
                                } finally {
                                    busyId = null
                                }
                            }
                        },
                    )
                }
            }
        }
    }
}
