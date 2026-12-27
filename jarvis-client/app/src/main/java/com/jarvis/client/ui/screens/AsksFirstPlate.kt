package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Column
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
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
import com.jarvis.client.net.AsksFirst
import com.jarvis.client.ui.parts.FoldText
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Pill
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/**
 * "What asks first" on Mind ([AsksFirst], the owner's decisions of
 * 2026-09-26) - the desktop's Settings -> What asks first, in the same words.
 *
 * Every action Jarvis can take and whether it asks first, grouped, in the
 * PC's words. On the phone:
 *  - "Ask me first" can be turned ON (stricter) for the short safe list: at
 *    once, never held on a stale link;
 *  - it cannot be turned OFF here: loosening is the PC's alone (one card plus
 *    Windows Hello), and the PC refuses it from the phone anyway. The row's
 *    note says where to do it;
 *  - "Lights, plugs and fans without a card": ON is one approval card on the
 *    PC, held on a stale link; OFF is at once.
 */
@Composable
internal fun AsksFirstSection(canAct: Boolean) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var reads by remember { mutableIntStateOf(0) }
    var view by remember { mutableStateOf<AsksFirst.View?>(null) }
    var missing by remember { mutableStateOf(false) }
    var readError by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }
    var forgetting by remember { mutableStateOf<AsksFirst.AppNote?>(null) }

    // A card answered or raised - on either app - may have changed a tier or
    // the lights setting, so the queue changing reads it again, as the
    // desktop's Settings does (onQueue).
    val queue by JarvisRuntime.pending.collectAsState()
    val queueKey = queue.map { it.id }
    // Lockdown turned on or off elsewhere (the `lockdown` event): read again.
    val lockdownNow by JarvisRuntime.lockdown.collectAsState()

    LaunchedEffect(reads, queueKey, lockdownNow) {
        when (val r = JarvisRuntime.asksFirst()) {
            is ApiResult.Ok -> {
                val v = AsksFirst.parse(r.value)
                if (v == null) missing = true else {
                    view = v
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

    fun change(block: suspend () -> String) {
        busy = true
        said = null
        scope.launch {
            try {
                said = block()
            } finally {
                busy = false
                reads += 1
            }
        }
    }

    Section(AsksFirst.TITLE, trailing = { Quiet("Refresh", onClick = { reads += 1 }) }) {
        Plate {
            FoldText(AsksFirst.DETAIL, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            Gap(6)
            val v = view
            val err = readError
            when {
                missing -> Text(AsksFirst.MISSING, style = MaterialTheme.typography.bodySmall,
                    color = chrome.textMid)
                v == null -> Text(
                    if (err != null) "Couldn't ask Atlas what asks first: $err" else "Reading…",
                    style = MaterialTheme.typography.bodySmall,
                    color = if (err != null) chrome.warnInk else chrome.textLo,
                )
                else -> {
                    // Offline mode (2026-12-22): on at once; off raises a card,
                    // so it is held while the link is stale.
                    v.offline?.let { o ->
                        Gap(8)
                        Text(o.label, style = MaterialTheme.typography.labelMedium,
                            color = if (o.on) chrome.warnInk else chrome.textMid)
                        Text(o.detail, style = MaterialTheme.typography.labelSmall,
                            color = chrome.textLo)
                        Text(o.says, style = MaterialTheme.typography.bodySmall,
                            color = if (o.on) chrome.warnInk else chrome.textMid)
                        val extra = if (o.waiting) "Waiting for your yes on the approval card on your PC." else o.last
                        if (extra.isNotEmpty()) {
                            Text(extra, style = MaterialTheme.typography.bodySmall,
                                color = chrome.textMid)
                        }
                        Quiet(if (o.on) "Turn off offline mode" else "Turn on offline mode",
                            color = chrome.warnInk, enabled = !busy && !(o.on && o.waiting),
                            onClick = { change { JarvisRuntime.setOfflineMode(!o.on) } })
                    }
                    // Lockdown (2026-09-28): on from here at once, never held
                    // on a stale link; off only on the PC (the lines say so).
                    val lv = AsksFirst.lockdownView(v.lockdown)
                    if (lv.show) {
                        Gap(8)
                        Text(AsksFirst.LOCKDOWN_LABEL, style = MaterialTheme.typography.labelMedium,
                            color = if (lv.on) chrome.warnInk else chrome.textMid)
                        Text(AsksFirst.LOCKDOWN_DETAIL, style = MaterialTheme.typography.labelSmall,
                            color = chrome.textLo)
                        lv.lines.forEachIndexed { i, line ->
                            Text(line, style = MaterialTheme.typography.bodySmall,
                                color = if (i == 0 && lv.on) chrome.warnInk else chrome.textMid)
                        }
                        if (lv.canTurnOn) {
                            Quiet(AsksFirst.LOCKDOWN_ON_LABEL, color = chrome.warnInk, enabled = !busy,
                                onClick = { change { JarvisRuntime.turnOnLockdown() } })
                        }
                    }
                    // "Reading a website you named" (2026-12-12): all three
                    // choices with their pros and cons. "Always ask" is at
                    // once; the other two raise one card, approved here with
                    // the phone's fingerprint or PIN (2026-12-20).
                    val b = v.browser
                    val bv = AsksFirst.browserView(b)
                    if (b != null && bv.show) {
                        Gap(12)
                        Text(b.label, style = MaterialTheme.typography.labelMedium,
                            color = chrome.textMid)
                        Text(b.detail, style = MaterialTheme.typography.labelSmall,
                            color = chrome.textLo)
                        b.choices.forEach { c ->
                            Gap(6)
                            Text((if (c.id == b.mode) "● " else "○ ") + c.label,
                                style = MaterialTheme.typography.titleSmall,
                                color = if (c.id == b.mode) chrome.textHi else chrome.textMid)
                            Text("Pros: ${c.pros}", style = MaterialTheme.typography.bodySmall,
                                color = chrome.textMid)
                            Text("Cons: ${c.cons}", style = MaterialTheme.typography.bodySmall,
                                color = chrome.textMid)
                        }
                        bv.lines.forEach {
                            Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
                        }
                        bv.offers.forEach { c ->
                            Quiet(c.label, enabled = !busy,
                                onClick = { change { JarvisRuntime.browserChoose(c.id) } })
                        }
                    }
                    // "Notes Atlas keeps about your apps" (2026-12-13): all
                    // three choices ("auto" raises one card, approved here with
                    // the phone's fingerprint or PIN, 2026-12-20), and each
                    // saved note has a Forget behind "are you sure?".
                    val n = v.appNotes
                    val nv = AsksFirst.appNotesView(n)
                    if (n != null && nv.show) {
                        Gap(12)
                        Text(n.label, style = MaterialTheme.typography.labelMedium,
                            color = chrome.textMid)
                        Text(n.detail, style = MaterialTheme.typography.labelSmall,
                            color = chrome.textLo)
                        n.choices.forEach { c ->
                            Gap(6)
                            Text((if (c.id == n.mode) "● " else "○ ") + c.label,
                                style = MaterialTheme.typography.titleSmall,
                                color = if (c.id == n.mode) chrome.textHi else chrome.textMid)
                            Text("Pros: ${c.pros}", style = MaterialTheme.typography.bodySmall,
                                color = chrome.textMid)
                            Text("Cons: ${c.cons}", style = MaterialTheme.typography.bodySmall,
                                color = chrome.textMid)
                        }
                        nv.lines.forEach {
                            Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
                        }
                        nv.offers.forEach { c ->
                            Quiet(c.label, enabled = !busy,
                                onClick = { change { JarvisRuntime.appNotesChoose(c.id) } })
                        }
                        n.notes.forEach { note ->
                            Gap(6)
                            Text(note.app, style = MaterialTheme.typography.titleSmall,
                                color = chrome.textHi)
                            Text(note.text, style = MaterialTheme.typography.bodySmall,
                                color = chrome.textMid)
                            Quiet("Forget", enabled = !busy, onClick = { forgetting = note })
                        }
                    }
                    forgetting?.let { note ->
                        AlertDialog(
                            onDismissRequest = { forgetting = null },
                            text = { Text(AsksFirst.appNotesForgetAsk(note.app)) },
                            confirmButton = {
                                TextButton(onClick = {
                                    forgetting = null
                                    change { JarvisRuntime.forgetAppNote(note.id) }
                                }) { Text("Forget") }
                            },
                            dismissButton = {
                                TextButton(onClick = { forgetting = null }) { Text("Keep it") }
                            },
                        )
                    }
                    v.groups.forEach { g ->
                        Gap(12)
                        Text(g.title, style = MaterialTheme.typography.labelMedium,
                            color = chrome.textMid)
                        g.rows.forEach { r ->
                            Gap(6)
                            Column {
                                Text(AsksFirst.heading(r), style = MaterialTheme.typography.titleSmall,
                                    color = chrome.textHi)
                                if (r.note.isNotEmpty()) {
                                    Text(r.note, style = MaterialTheme.typography.bodySmall,
                                        color = chrome.textMid)
                                }
                                AsksFirst.switchView(r, v)?.let { sw ->
                                    SwitchRow(
                                        title = AsksFirst.SWITCH_LABEL,
                                        detail = null,
                                        checked = sw.checked,
                                        // ON only: stricter, never held.
                                        enabled = !busy && sw.enabled,
                                        onChange = { want ->
                                            if (want) change { JarvisRuntime.makeAskFirst(r.action) }
                                        },
                                    )
                                    sw.lines.forEach {
                                        Text(it, style = MaterialTheme.typography.labelSmall,
                                            color = if (it == AsksFirst.WAITING) chrome.warnInk else chrome.textMid)
                                    }
                                }
                                if (r.lights) {
                                    val lv = AsksFirst.lightsView(v.lights, canAct)
                                    if (lv.show) {
                                        SwitchRow(
                                            title = AsksFirst.LIGHTS_LABEL,
                                            detail = AsksFirst.LIGHTS_DETAIL,
                                            checked = lv.checked,
                                            enabled = !busy && lv.canChange,
                                            onChange = { want ->
                                                change { JarvisRuntime.setLightsWithoutCard(want) }
                                            },
                                        )
                                        lv.lines.forEach {
                                            Text(it, style = MaterialTheme.typography.labelSmall,
                                                color = if (it == AsksFirst.LIGHTS_WAITING) chrome.warnInk else chrome.textMid)
                                        }
                                    }
                                }
                            }
                        }
                    }
                    // The switchable in-app tools (2026-10-31): every switch in
                    // the PC's own groups and labels, READ-ONLY on this phone -
                    // no SwitchRow, no write, no card. The plain sentence above
                    // them says where they really change.
                    v.tools?.let { t ->
                        Gap(14)
                        Text(t.label, style = MaterialTheme.typography.labelMedium, color = chrome.textMid)
                        // "New — currently off" (the owner's ruling of
                        // 2026-11-06, Q7): the tools this build offers that the
                        // owner's own settings file does not name yet. One
                        // subtle pill at the TOP of the tools card, then the
                        // names - a signpost only. The phone cannot turn one
                        // on (that is a PC-only card with Windows Hello), and
                        // no card is raised or popped up by this line.
                        t.newOff?.takeIf { it.titles.isNotEmpty() }?.let { no ->
                            Gap(6)
                            Pill(no.label, color = chrome.warnInk)
                            Text(no.titles.joinToString(", "),
                                style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
                        }
                        Text(t.detail, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                        Text(AsksFirst.TOOLS_PC_ONLY, style = MaterialTheme.typography.bodySmall,
                            color = chrome.textMid)
                        // FULL GITHUB MODE (2026-11-25): ONE row, read-only
                        // except OFF. It says whether the mode is on and the
                        // PC's own words for what it does and where it changes,
                        // and it offers "Turn off GitHub mode" only while it is
                        // on. Turning it ON is never offered here - that is ONE
                        // card plus Windows Hello on the PC. A PC that sends no
                        // `github_mode` draws nothing (githubMode is null).
                        t.githubMode?.let { gm ->
                            val mv = AsksFirst.githubModeView(gm)
                            Gap(10)
                            Text(AsksFirst.GITHUB_MODE_TITLE,
                                style = MaterialTheme.typography.titleSmall,
                                color = if (mv.on) chrome.warnInk else chrome.textHi)
                            mv.lines.forEach {
                                Text(it, style = MaterialTheme.typography.labelSmall,
                                    color = chrome.textMid)
                            }
                            Text(mv.state, style = MaterialTheme.typography.bodySmall,
                                color = if (mv.on) chrome.textHi else chrome.textMid)
                            if (mv.canTurnOff) {
                                Quiet(AsksFirst.GITHUB_MODE_OFF_LABEL, color = chrome.warnInk,
                                    enabled = !busy,
                                    onClick = { change { JarvisRuntime.turnOffGithubMode() } })
                            }
                        }
                        // GITHUB SHORTCUTS (2026-12-26): the PC's rows. The phone
                        // turns them off; turning one on is a card from the PC,
                        // except the plain-words switch, which is words only.
                        t.githubPrefs?.let { gp ->
                            Gap(10)
                            Text(gp.title, style = MaterialTheme.typography.titleSmall,
                                color = chrome.textHi)
                            gp.rows.forEach { r ->
                                Gap(6)
                                Text(r.title, style = MaterialTheme.typography.titleSmall,
                                    color = chrome.textHi)
                                Text(r.line, style = MaterialTheme.typography.labelSmall,
                                    color = chrome.textMid)
                                Text(
                                    when {
                                        r.waiting -> AsksFirst.WAITING
                                        r.on -> AsksFirst.GITHUB_PREF_ON
                                        else -> AsksFirst.GITHUB_PREF_OFF
                                    },
                                    style = MaterialTheme.typography.bodySmall,
                                    color = if (r.on || r.waiting) chrome.textHi else chrome.textMid)
                                val label = AsksFirst.githubPrefButton(r)
                                if (label != null) {
                                    Quiet(label, color = chrome.warnInk, enabled = !busy,
                                        onClick = { change { JarvisRuntime.setGithubPref(r) } })
                                } else if (!r.on && !r.waiting) {
                                    Text(AsksFirst.GITHUB_PREF_PC_ONLY,
                                        style = MaterialTheme.typography.labelSmall,
                                        color = chrome.textLo)
                                }
                            }
                            Text(gp.note, style = MaterialTheme.typography.labelSmall,
                                color = chrome.textMid)
                        }
                        t.groups.forEach { tg ->
                            Gap(8)
                            if (tg.title.isNotEmpty()) {
                                Text(tg.title, style = MaterialTheme.typography.labelMedium,
                                    color = chrome.textMid)
                            }
                            tg.rows.forEach { tr ->
                                Gap(4)
                                Text(tr.title, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
                                Text(AsksFirst.toolState(tr), style = MaterialTheme.typography.bodySmall,
                                    color = if (tr.on || tr.waiting) chrome.textHi else chrome.textMid)
                                if (tr.last.isNotEmpty() && !tr.waiting) {
                                    Text(tr.last, style = MaterialTheme.typography.labelSmall,
                                        color = chrome.textMid)
                                }
                            }
                        }
                        t.vault?.let { vs ->
                            Gap(10)
                            Text(vs.title, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
                            Text(vs.what, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                            Text(AsksFirst.vaultState(vs), style = MaterialTheme.typography.bodySmall,
                                color = if (vs.on || vs.waiting) chrome.textHi else chrome.textMid)
                            Text(AsksFirst.TOOLS_PC_ONLY, style = MaterialTheme.typography.labelSmall,
                                color = chrome.textMid)
                        }
                        t.notSwitchable?.let { no ->
                            Gap(10)
                            Text(AsksFirst.TOOLS_NOT_SWITCHABLE_TITLE,
                                style = MaterialTheme.typography.labelMedium, color = chrome.textMid)
                            Text(no.why, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
                            if (no.labels.isNotEmpty()) {
                                Text(no.labels.joinToString("; ") { it.second },
                                    style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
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
