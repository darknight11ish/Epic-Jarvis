package com.jarvis.client.ui.screens

import android.content.Intent
import android.provider.Settings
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
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.WatchAlong
import com.jarvis.client.net.Youtube
import com.jarvis.client.service.WatchClock
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.TextInput
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * "Watch a video together" ([WatchAlong], docs/WATCH-TOGETHER-DESIGN.md), under the
 * YouTube quiz on the Quiz page: the link, where the video is, the learning buttons
 * and the switches. The same block as the desktop's src/watch-along.js.
 *
 * The link is sent once and its field cleared when the PC takes it. With "Hide memory
 * lists and chat history" on, the link field and the study notes are not shown; the
 * state and Stop are. Everything but Stop is held on a stale link (rule 4).
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun WatchAlongBlock(canAct: Boolean, privateHidden: Boolean) {
    val chrome = LocalChrome.current
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val seen by JarvisRuntime.watchAlong.collectAsState()
    var link by remember { mutableStateOf("") }
    var time by remember { mutableStateOf("") }
    var span by remember { mutableStateOf("far") }
    var preview by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(canAct, seen?.busy == true) {
        while (true) {
            JarvisRuntime.refreshWatchAlong()
            // The PC's event says when something changed; this only moves the time on.
            if (JarvisRuntime.watchAlong.value?.busy != true) break
            delay(5_000L)
        }
    }

    val view = seen ?: return
    if (!view.available) {
        Text(WatchAlong.MISSING, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
        return
    }

    fun send(body: String, then: (WatchAlong.Answer) -> Unit = {}) {
        if (busy) return
        busy = true
        said = null
        scope.launch {
            try {
                val out = JarvisRuntime.watchAlongDo(body)
                said = out.said
                then(out)
            } finally {
                busy = false
            }
        }
    }

    val ready = canAct && !busy
    Column {
        Text(WatchAlong.TITLE, style = MaterialTheme.typography.labelMedium, color = chrome.textMid)
        Text(view.intro, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
        Gap(4)
        Text(
            view.line, style = MaterialTheme.typography.bodySmall, color = chrome.textHi,
            modifier = Modifier.liveStatus(),
        )
        if (view.busy) {
            // Never held, not by a stale link and not while a quiz is being written: it
            // only makes Atlas do less.
            Quiet(
                WatchAlong.STOP,
                onClick = {
                    scope.launch {
                        said = JarvisRuntime.watchAlongDo(WatchAlong.stopBody()).said
                        preview = ""
                    }
                },
            )
        } else if (view.enabled && !privateHidden) {
            TextInput(
                value = link,
                onValueChange = { link = it.take(Youtube.LINK_MAX + 1) },
                placeholder = WatchAlong.PLACEHOLDER,
                singleLine = true,
            )
            Text(view.terms, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            Text(view.outside, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            FlowRow {
                for ((label, here) in listOf(WatchAlong.START_HERE to true, WatchAlong.START_PC to false)) {
                    Quiet(
                        label,
                        enabled = ready && Youtube.canStart(link),
                        onClick = { send(WatchAlong.startBody(link, here)) { if (it.ok) link = "" } },
                    )
                }
            }
        }
        if (view.on) {
            if (view.warning.isNotEmpty()) {
                Text(view.warning, style = MaterialTheme.typography.labelSmall, color = chrome.warnInk)
            }
            if (view.where == "phone" && !WatchClock.allowed(context)) {
                Gap(4)
                Text(WatchAlong.NEEDS_ACCESS, style = MaterialTheme.typography.labelSmall, color = chrome.warnInk)
                Quiet(
                    "Open Android's Settings",
                    onClick = {
                        runCatching {
                            context.startActivity(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS))
                        }
                    },
                )
            }
            TextInput(
                value = time,
                onValueChange = { time = it.take(12) },
                placeholder = WatchAlong.AT_PLACEHOLDER,
                singleLine = true,
            )
            FlowRow {
                Quiet(
                    WatchAlong.AT, enabled = ready && time.isNotBlank(),
                    onClick = { send(WatchAlong.atBody(time)) { if (it.ok) time = "" } },
                )
                if (view.where != "phone" || view.find) {
                    Quiet(WatchAlong.AUTO, enabled = ready, onClick = { send(WatchAlong.autoBody()) })
                }
                Quiet(WatchAlong.MARK, enabled = ready, onClick = { send(WatchAlong.markBody()) })
            }
            if (view.marks.isNotEmpty()) {
                Text(
                    "Saved moments: " + view.marks.joinToString(", "),
                    style = MaterialTheme.typography.labelSmall, color = chrome.textLo,
                )
            }
            Gap(4)
            Text("Learn from", style = MaterialTheme.typography.labelMedium, color = chrome.textMid)
            FlowRow {
                for ((id, label) in WatchAlong.SPANS) {
                    Quiet(if (id == span) "\u2713 $label" else label, onClick = { span = id })
                }
            }
            FlowRow {
                for ((what, label) in WatchAlong.LEARN) {
                    Quiet(
                        label, enabled = ready,
                        onClick = { send(WatchAlong.learnBody(what, span)) { preview = it.preview } },
                    )
                }
                if (view.notesReady) {
                    Quiet(
                        WatchAlong.SAVE_NOTES, enabled = ready,
                        onClick = { send(WatchAlong.saveBody()) },
                    )
                }
            }
            if (preview.isNotEmpty()) {
                Text(
                    if (privateHidden) Youtube.WORDS_HIDDEN else preview,
                    style = MaterialTheme.typography.bodySmall, color = chrome.textMid,
                )
            }
        }
        (if (busy) WatchAlong.WORKING else said)?.let {
            Text(
                it, style = MaterialTheme.typography.labelSmall, color = chrome.textMid,
                modifier = Modifier.liveStatus(),
            )
        }
        for (o in view.options) {
            val waits = o.key == "looks" && view.looksWaiting && !o.on
            SwitchRow(
                title = o.title,
                detail = o.detail + if (waits) " Waiting for your yes on the approval card." else "",
                checked = o.on,
                enabled = ready && !waits,
                onChange = { send(WatchAlong.settingBody(o.key, it)) },
            )
        }
    }
}

/** On Home while a video is watched together: that it is, and Stop. The words are the PC's. */
@Composable
internal fun WatchAlongSign(view: WatchAlong.View) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }
    fun send(body: String) {
        if (busy) return
        busy = true
        scope.launch {
            try {
                said = JarvisRuntime.watchAlongDo(body).said
            } finally {
                busy = false
            }
        }
    }
    Plate(outline = chrome.warnInk.copy(alpha = 0.35f)) {
        Text(WatchAlong.SIGN, style = MaterialTheme.typography.titleSmall, color = chrome.warnInk)
        Gap(2)
        Text(
            said ?: view.line, style = MaterialTheme.typography.bodyMedium, color = chrome.textMid,
            modifier = Modifier.liveStatus(),
        )
        if (view.on) Quiet(WatchAlong.MARK, enabled = !busy, onClick = { send(WatchAlong.markBody()) })
        Quiet(
            WatchAlong.STOP, color = chrome.badInk,
            onClick = { scope.launch { said = JarvisRuntime.watchAlongDo(WatchAlong.stopBody()).said } },
        )
    }
}
