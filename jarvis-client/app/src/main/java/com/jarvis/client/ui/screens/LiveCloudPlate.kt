package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Row
import androidx.compose.material3.MaterialTheme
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
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.LiveCloud
import com.jarvis.client.ui.parts.FoldText
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/**
 * Atlas Live's cloud and speak-up options ([LiveCloud], backend
 * `jarvis_live_cloud.py`; the owner's picks of 2026-12-19): where Live thinks,
 * who hears and answers, how a cloud question is approved, and when Atlas may
 * speak up on its own. Every word on it is the PC's.
 *
 * The row shape is the one "How long the hand-off stays on offer" uses: the
 * chosen choice marked "(in use)" as well as by colour, and "Use this" on the
 * others. A step toward more cloud waits for a fresh link and then for the
 * PC's approval card; a step toward less never waits.
 *
 * @param canAct the link is up and fresh.
 */
@Composable
internal fun LiveCloudSection(canAct: Boolean = false) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var reads by remember { mutableIntStateOf(0) }
    var panel by remember { mutableStateOf<LiveCloud.View?>(null) }
    var missing by remember { mutableStateOf(false) }
    var readError by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(reads) {
        when (val r = JarvisRuntime.liveCloud()) {
            is ApiResult.Ok -> {
                panel = LiveCloud.parse(r.value)
                missing = panel == null
                readError = null
            }
            is ApiResult.Failed -> {
                missing = LiveCloud.missing(r.error)
                readError = if (missing) null else JarvisRuntime.noticeFor(r.error)
            }
        }
    }

    Section(LiveCloud.TITLE, trailing = { Quiet("Refresh", onClick = { reads += 1 }) }) {
        Plate {
            FoldText(LiveCloud.DETAIL, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            val p = panel
            when {
                missing -> {
                    Gap(6)
                    Text(LiveCloud.MISSING, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                }
                p == null && readError != null -> {
                    Gap(6)
                    Text(
                        "Couldn't read it: ${readError.orEmpty()}",
                        style = MaterialTheme.typography.bodySmall,
                        color = chrome.warnInk,
                    )
                }
                p == null -> {
                    Gap(6)
                    Text("Reading…", style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
                }
                else -> {
                    p.groups.forEach { g ->
                        Gap(10)
                        Text(g.label, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
                        g.choices.forEach { c ->
                            val chosen = c.id == g.choice
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text(
                                    if (chosen) "${c.words} (in use)" else c.words,
                                    style = MaterialTheme.typography.bodyMedium,
                                    color = if (chosen) chrome.okInk else chrome.textMid,
                                    modifier = Modifier.weight(1f),
                                )
                                if (!chosen) {
                                    val loosening = LiveCloud.loosens(g, c.id)
                                    Quiet(
                                        "Use this",
                                        enabled = !busy && !(loosening && !canAct),
                                        onClick = {
                                            busy = true
                                            said = if (loosening) "Waiting for your approval card on the PC…" else null
                                            scope.launch {
                                                try {
                                                    said = JarvisRuntime.setLiveCloud(g.id, c.id, loosening)
                                                } finally {
                                                    busy = false
                                                    reads += 1
                                                }
                                            }
                                        },
                                    )
                                }
                            }
                        }
                    }
                    p.notWired?.let {
                        Gap(8)
                        Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
                    }
                }
            }
            said?.let {
                Gap(6)
                Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            }
        }
    }
}
