package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.text.BasicTextField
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
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.AboutCard
import com.jarvis.client.net.ApiResult
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/**
 * "About you" on Brain ([AboutCard], the owner's choice of 2026-12-06): the
 * short card Atlas reads before every chat. The one line under the title
 * says so ([AboutCard.UNDER], both apps' words); then the switch, the weekly
 * "still right?" check when it is due (at most five lines, one tap each), a
 * draft Atlas made that waits for the owner's yes, and the lines of the card
 * by section - each with "Why?" (where it came from) and Remove.
 *
 * Nothing reaches the card without the owner's yes, every change is ONE
 * action ([JarvisRuntime.aboutAct]) that asks nothing first (the owner's own
 * tap on a card they can see) and is held while the link is down or stale,
 * like every memory write. A Health line says it stays on the PC. Read from
 * the PC when Brain shows it, on Refresh, and after a change from this phone
 * ([JarvisRuntime.aboutTick]); nothing of it is kept on the phone.
 *
 * "Hide memory lists and chat history" (Settings) replaces it with
 * [HiddenSection] until Show is confirmed (BrainScreen draws that pair).
 */
@Composable
internal fun AboutYouSection(canAct: Boolean) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    val tick by JarvisRuntime.aboutTick.collectAsState()
    var reads by remember { mutableIntStateOf(0) }
    var view by remember { mutableStateOf<AboutCard.View?>(null) }
    var missing by remember { mutableStateOf(false) }
    var readError by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }
    var whyOpen by remember { mutableStateOf(setOf<String>()) }
    // The weekly check's lines are fixed when it first shows: the card's own
    // order changes as lines are confirmed.
    var batch by remember { mutableStateOf(listOf<String>()) }
    var answered by remember { mutableStateOf(setOf<String>()) }
    var newLine by remember { mutableStateOf("") }
    var newSection by remember { mutableStateOf("") }

    LaunchedEffect(reads, tick) {
        when (val r = JarvisRuntime.aboutCard()) {
            is ApiResult.Ok -> {
                val v = AboutCard.parse(r.value)
                if (v == null) {
                    missing = true
                } else {
                    view = v
                    missing = false
                }
                readError = null
            }
            is ApiResult.Failed -> if (AboutCard.missing(r.error)) {
                missing = true
                readError = null
            } else {
                readError = JarvisRuntime.noticeFor(r.error)
            }
        }
    }

    // The weekly check's lines are fixed when it first shows, and dropped when it
    // is no longer due. Done here, not while drawing, so drawing writes nothing.
    LaunchedEffect(view) {
        val v = view
        if (v != null && v.enabled && v.checkDue) {
            if (batch.isEmpty()) {
                batch = v.checkItems.map { it.text }
                answered = emptySet()
            }
        } else if (batch.isNotEmpty()) {
            batch = emptyList()
            answered = emptySet()
        }
    }

    /** One action; the card is read again when it went through. */
    fun act(
        action: String,
        enabled: Boolean? = null,
        text: String? = null,
        section: String? = null,
        stillRight: Boolean? = null,
        after: (Boolean) -> Unit = {},
    ) {
        if (busy) return
        busy = true
        said = null
        scope.launch {
            try {
                val (changed, sentence) = JarvisRuntime.aboutAct(action, enabled, text, section, stillRight)
                said = sentence
                after(changed)
            } finally {
                busy = false
            }
        }
    }

    Section(AboutCard.TITLE, trailing = { Quiet("Refresh", onClick = { reads += 1 }) }) {
        Plate {
            Text(AboutCard.UNDER, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            Gap(6)
            val shown = view
            val err = readError
            if (missing) {
                Text(AboutCard.MISSING, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                return@Plate
            }
            if (shown == null) {
                Text(
                    if (err != null) "Couldn't read the card: $err" else "Reading…",
                    style = MaterialTheme.typography.bodySmall,
                    color = if (err != null) chrome.warnInk else chrome.textLo,
                )
                return@Plate
            }
            if (err != null) {
                Text("Couldn't read it again: $err", style = MaterialTheme.typography.labelSmall,
                    color = chrome.warnInk)
            }
            said?.let {
                Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textMid,
                    modifier = Modifier.liveStatus())
            }
            if (!canAct) {
                Text(
                    "Not connected to the desktop, so changes wait until the link is back.",
                    style = MaterialTheme.typography.labelSmall,
                    color = chrome.textLo,
                )
            }

            // The switch.
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(
                    if (shown.enabled) AboutCard.ON_NOTE else AboutCard.OFF_NOTE,
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textMid,
                    modifier = Modifier.weight(1f),
                )
                Quiet(
                    if (shown.enabled) AboutCard.TURN_OFF else AboutCard.TURN_ON,
                    enabled = canAct && !busy,
                    onClick = { act(AboutCard.SWITCH, enabled = !shown.enabled) },
                )
            }

            // The weekly "still right?" check: at most five lines, one tap each.
            if (shown.enabled && shown.checkDue) {
                val asking = batch.filter { it !in answered }
                    .mapNotNull { t -> shown.lines.firstOrNull { it.text == t } }
                if (asking.isNotEmpty()) {
                    Gap(12)
                    Text(AboutCard.CHECK_TITLE, style = MaterialTheme.typography.labelLarge, color = chrome.textHi)
                    Text(AboutCard.CHECK_DETAIL, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                    asking.forEach { line ->
                        Gap(8)
                        Column(Modifier.fillMaxWidth()) {
                            Text(line.text, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                for (right in listOf(true, false)) {
                                    Quiet(
                                        if (right) AboutCard.STILL_RIGHT else AboutCard.NOT_ANY_MORE,
                                        color = if (right) null else chrome.badInk,
                                        enabled = canAct && !busy,
                                        onClick = {
                                            act(AboutCard.CHECK_ANSWER, text = line.text, stillRight = right) { changed ->
                                                if (changed) {
                                                    answered = answered + line.text
                                                    if (answered.size >= batch.size) {
                                                        batch = emptyList()
                                                        answered = emptySet()
                                                        scope.launch {
                                                            val (_, note) = JarvisRuntime.aboutAct(AboutCard.CHECK_DONE)
                                                            said = note
                                                        }
                                                    }
                                                }
                                            }
                                        },
                                    )
                                }
                            }
                        }
                    }
                    Gap(6)
                    Quiet(
                        AboutCard.CHECK_LATER,
                        enabled = canAct && !busy,
                        onClick = {
                            act(AboutCard.CHECK_LATER_ACTION) { changed ->
                                if (changed) {
                                    batch = emptyList()
                                    answered = emptySet()
                                }
                            }
                        },
                    )
                }
            }

            // A draft that waits for the owner's yes.
            shown.draft?.let { draft ->
                Gap(12)
                Text(AboutCard.DRAFT_TITLE, style = MaterialTheme.typography.labelLarge, color = chrome.textHi)
                draft.added.forEach {
                    Text(AboutCard.DRAFT_ADD + it, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                }
                draft.removed.forEach {
                    Text(AboutCard.DRAFT_REMOVE + it, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Quiet(AboutCard.USE_IT, enabled = canAct && !busy, onClick = { act(AboutCard.APPROVE) })
                    Quiet(AboutCard.NOT_NOW, enabled = canAct && !busy, onClick = { act(AboutCard.REJECT) })
                }
            }

            // The card, by section.
            if (shown.lines.isEmpty()) {
                Gap(8)
                Text(AboutCard.EMPTY, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            }
            shown.sections.forEach { section ->
                Gap(12)
                Text(section, style = MaterialTheme.typography.labelLarge, color = chrome.textHi)
                shown.under(section).forEach { line ->
                    Gap(6)
                    val open = line.text in whyOpen
                    Column(Modifier.fillMaxWidth()) {
                        Text(line.text, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                        Text(
                            AboutCard.confirmedWords(line.confirmed) +
                                (if (line.localOnly) " · ${AboutCard.LOCAL_ONLY}" else ""),
                            style = MaterialTheme.typography.labelSmall,
                            color = chrome.textLo,
                        )
                        if (open && line.why.isNotEmpty()) {
                            Text(line.why, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
                        }
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Quiet(
                                if (open) AboutCard.WHY_HIDE else AboutCard.WHY,
                                onClick = {
                                    whyOpen = if (open) whyOpen - line.text else whyOpen + line.text
                                },
                            )
                            Quiet(
                                AboutCard.REMOVE,
                                color = chrome.badInk,
                                enabled = canAct && !busy,
                                onClick = { act(AboutCard.REMOVE_LINE, text = line.text) },
                            )
                        }
                    }
                }
            }

            // Make a draft, and write a line yourself.
            Gap(12)
            if (shown.enabled) {
                Quiet(AboutCard.MAKE_DRAFT, enabled = canAct && !busy, onClick = { act(AboutCard.PROPOSE) })
            }
            Gap(6)
            LineField(newLine, AboutCard.ADD_PLACEHOLDER) { newLine = it }
            Gap(4)
            LineField(newSection, AboutCard.SECTION_PLACEHOLDER) { newSection = it }
            Quiet(
                AboutCard.ADD_LINE,
                enabled = canAct && !busy && newLine.isNotBlank(),
                onClick = {
                    act(AboutCard.ADD, text = newLine, section = newSection.ifBlank { null }) { changed ->
                        if (changed) {
                            newLine = ""
                            newSection = ""
                        }
                    }
                },
            )
        }
    }
}

/** One plain line of text to type, with its hint showing while it is empty. */
@Composable
private fun LineField(value: String, hint: String, onChange: (String) -> Unit) {
    val chrome = LocalChrome.current
    Box(Modifier.fillMaxWidth().heightIn(min = 48.dp)) {
        if (value.isEmpty()) {
            Text(hint, style = MaterialTheme.typography.bodyMedium, color = chrome.textLo)
        }
        BasicTextField(
            value = value,
            onValueChange = { if (it.length <= 240) onChange(it) },
            textStyle = MaterialTheme.typography.bodyMedium.copy(color = chrome.textHi),
            cursorBrush = SolidColor(chrome.textHi),
            singleLine = true,
            modifier = Modifier.fillMaxWidth().semantics { contentDescription = hint },
        )
    }
}
