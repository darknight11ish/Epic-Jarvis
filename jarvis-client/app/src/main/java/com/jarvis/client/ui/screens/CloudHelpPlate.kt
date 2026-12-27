package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.CloudHelp
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Kicker
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Rule
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/**
 * "Cloud help" (2026-12-27): the one choice, the same as on the PC and in chat,
 * then the three rows and where code goes. Every word about a choice is the
 * PC's; a pick posts one change and the screen redraws from the PC's answer
 * ([JarvisRuntime.changeCloudHelpNow]). On a stale link only a pick that sends
 * less stays pressable (rule 4).
 */
@Composable
internal fun CloudHelpSection(canAct: Boolean) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    val read by JarvisRuntime.cloudHelp.collectAsState()
    val busy by JarvisRuntime.cloudHelpBusy.collectAsState()
    val notice by JarvisRuntime.cloudHelpNotice.collectAsState()
    LaunchedEffect(Unit) { JarvisRuntime.refreshCloudHelp() }

    Gap(12)
    Rule()
    Gap(8)
    Kicker(CloudHelp.TITLE, Modifier.semantics { heading() })
    Gap(4)
    val help = when (val now = read) {
        is CloudHelp.Read.Loaded -> now.help
        is CloudHelp.Read.Failed -> {
            Text(now.words, style = MaterialTheme.typography.bodySmall, color = chrome.warnInk)
            Quiet("Try again", color = chrome.textMid) { scope.launch { JarvisRuntime.refreshCloudHelp() } }
            return
        }
        CloudHelp.Read.NotAsked -> {
            Text(CloudHelp.ASKING, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            return
        }
    }

    fun open(level: String?, route: String?) = !busy && (canAct || CloudHelp.onlyLess(level, route))

    Column(Modifier.fillMaxWidth().selectableGroup()) {
        help.modes.forEach { mode ->
            CloudPick(mode.words, mode.detail, help.mode == mode.id, open(mode.id, null)) {
                JarvisRuntime.changeCloudHelpNow(CloudHelp.MAIN, level = mode.id)
            }
        }
    }
    listOf(help.moved, help.why, help.money, if (help.lockdown) CloudHelp.LOCKDOWN else "")
        .filter { it.isNotEmpty() }
        .forEach { Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textMid) }
    notice?.let {
        Text(
            it,
            style = MaterialTheme.typography.labelSmall,
            color = chrome.textHi,
            modifier = Modifier.liveStatus(),
        )
    }
    if (help.rows.isEmpty()) return

    Gap(8)
    Kicker(CloudHelp.ADVANCED, Modifier.semantics { heading() })
    Gap(2)
    Text(CloudHelp.ADVANCED_HOW, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
    help.rows.forEach { row ->
        Gap(8)
        Text(row.label, style = MaterialTheme.typography.bodySmall, color = chrome.textHi)
        Column(Modifier.fillMaxWidth().selectableGroup()) {
            row.choices.forEach { choice ->
                CloudPick(choice.words, "", row.level == choice.id, open(choice.id, null)) {
                    JarvisRuntime.changeCloudHelpNow(row.id, level = choice.id)
                }
            }
        }
    }
    if (help.routes.isNotEmpty()) {
        Gap(8)
        Text(CloudHelp.CODE_GOES_TO, style = MaterialTheme.typography.bodySmall, color = chrome.textHi)
        Column(Modifier.fillMaxWidth().selectableGroup()) {
            help.routes.forEach { route ->
                CloudPick(route.words, "", help.codeRoute == route.id, open(null, route.id)) {
                    JarvisRuntime.changeCloudHelpNow("code", route = route.id)
                }
            }
        }
    }
}

/** One radio row with its explanation under it. Picking the chosen one does nothing. */
@Composable
private fun CloudPick(words: String, detail: String, selected: Boolean, enabled: Boolean, onPick: () -> Unit) {
    val chrome = LocalChrome.current
    Row(
        Modifier
            .fillMaxWidth()
            .heightIn(min = 48.dp)
            .selectable(
                selected = selected,
                enabled = enabled,
                role = Role.RadioButton,
                onClick = { if (!selected) onPick() },
            ),
        horizontalArrangement = Arrangement.spacedBy(10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        RadioButton(selected = selected, onClick = null, enabled = enabled)
        Column {
            Text(words, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
            if (detail.isNotEmpty()) {
                Text(detail, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
            }
        }
    }
}
