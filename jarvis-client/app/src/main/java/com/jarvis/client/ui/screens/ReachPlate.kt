package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Column
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.Reach
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.theme.LocalChrome

/**
 * "What Atlas can reach" on Mind ([Reach], the Muse audit, 2026-09-25) -
 * the desktop's Settings -> "What Atlas can reach", in the same words: on
 * the phone, settings and status for a PC feature live on Mind.
 *
 * Every way Atlas can reach something outside itself, whether each is on,
 * where it goes (a host name only) and whether it asks first, then the tools
 * the AI model is offered. The PC writes every word of it from its settings;
 * this shows them as they are.
 *
 * A read: there is nothing to change here, so it is shown on a stale link
 * too, with nothing to hold. Each setting is changed where it lives.
 */
@Composable
internal fun ReachSection() {
    val chrome = LocalChrome.current
    var reads by remember { mutableIntStateOf(0) }
    var view by remember { mutableStateOf<Reach.View?>(null) }
    var missing by remember { mutableStateOf(false) }
    var readError by remember { mutableStateOf<String?>(null) }
    var showOut by remember { mutableStateOf(false) }

    LaunchedEffect(reads) {
        when (val r = JarvisRuntime.reach()) {
            is ApiResult.Ok -> {
                val v = Reach.parse(r.value)
                if (v == null) missing = true else {
                    view = v
                    missing = false
                }
                readError = null
            }
            is ApiResult.Failed -> if (Reach.missing(r.error)) {
                missing = true
                readError = null
            } else {
                readError = JarvisRuntime.noticeFor(r.error)
            }
        }
    }

    Section(Reach.TITLE, trailing = { Quiet("Refresh", onClick = { reads += 1 }) }) {
        Plate {
            Text(Reach.DETAIL, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            Gap(6)
            val v = view
            val err = readError
            when {
                missing -> Text(Reach.MISSING, style = MaterialTheme.typography.bodySmall,
                    color = chrome.textMid)
                v == null -> Text(
                    if (err != null) "Couldn't ask Atlas what it can reach: $err" else "Reading…",
                    style = MaterialTheme.typography.bodySmall,
                    color = if (err != null) chrome.warnInk else chrome.textLo,
                )
                else -> {
                    v.rows.forEach { r ->
                        Gap(8)
                        Column {
                            Text(Reach.heading(r), style = MaterialTheme.typography.titleSmall,
                                color = if (r.on) chrome.okInk else chrome.textHi)
                            Reach.lines(r, v).forEach { line ->
                                Text(line, style = MaterialTheme.typography.bodySmall,
                                    color = chrome.textMid)
                            }
                        }
                    }
                    Gap(14)
                    Text(v.toolsTitle, style = MaterialTheme.typography.labelMedium,
                        color = chrome.textMid)
                    if (v.tools.isEmpty()) {
                        Text(v.toolsNone, style = MaterialTheme.typography.bodySmall,
                            color = chrome.textMid)
                    } else {
                        Text(v.tools.joinToString(", ") { it.name },
                            style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                    }
                    Gap(8)
                    Text(v.everythingElse, style = MaterialTheme.typography.labelSmall,
                        color = chrome.textLo)
                    // Where each of them is changed (2026-10-08): the card
                    // lists what is on and what the model is offered, and
                    // never said which screen sets any of it. One plain
                    // sentence, the same voice as Backups' own line - no
                    // control here, the PC does the changing.
                    Gap(8)
                    Text(
                        "Every switch here is set on your PC: the ways out in Settings → " +
                            "What Atlas can reach, and the tools in Settings → What asks first.",
                        style = MaterialTheme.typography.bodySmall,
                        color = chrome.textMid,
                    )
                    v.outbound?.let { o ->
                        Gap(14)
                        Text(o.title, style = MaterialTheme.typography.titleSmall,
                            color = chrome.textHi)
                        Quiet(if (showOut) "Hide" else "Show", onClick = { showOut = !showOut })
                        if (showOut) OutboundList(o)
                    }
                }
            }
        }
    }
}

/** "What can go out" ([Reach.Outbound]): the PC's fixed lines, as they are. */
@Composable
private fun OutboundList(o: Reach.Outbound) {
    val chrome = LocalChrome.current
    Text(o.detail, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
    o.groups.forEach { g ->
        Gap(14)
        Text(g.title, style = MaterialTheme.typography.labelMedium, color = chrome.textMid)
        g.rows.forEach { r ->
            Gap(8)
            Column {
                Text(r.name, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
                r.lines.forEach {
                    Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                }
            }
        }
    }
    o.notes.forEach {
        Gap(8)
        Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
    }
}
