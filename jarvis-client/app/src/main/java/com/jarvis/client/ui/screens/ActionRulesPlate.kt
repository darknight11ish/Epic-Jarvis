package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.padding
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
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ActionRules
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.AsksFirst
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Pill
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalAccent
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/**
 * "Allow, ask or block" ([ActionRules], the owner's "Start all 5" of
 * 2026-12-19, item 5) - the desktop's Settings -> Allow, ask or block, in the
 * same words. Drawn just above "What asks first", from the same read.
 *
 * Every action, three choices each: Run freely, Ask first, Never. The current
 * one is a filled pill; the others are buttons. A locked choice is greyed and
 * the PC's reason is said under the row. Running freely and unblocking show ONE
 * approval card (this phone approves it with its own fingerprint or PIN) and
 * are held while the link is stale; Never and a plain Ask first are at once.
 */
@Composable
internal fun ActionRulesSection(canAct: Boolean) {
    val chrome = LocalChrome.current
    val accent = LocalAccent.current
    val scope = rememberCoroutineScope()
    var reads by remember { mutableIntStateOf(0) }
    var screen by remember { mutableStateOf<ActionRules.Screen?>(null) }
    var missing by remember { mutableStateOf(false) }
    var readError by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }

    // A card answered or raised - on either app - may have changed a line.
    val queue by JarvisRuntime.pending.collectAsState()
    val queueKey = queue.map { it.id }
    val lockdownNow by JarvisRuntime.lockdown.collectAsState()

    LaunchedEffect(reads, queueKey, lockdownNow) {
        when (val r = JarvisRuntime.asksFirst()) {
            is ApiResult.Ok -> {
                val s = ActionRules.parse(r.value)
                if (s == null) missing = true else {
                    screen = s
                    missing = false
                }
                readError = null
            }
            is ApiResult.Failed -> if (AsksFirst.missing(r.error)) {
                missing = true
                readError = null
            } else {
                readError = JarvisRuntime.noticeFor(r.error)
            }
        }
    }

    fun press(action: String, choice: String) {
        busy = true
        said = null
        scope.launch {
            try {
                said = JarvisRuntime.setActionRule(action, choice)
            } finally {
                busy = false
                reads += 1
            }
        }
    }

    val s = screen
    Section(s?.words?.title ?: ActionRules.TITLE,
        trailing = { Quiet("Refresh", onClick = { reads += 1 }) }) {
        Plate {
            Text(s?.words?.detail ?: ActionRules.DETAIL, style = MaterialTheme.typography.labelSmall,
                color = chrome.textLo)
            Gap(6)
            val err = readError
            when {
                missing -> Text(ActionRules.MISSING, style = MaterialTheme.typography.bodySmall,
                    color = chrome.textMid)
                s == null -> Text(
                    if (err != null) "Couldn't ask Atlas: $err" else "Reading…",
                    style = MaterialTheme.typography.bodySmall,
                    color = if (err != null) chrome.warnInk else chrome.textLo,
                )
                else -> s.groups.forEach { g ->
                    Gap(12)
                    Text(g.title, style = MaterialTheme.typography.labelMedium, color = chrome.textMid)
                    g.rows.forEach { row ->
                        Gap(6)
                        Column {
                            Text(row.title, style = MaterialTheme.typography.titleSmall,
                                color = chrome.textHi)
                            val choices = ActionRules.choices(row, s, canAct)
                            Row(
                                horizontalArrangement = Arrangement.spacedBy(4.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                choices.forEach { c ->
                                    if (c.checked) {
                                        Pill(c.label, color = accent, filled = true,
                                            modifier = Modifier.padding(horizontal = 6.dp)
                                                .semantics { selected = true })
                                    } else {
                                        Quiet(c.label, enabled = !busy && !c.disabled,
                                            onClick = { press(row.action, c.choice) })
                                    }
                                }
                            }
                            choices.map { it.line }.filter { it.isNotEmpty() }.distinct().forEach {
                                Text(it, style = MaterialTheme.typography.labelSmall,
                                    color = if (it == ActionRules.STALE || it == ActionRules.WAITING) {
                                        chrome.warnInk
                                    } else {
                                        chrome.textMid
                                    })
                            }
                        }
                    }
                }
            }
            (if (busy) "Asking your PC…" else said)?.let {
                Gap(6)
                Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textMid,
                    modifier = Modifier.liveStatus())
            }
        }
    }
}
