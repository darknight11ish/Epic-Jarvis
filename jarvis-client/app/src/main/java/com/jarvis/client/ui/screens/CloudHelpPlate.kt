package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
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
    CloudNeverSection(canAct, busy)
    help.offers?.let { CloudOffersSection(it, canAct, busy) }
    if (help.groups.isNotEmpty()) CloudGroupsSection(help.groups, canAct, busy)
    CloudLogSection(help.log)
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

/** What went to a cloud AI and what was stopped: the PC's lines, then the phone's. */
@Composable
private fun CloudLogSection(pcLines: List<String>) {
    val chrome = LocalChrome.current
    val context = LocalContext.current
    var open by remember { mutableStateOf(false) }
    Gap(8)
    Quiet(CloudHelp.LOG_TITLE, color = chrome.textMid) { open = !open }
    if (!open) return
    Text(CloudHelp.LOG_HOW, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
    val time = remember { java.text.DateFormat.getDateTimeInstance(java.text.DateFormat.SHORT, java.text.DateFormat.SHORT) }
    val phone = remember(open) {
        com.jarvis.client.cloud.PhoneCloudAndroid.cloudLog(context).reversed()
            .map { com.jarvis.client.cloud.PhoneCloudLog.line(it) { at -> time.format(java.util.Date(at)) } }
    }
    if (pcLines.isEmpty() && phone.isEmpty()) {
        Text(CloudHelp.LOG_EMPTY, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
    }
    pcLines.forEach { Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textHi) }
    if (phone.isNotEmpty()) {
        Gap(4)
        Text(CloudHelp.LOG_PHONE, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
        phone.forEach { Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textHi) }
    }
}

/** Which tool groups Atlas may ask to send; turning one on raises a card. */
@Composable
private fun CloudGroupsSection(groups: List<CloudHelp.Group>, canAct: Boolean, busy: Boolean) {
    val chrome = LocalChrome.current
    Gap(8)
    Kicker(CloudHelp.GROUPS_TITLE, Modifier.semantics { heading() })
    Gap(2)
    Text(CloudHelp.GROUPS_HOW, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
    groups.forEach { group ->
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(group.label, style = MaterialTheme.typography.bodySmall, color = chrome.textHi)
                if (group.warning.isNotEmpty()) {
                    Text(
                        CloudHelp.privateWords(group.warning),
                        style = MaterialTheme.typography.labelSmall,
                        color = chrome.textMid,
                    )
                }
            }
            Switch(
                checked = group.on,
                enabled = !busy && (canAct || group.on),
                onCheckedChange = { on ->
                    JarvisRuntime.changeCloudHelpNow("extra_${group.id}", level = if (on) "on" else "off")
                },
            )
        }
    }
}

/** How often cloud help is offered, what changed and what it can't do. */
@Composable
private fun CloudOffersSection(offers: CloudHelp.Offers, canAct: Boolean, busy: Boolean) {
    val chrome = LocalChrome.current
    var limits by remember { mutableStateOf(false) }
    fun send(kind: String, value: String) = JarvisRuntime.changeCloudHelpNow(kind, level = value)
    if (offers.news.isNotEmpty()) {
        Gap(8)
        Kicker(CloudHelp.NEWS_TITLE, Modifier.semantics { heading() })
        offers.news.forEach { Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textHi) }
        Quiet(CloudHelp.GOT_IT, enabled = canAct && !busy) { send("offers_news", "seen") }
    }
    Gap(8)
    Kicker(CloudHelp.OFFER_TITLE, Modifier.semantics { heading() })
    Column(Modifier.fillMaxWidth().selectableGroup()) {
        offers.choices.forEach { n ->
            CloudPick(CloudHelp.aDayWords(n), "", offers.aDay == n, canAct && !busy) {
                send("offers_a_day", n.toString())
            }
        }
    }
    offers.paused.forEach { (kind, words) ->
        Text(CloudHelp.pausedWords(words), style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
        Quiet(CloudHelp.OFFER_AGAIN, enabled = canAct && !busy) { send("offers_resume", kind) }
    }
    if (offers.month.isNotEmpty()) {
        Text(offers.month, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
    }
    if (offers.limits.isNotEmpty()) {
        Quiet(CloudHelp.LIMITS_TITLE, color = chrome.textMid) { limits = !limits }
        if (limits) {
            offers.limits.forEach {
                Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
            }
        }
    }
}

/** The words and names that never go to a cloud AI (2026-12-27). */
@Composable
private fun CloudNeverSection(canAct: Boolean, busy: Boolean) {
    val chrome = LocalChrome.current
    val never by JarvisRuntime.cloudNever.collectAsState()
    var typed by remember { mutableStateOf("") }
    Gap(8)
    Kicker(CloudHelp.NEVER_TITLE, Modifier.semantics { heading() })
    Gap(2)
    val list = never
    if (list == null) {
        Text(CloudHelp.NEVER_UNAVAILABLE, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
        return
    }
    Text(
        if (list.readable) CloudHelp.NEVER_HOW else CloudHelp.NEVER_BROKEN,
        style = MaterialTheme.typography.labelSmall,
        color = chrome.textMid,
    )
    list.words.forEach { word ->
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Text(word, Modifier.weight(1f), style = MaterialTheme.typography.bodySmall, color = chrome.textHi)
            Quiet("Remove", color = chrome.textMid, enabled = canAct && !busy) {
                JarvisRuntime.changeCloudNeverNow(remove = word)
            }
        }
    }
    OutlinedTextField(
        value = typed,
        onValueChange = { typed = it.take(80) },
        modifier = Modifier.fillMaxWidth(),
        singleLine = true,
        label = { Text("A name or word") },
    )
    Quiet("Add", enabled = !busy && typed.isNotBlank()) {
        JarvisRuntime.changeCloudNeverNow(add = typed.trim())
        typed = ""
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
