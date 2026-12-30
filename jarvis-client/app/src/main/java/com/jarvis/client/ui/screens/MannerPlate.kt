package com.jarvis.client.ui.screens

import com.jarvis.client.ui.parts.rememberSwitchMove
import com.jarvis.client.ui.parts.chargeSweep
import com.jarvis.client.ui.parts.Toggle
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.selection.toggleable
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Switch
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
import androidx.compose.ui.semantics.Role
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.Manner
import com.jarvis.client.net.WriteLikeMe
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/**
 * "How Atlas talks" on Mind ([Manner], the owner's decision of 2026-09-25) -
 * the desktop's Settings -> How Atlas talks, in the same words: on the
 * phone, settings for a PC feature live on Mind.
 *
 * ONE list, from the PC. Since 2026-10-28 the same `GET /api/manner` answer
 * carries the ten personality presets (plus the owner's saved ones, §27.7), so
 * this screen draws THAT list - titles, descriptions and order exactly as the
 * PC sends them - and marks the PC's own `personality` as in use. The desktop's
 * Settings panel draws the same answer and hides the same legacy warm/plain
 * pair (`manner-settings.js` `paintPersona()`); before this the phone marked
 * "Plain" whenever the PC was on any preset but Warm Collaborator, because
 * `manner` is derived on the PC - a screen naming a preset Atlas was not in.
 *
 * The PC's older Warm/Plain pair is still drawn when its answer has no
 * personality list (an older backend): the phone keeps working, and nothing
 * here pretends a list the PC did not send. Wording only - never what Atlas
 * does, asks or remembers - so neither choice raises an approval card. ONE tap
 * is ONE change, held on a stale link ([JarvisRuntime.setManner],
 * [JarvisRuntime.usePersonality]).
 *
 * What is NOT here, on purpose: the four tuning dials and "My personalities"
 * editor. Those are the desktop's (docs/ARCHITECTURE.md §8, "One-sided on
 * purpose"), and the screen says where they are in one line rather than
 * offering a weaker second control that could disagree with the PC's own.
 */
@Composable
internal fun MannerSection(canAct: Boolean) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var reads by remember { mutableIntStateOf(0) }
    // The PC's `manner` doorbell: a personality switched in the desktop's
    // Settings, the HUD's Presets menu or by the chat sentence re-reads this
    // plate, so the row marked "in use" is never a stale local copy.
    val tick by JarvisRuntime.mannerTick.collectAsState()
    var view by remember { mutableStateOf<Manner.View?>(null) }
    var missing by remember { mutableStateOf(false) }
    var readError by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }
    var humorBusy by remember { mutableStateOf(false) }
    var touchBusy by remember { mutableStateOf(false) }
    // "Write like me" (jarvis_voiceprint.py): the samples and their ON/OFF
    // switch, drawn under this same card by VoiceprintPlate.kt. A READ is
    // never held; the three writes are held on a stale link, here through the
    // runtime ([JarvisRuntime.setVoiceprintEnabled] and friends) and again on
    // the PC. No approval card anywhere: these are local settings.
    var vpReads by remember { mutableIntStateOf(0) }
    var vpView by remember { mutableStateOf<WriteLikeMe.View?>(null) }
    var vpMissing by remember { mutableStateOf(false) }
    var vpReadError by remember { mutableStateOf<String?>(null) }
    var vpBusy by remember { mutableStateOf(false) }
    var vpSaid by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(vpReads) {
        when (val r = JarvisRuntime.voiceprint()) {
            is ApiResult.Ok -> {
                val v = WriteLikeMe.parse(r.value)
                if (v == null) {
                    vpMissing = true
                } else {
                    vpView = v
                    vpMissing = false
                }
                vpReadError = null
            }
            is ApiResult.Failed -> if (WriteLikeMe.missing(r.error)) {
                vpMissing = true
                vpReadError = null
            } else {
                vpReadError = JarvisRuntime.noticeFor(r.error)
            }
        }
    }

    LaunchedEffect(reads, tick) {
        when (val r = JarvisRuntime.manner()) {
            is ApiResult.Ok -> {
                val v = Manner.parse(r.value)
                if (v == null) missing = true else {
                    view = v
                    missing = false
                }
                readError = null
            }
            is ApiResult.Failed -> if (Manner.missing(r.error)) {
                missing = true
                readError = null
            } else {
                readError = JarvisRuntime.noticeFor(r.error)
            }
        }
    }

    fun choose(id: String) {
        if (busy) return
        busy = true
        said = null
        scope.launch {
            try {
                said = JarvisRuntime.setManner(id)
            } finally {
                busy = false
                reads += 1
            }
        }
    }

    // ONE preset: the PC's own id, one field - never a `manner` word, which
    // would flatten the chosen preset and reset its dials on the PC.
    fun choosePersonality(preset: Manner.Personality) {
        if (busy) return
        busy = true
        said = null
        scope.launch {
            try {
                said = JarvisRuntime.usePersonality(preset.id, preset.title)
            } finally {
                busy = false
                reads += 1
            }
        }
    }

    // Humour (the owner's decision, 2026-09-27): a second, independent
    // switch on this same screen - off to start, no card either way.
    fun toggleHumor(on: Boolean) {
        if (humorBusy) return
        humorBusy = true
        said = null
        scope.launch {
            try {
                said = JarvisRuntime.setHumor(on)
            } finally {
                humorBusy = false
                reads += 1
            }
        }
    }

    // A personal touch (2026-12-12), e.g. "Match my style": one switch each,
    // no card either way, re-read afterwards so the switch is the PC's truth.
    fun toggleTouch(id: String, on: Boolean) {
        if (touchBusy) return
        touchBusy = true
        said = null
        scope.launch {
            try {
                said = JarvisRuntime.setTouch(id, on)
            } finally {
                touchBusy = false
                reads += 1
            }
        }
    }

    // Skepticism (2026-12-29): one level per tap, re-read afterwards.
    fun chooseSkepticism(level: String) {
        if (busy) return
        busy = true
        said = null
        scope.launch {
            try {
                said = JarvisRuntime.setSkepticism(level)
            } finally {
                busy = false
                reads += 1
            }
        }
    }

    // ONE tap is ONE change for "Write like me" too; the runtime holds each of
    // the three writes on a stale link and the PC holds them again. The re-read
    // after every write keeps the switch and the list the PC's truth.
    fun voiceprintWrite(action: suspend () -> String) {
        if (vpBusy) return
        vpBusy = true
        vpSaid = null
        scope.launch {
            try {
                vpSaid = action()
            } finally {
                vpBusy = false
                vpReads += 1
            }
        }
    }

    Section(Manner.TITLE, trailing = { Quiet("Refresh", onClick = { reads += 1 }) }) {
        Plate {
            val v = view
            val err = readError
            Text(v?.detail ?: Manner.DETAIL, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            Gap(6)
            when {
                missing -> Text(Manner.MISSING, style = MaterialTheme.typography.bodySmall,
                    color = chrome.textMid)
                v == null -> Text(
                    if (err != null) "Couldn't read it: $err" else "Reading…",
                    style = MaterialTheme.typography.bodySmall,
                    color = if (err != null) chrome.warnInk else chrome.textLo,
                )
                // The PC's list is the screen: same rows, same names, same
                // order, and the mark is the PC's own `personality`. The
                // legacy pair is not drawn beside it - two lists on one screen
                // is the disagreement this card exists to prevent.
                else -> {
                    if (v.hasPersonalities) {
                    Text(Manner.PERSONALITIES_TITLE, style = MaterialTheme.typography.titleSmall,
                        color = chrome.textHi)
                    v.personalities.forEach { preset ->
                        Gap(8)
                        val chosen = v.isCurrent(preset)
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            // "(in use)" as well as the colour: not by colour alone.
                            Text(if (chosen) "${preset.title} (in use)" else preset.title,
                                style = MaterialTheme.typography.titleSmall,
                                color = if (chosen) chrome.okInk else chrome.textHi,
                                modifier = Modifier.weight(1f))
                            if (!chosen) {
                                Quiet("Use this", enabled = canAct && !busy,
                                    onClick = { choosePersonality(preset) })
                            }
                        }
                        if (preset.description.isNotBlank()) {
                            Text(preset.description, style = MaterialTheme.typography.bodySmall,
                                color = chrome.textMid)
                        }
                    }
                    Gap(8)
                    Text(v.spoken, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                    Gap(6)
                    // The dials and "My personalities" are the desktop's; the
                    // phone says where they are instead of drawing a second,
                    // weaker humour control (the desktop hides its own too).
                    Text(Manner.DIALS_ON_PC, style = MaterialTheme.typography.labelSmall,
                        color = chrome.textLo)
                    Gap(12)
                } else {
                    v.choices.forEach { c ->
                        Gap(8)
                        val chosen = c.id == v.manner
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            // "(in use)" as well as the colour: not by colour alone.
                            Text(if (chosen) "${c.label} (in use)" else c.label,
                                style = MaterialTheme.typography.titleSmall,
                                color = if (chosen) chrome.okInk else chrome.textHi,
                                modifier = Modifier.weight(1f))
                            if (!chosen) {
                                Quiet("Use this", enabled = canAct && !busy, onClick = { choose(c.id) })
                            }
                        }
                        Text(c.why, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                    }
                    Gap(8)
                    Text(v.spoken, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                    Gap(12)
                    // One switch with its words: the row takes the taps and TalkBack
                    // reads the title with its on/off state.
                    val move = rememberSwitchMove(v.humor, big = false)
                    Row(
                        Modifier.chargeSweep(move)
                            .fillMaxWidth()
                            .toggleable(
                                value = v.humor,
                                enabled = canAct && !humorBusy,
                                role = Role.Switch,
                                onValueChange = { toggleHumor(it) },
                            ),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(v.humorTitle, style = MaterialTheme.typography.titleSmall,
                            color = chrome.textHi, modifier = Modifier.weight(1f))
                        Toggle(
                            checked = v.humor,
                            onCheckedChange = null,
                            enabled = canAct && !humorBusy,
                            move = move,
                        )
                    }
                    Text(v.humorDetail, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                    Gap(12)
                }
                    // Skepticism (2026-12-29): the PC's three levels, then its
                    // extra switch. An older PC sends neither.
                    v.skeptic?.let { s ->
                        Text(s.title, style = MaterialTheme.typography.titleSmall,
                            color = chrome.textHi)
                        Text(s.detail, style = MaterialTheme.typography.bodySmall,
                            color = chrome.textMid)
                        s.choices.forEach { c ->
                            Gap(8)
                            val chosen = c.id == s.level
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text(if (chosen) "${c.label} (in use)" else c.label,
                                    style = MaterialTheme.typography.titleSmall,
                                    color = if (chosen) chrome.okInk else chrome.textHi,
                                    modifier = Modifier.weight(1f))
                                if (!chosen) {
                                    Quiet("Use this", enabled = canAct && !busy,
                                        onClick = { chooseSkepticism(c.id) })
                                }
                            }
                            Text(c.why, style = MaterialTheme.typography.bodySmall,
                                color = chrome.textMid)
                        }
                        Gap(8)
                        Row(
                            Modifier
                                .fillMaxWidth()
                                .toggleable(
                                    value = s.check,
                                    enabled = canAct && !touchBusy,
                                    role = Role.Switch,
                                    onValueChange = { toggleTouch("skeptic_check", it) },
                                ),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Text(s.checkTitle, style = MaterialTheme.typography.titleSmall,
                                color = chrome.textHi, modifier = Modifier.weight(1f))
                            Switch(checked = s.check, enabled = canAct && !touchBusy,
                                onCheckedChange = null)
                        }
                        Text(s.checkDetail, style = MaterialTheme.typography.bodySmall,
                            color = chrome.textMid)
                        Gap(12)
                    }
                    // Personal touches (2026-12-12): the PC's own list, one
                    // switch each, drawn the same way as humour above. An
                    // older PC sends none and nothing is drawn.
                    v.touches.forEach { t ->
                        Row(
                            Modifier
                                .fillMaxWidth()
                                .toggleable(
                                    value = t.on,
                                    enabled = canAct && !touchBusy,
                                    role = Role.Switch,
                                    onValueChange = { toggleTouch(t.id, it) },
                                ),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Text(t.title, style = MaterialTheme.typography.titleSmall,
                                color = chrome.textHi, modifier = Modifier.weight(1f))
                            Switch(checked = t.on, enabled = canAct && !touchBusy,
                                onCheckedChange = null)
                        }
                        if (t.detail.isNotBlank()) {
                            Text(t.detail, style = MaterialTheme.typography.bodySmall,
                                color = chrome.textMid)
                        }
                        Gap(12)
                    }
                    // "Write like me" (PR #665's UI): the owner's own samples
                    // and their switch, under the same "How Atlas talks"
                    // card. An older PC says so in one line instead of drawing
                    // controls that could only fail.
                    val vpErr = vpReadError
                    when {
                        vpMissing -> Text(WriteLikeMe.MISSING,
                            style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                        vpView == null && vpErr != null -> Text(
                            "Couldn't read it: $vpErr",
                            style = MaterialTheme.typography.bodySmall, color = chrome.warnInk,
                        )
                        vpView == null -> Text("Reading…",
                            style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
                        else -> {
                            VoiceprintPlate(
                                canAct = canAct,
                                view = vpView,
                                busy = vpBusy,
                                said = vpSaid,
                                onToggle = { on -> voiceprintWrite { JarvisRuntime.setVoiceprintEnabled(on) } },
                                onAdd = { text -> voiceprintWrite { JarvisRuntime.addVoiceprint(text) } },
                                onForget = { sample -> voiceprintWrite { JarvisRuntime.forgetVoiceprint(sample.id) } },
                            )
                            // The guided training (2026-12-10): kinds of writing, two
                            // drafts, a pick, a score. Its own state; a change re-reads
                            // the list above.
                            Gap(8)
                            VoiceprintTrainingPlate(canAct = canAct, onChanged = { vpReads += 1 })
                        }
                    }
                }
            }
            said?.let {
                Gap(6)
                Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textMid,
                    modifier = Modifier.liveStatus())
            }
        }
    }
}
