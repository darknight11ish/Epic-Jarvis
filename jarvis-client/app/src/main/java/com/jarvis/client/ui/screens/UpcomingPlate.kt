package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.data.UpcomingCache
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.Upcoming
import com.jarvis.client.service.UpcomingNudge
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.theme.LocalChrome

/**
 * "Coming up" - the PC's ONE grouping, drawn (2026-11-30, PR-S2).
 *
 * The four groups come from `GET /api/schedule/upcoming`; the phone does not
 * re-implement them. When the PC cannot be reached the screen opens from the
 * phone's own cache and says when it last saw the PC ([Upcoming.cachedSentence]);
 * when even that is missing it says the PC is out of reach rather than an empty
 * "nothing coming". A quiet WorkManager nudge may be a minute or two late, and
 * the screen says that in plain words ([Upcoming.NUDGE_LEEWAY]) - no exact
 * alarm is ever set.
 */
@Composable
fun UpcomingPlate(
    privateHidden: Boolean = false,
    showPrivateBusy: Boolean = false,
    onShowPrivate: () -> Unit = {},
) {
    val chrome = LocalChrome.current
    val context = LocalContext.current
    val tick by JarvisRuntime.scheduleTick.collectAsState()
    var reads by remember { mutableIntStateOf(0) }
    var doc by remember { mutableStateOf<Upcoming.Doc?>(null) }
    var savedAt by remember { mutableLongStateOf(0L) }
    var fromCache by remember { mutableStateOf(false) }
    var readError by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(reads, tick) {
        when (val r = JarvisRuntime.upcoming()) {
            is ApiResult.Ok -> {
                val d = Upcoming.parse(r.value)
                if (d != null) {
                    doc = d
                    savedAt = System.currentTimeMillis()
                    fromCache = false
                    readError = null
                    UpcomingCache.save(context, d)
                } else {
                    readError = "The PC sent a shape this app does not know."
                }
            }
            is ApiResult.Failed -> {
                val cached = UpcomingCache.load(context)
                if (cached != null) {
                    doc = cached.second
                    savedAt = cached.first
                    fromCache = true
                }
                readError = JarvisRuntime.noticeFor(r.error)
            }
        }
    }
    // The ONE quiet nudge: WorkManager's periodic job, created here so the
    // screen that shows the list is the screen that keeps it alive.
    LaunchedEffect(Unit) { UpcomingNudge.ensure(context) }

    Section(Upcoming.TITLE) {
        Plate {
            Text(Upcoming.UNDER, style = MaterialTheme.typography.labelSmall,
                color = chrome.textLo)
            Gap(6)
            val shown = doc
            when {
                shown == null -> Text(
                    if (readError != null) "Couldn't read what is coming: $readError"
                    else "Reading…",
                    style = MaterialTheme.typography.bodySmall,
                    color = if (readError != null) chrome.warnInk else chrome.textLo,
                )
                shown.empty -> Text(
                    if (fromCache) Upcoming.cachedSentence(savedAt)
                    else "Nothing coming up in the next seven days.",
                    style = MaterialTheme.typography.bodySmall, color = chrome.textMid,
                )
                else -> {
                    if (fromCache) {
                        Text(Upcoming.cachedSentence(savedAt),
                            style = MaterialTheme.typography.labelSmall, color = chrome.warnInk)
                    }
                    if (privateHidden) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text("Words hidden. Tap Show and confirm it is you.",
                                style = MaterialTheme.typography.labelSmall,
                                color = chrome.textMid, modifier = Modifier.weight(1f))
                            if (showPrivateBusy) {
                                Text("Checking…", style = MaterialTheme.typography.labelSmall,
                                    color = chrome.textMid)
                            } else {
                                Text("Show", style = MaterialTheme.typography.labelSmall,
                                    color = chrome.textMid)
                            }
                        }
                    }
                    for ((heading, rows) in Upcoming.groups(shown)) {
                        Text(heading, style = MaterialTheme.typography.titleSmall,
                            color = chrome.textHi)
                        for (row in rows) {
                            Column(Modifier.fillMaxWidth()) {
                                Text(
                                    if (privateHidden) row.kind.replace('_', ' ')
                                    else row.text.ifBlank { row.kind.replace('_', ' ') },
                                    style = MaterialTheme.typography.bodyMedium,
                                    color = chrome.textHi,
                                )
                                Text(
                                    row.whenWords.ifBlank { row.dueIso },
                                    style = MaterialTheme.typography.labelSmall,
                                    color = if (row.overdue) chrome.warnInk else chrome.textLo,
                                )
                            }
                        }
                    }
                    if (shown.truncated) {
                        Text("More than 40 - the oldest are left out here; the PC has them all.",
                            style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                    }
                }
            }
            Gap(6)
            Text(Upcoming.NUDGE_LEEWAY, style = MaterialTheme.typography.labelSmall,
                color = chrome.textLo)
        }
    }
}
