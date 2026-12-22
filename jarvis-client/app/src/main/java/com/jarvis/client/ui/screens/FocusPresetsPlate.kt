package com.jarvis.client.ui.screens

import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.LinkState
import com.jarvis.client.net.FocusPresets
import com.jarvis.client.net.StartupPreset
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Kicker
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Rule
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/**
 * The focus-preset selector (owner decision 2026-10-18). ONE contract
 * (`backend/jarvis_presets.py` -> `backend/fixtures/work_presets.json`) supplies
 * every word about a preset; this file adds only local UI labels.
 *
 * Two surfaces, the same list:
 *  - a chip above the composer, showing the current preset; tapping opens the
 *    list with one "Use this preset" button per preset;
 *  - a Settings -> Hardware "Focus presets" plate, replacing the old work
 *    setups plate in the same section.
 *
 * Nothing auto-applies: each button asks the runtime to post the contract's one
 * apply action; the runtime then watches the PC's own lane and refreshes the
 * list. EVERY row this list draws is a local preset, and the PC's own apply
 * route applies one with NO approval card - the heavy ones included since
 * 2026-11-16. The Cloud row is the only preset whose own pick still raises one
 * card; the PC sends it as a separate `cloud_preset` row, which this list does
 * not draw, so no row here can claim a card that never comes. Every press is
 * disabled while the link is stale (rule 4), and a pending preset shows the
 * PC's "being prepared" words and no button.
 *
 * A PRESS BELONGS TO THE RUNTIME, NOT TO THIS SCREEN (owner report 2026-11-21).
 * The owner tapped General, went to another menu, and the phone lost the
 * request while the PC kept loading it - so the row came back pressable. The
 * press now runs on the runtime's own scope ([JarvisRuntime.useFocusPresetNow])
 * and this file reads both halves of its state from the runtime:
 * [JarvisRuntime.presetApplying] keeps the pressed row on
 * [FocusPresets.PENDING] and every other button disabled, and
 * [JarvisRuntime.presetNotice] carries the sentence the PC or the runtime
 * answered with. Neither is remembered here, so leaving and returning to Brain
 * cannot lose either one.
 */
@Composable
fun FocusPresetChip(link: LinkState, stale: Boolean) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    val read by JarvisRuntime.focusPresets.collectAsState()
    // The press's state lives on the runtime (see the KDoc above), so a
    // rotation and a trip to another screen both come back to the same busy
    // row and the same notice. `open` stays saveable for the same reason it
    // always was: it decides what is on screen, and a rotation must not close
    // the list the owner had open.
    val applying by JarvisRuntime.presetApplying.collectAsState()
    val notice by JarvisRuntime.presetNotice.collectAsState()
    val noticeId by JarvisRuntime.presetNoticeId.collectAsState()
    var open by rememberSaveable { mutableStateOf(false) }
    LaunchedEffect(Unit) { JarvisRuntime.refreshFocusPresets() }
    val view = (read as? FocusPresets.Read.Loaded)?.view
    Column(Modifier.fillMaxWidth()) {
        Row(
            Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            Quiet(
                if (view == null) FocusPresets.CHOOSE else FocusPresets.chipLabel(view),
                color = if (view?.current != null) chrome.okInk else chrome.textMid,
                onClick = { open = !open },
            )
            if (open) Quiet("Close", color = chrome.textLo, onClick = { open = false })
            if (read is FocusPresets.Read.Failed) {
                Quiet("Refresh", color = chrome.textMid) { scope.launch { JarvisRuntime.refreshFocusPresets() } }
            }
        }
        if (open) {
            Gap(6)
            FocusPresetList(
                view = view,
                link = link,
                stale = stale,
                busy = applying,
                notice = notice,
                noticeId = noticeId,
                onUse = { id, size -> JarvisRuntime.useFocusPresetNow(id, size) },
            )
        }
        // Open, the list says this itself, by the button.
        notice?.takeIf { !open || view == null }?.let {
            Text(
                it,
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textMid,
                modifier = Modifier.liveStatus(),
            )
        }
    }
}

/**
 * "Focus presets" in Settings -> Hardware: the same contract words, with the
 * current preset marked and one asked action each. It replaces the old work
 * setups plate in [HardwarePlate], not a second catalogue.
 */
@Composable
internal fun FocusPresetsSection(canAct: Boolean) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    val read by JarvisRuntime.focusPresets.collectAsState()
    val applying by JarvisRuntime.presetApplying.collectAsState()
    val notice by JarvisRuntime.presetNotice.collectAsState()
    val noticeId by JarvisRuntime.presetNoticeId.collectAsState()
    LaunchedEffect(Unit) { JarvisRuntime.refreshFocusPresets() }
    val view = (read as? FocusPresets.Read.Loaded)?.view
    Gap(12)
    Rule()
    Gap(8)
    Kicker(FocusPresets.TITLE, Modifier.semantics { heading() })
    Gap(4)
    // What a preset changes, and the one rule the rows cannot show: picking a
    // local row applies it straight away with NO card - every row since
    // 2026-11-16, the heavy ones included - and only the same preset asked for
    // in chat still raises its card. The words live in net/FocusPresets.kt
    // (HOW_PICKING_WORKS) so FocusPresetsTest can hold them against the PC's own
    // rule; no preset id is typed here, so this sentence cannot drift from a
    // hand-typed list the way the old "Coding and Medical raise one card" did.
    // Everything else the old paragraph said is drawn on the row itself, or is
    // said by the PC when the button is pressed (the audit of 2026-11-16,
    // finding 5): a heavy preset's cost - the other models paused - sits on its
    // own row above the button, and each row's model line names its model and
    // card. The old "Fast uses the 2080 SUPER" sentence was a hand-typed copy of
    // the Fast row's own model line, so it is gone with the rest.
    Text(
        FocusPresets.HOW_PICKING_WORKS,
        style = MaterialTheme.typography.bodySmall,
        color = chrome.textMid,
    )
    if (view == null) {
        val currentRead = read
        val failure = when (currentRead) {
            is FocusPresets.Read.Failed -> currentRead.words
            FocusPresets.Read.NotAsked -> FocusPresets.ASKING
            else -> FocusPresets.UPDATE
        }
        Gap(8)
        Text(failure, style = MaterialTheme.typography.bodySmall, color = chrome.warnInk)
        Gap(6)
        Quiet("Try again", color = chrome.textMid) { scope.launch { JarvisRuntime.refreshFocusPresets() } }
        return
    }
    FocusPresetList(
        view = view,
        link = LinkState.CONNECTED,
        stale = !canAct,
        busy = applying,
        notice = notice,
        noticeId = noticeId,
        onUse = { id, size -> JarvisRuntime.useFocusPresetNow(id, size) },
    )
    // The PC's cloud setting, said once and read-only: the phone has no switch
    // for it (turning escalation on is a loosening that needs the PC's card).
    view.cloud?.let { cloud ->
        Gap(6)
        Text(
            FocusPresets.cloudLine(cloud),
            style = MaterialTheme.typography.labelSmall,
            color = chrome.textMid,
        )
    }
    view.startup?.let { saved -> StartupPresetRows(view, saved, canAct) }
}

/**
 * The start-up preset (2026-12-12): the PC's "Now:" line and one button per
 * preset the PC could load, plus one that clears the setting. Setting one
 * raises the PC's card and waits on it (held while the link is catching up);
 * clearing is done at once. Every name comes from the PC's own list.
 */
@Composable
private fun StartupPresetRows(view: FocusPresets.View, saved: StartupPreset.Saved, canAct: Boolean) {
    val chrome = LocalChrome.current
    // The press and its sentence live in the runtime, so a trip to another
    // screen while the PC's card waits does not lose them.
    val busy by JarvisRuntime.startupPresetBusy.collectAsState()
    val notice by JarvisRuntime.startupPresetNotice.collectAsState()
    fun press(id: String?) = JarvisRuntime.setStartupPresetNow(id)
    Gap(12)
    Kicker(StartupPreset.TITLE, Modifier.semantics { heading() })
    Gap(4)
    Text(
        StartupPreset.nowLine(saved) { id -> view.preset(id)?.title },
        style = MaterialTheme.typography.bodySmall,
        color = chrome.textHi,
    )
    if (saved.why.isNotEmpty()) {
        Gap(2)
        Text(saved.why, style = MaterialTheme.typography.labelSmall, color = chrome.warnInk)
    }
    Gap(4)
    Text(StartupPreset.HOW, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
    for (preset in view.presets) {
        if (preset.pending || preset.id == saved.preset) continue
        Gap(4)
        Quiet(
            StartupPreset.useLabel(preset.title),
            color = chrome.textMid,
            enabled = canAct && !busy,
        ) { press(preset.id) }
    }
    if (saved.preset.isNotEmpty()) {
        Gap(4)
        Quiet(StartupPreset.CLEAR, color = chrome.textMid, enabled = !busy) { press(null) }
    }
    notice?.let {
        Gap(6)
        Text(
            it,
            style = MaterialTheme.typography.bodySmall,
            color = chrome.textMid,
            modifier = Modifier.liveStatus(),
        )
    }
}

/**
 * One row per preset, drawn closed: the title (with its CHOSEN mark), the focus
 * words, the model/lane line, any heavy-cost sentence, the blocker and the "Use
 * this" button. The prose - `what`, the helper line, "What it is for:" and "What
 * it is worse at:" - waits behind one "Why this one" tap per row (the audit of
 * 2026-11-15). Folded, never removed: opening the row draws every one of them, so
 * nothing the contract says has become unreachable.
 *
 * [busy] is [JarvisRuntime.presetApplying]'s id, passed down instead of being
 * remembered per screen: the press runs on the runtime's long-lived scope, so
 * the pressed row says [FocusPresets.PENDING] and every other button stays
 * disabled for as long as the PC is preparing the model - across a trip to
 * another screen and back (owner report 2026-11-21).
 */
@Composable
private fun FocusPresetList(
    view: FocusPresets.View?,
    link: LinkState,
    stale: Boolean,
    busy: String?,
    notice: String?,
    noticeId: String?,
    onUse: (String, Int?) -> Unit,
) {
    val chrome = LocalChrome.current
    if (view == null) {
        Text(FocusPresets.UPDATE, style = MaterialTheme.typography.bodySmall, color = chrome.warnInk)
        return
    }
    FocusPresets.statusBox(view, busy, notice, noticeId)?.let { (words, ok) ->
        val ink = if (ok) chrome.okInk else chrome.warnInk
        Gap(6)
        Text(
            words,
            style = MaterialTheme.typography.titleSmall,
            color = ink,
            modifier = Modifier
                .fillMaxWidth()
                .border(2.dp, ink, RoundedCornerShape(8.dp))
                .padding(10.dp)
                .liveStatus(),
        )
    }
    Gap(6)
    for (p in view.presets) {
        Gap(8)
        Rule()
        Gap(6)
        // The owner's audit of 2026-11-15: each of the ten rows printed five blocks
        // of prose - about 2,000 characters for Coding alone - so the list read as
        // one wall of text. The owner's choice: a row opens at one line, and the
        // rest waits behind ONE tap per preset.
        //
        // Drawn with the row CLOSED: the title (with its CHOSEN mark), `focus`, the
        // model/lane line, any heavy-cost sentence, the blocker, and the Use
        // button. Behind "Why this one": `what`, the helper line, and the "What it
        // is for:" / "What it is worse at:" blocks. The prose was folded, not
        // deleted: every word is still drawn once the row is opened, so nothing the
        // contract says has become unreachable.
        //
        // Measured on the shipped fixture: the ten rows total 9,703 characters
        // with every word out, and the Coding row alone is 1,944 - so this is a
        // fold across the whole list, not a tidy on one row. Closed, the ten draw
        // 1,752. `show` is a plain `remember`, like HardwarePlate's command fold: a
        // fold that closes on a rotation is a row to open again, never a control
        // that can come back stuck.
        var show by remember { mutableStateOf(false) }
        val helper = FocusPresets.helperLine(p)
        val hasDetail = p.what.isNotBlank() || helper != null || p.cost.isNotBlank() || p.worse.isNotBlank() || p.whyModel.isNotBlank()
        // The mark says what the PC's own lane says: "Current" only while the
        // saved preset's lane IS the lane its chat uses; when the PC restarted
        // and reconciled onto another lane, the row says that instead. The
        // 2026-11-18 audit named this: a "Current" badge beside a different
        // running model is the same lie as an unread switch drawn as off.
        val title = buildString {
            append(p.title)
            FocusPresets.rowMark(view, p)?.let { append(" - ").append(it) }
        }
        Text(title, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
        if (p.focus.isNotBlank()) {
            Text(p.focus, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
        }
        Gap(2)
        Text(FocusPresets.modelLine(p), style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
        // The owner's ask (2026-11-17): a preset's measured speed is ON the row,
        // closed, with no tap, no expand control and no "use this" menu - and a
        // preset nobody measured says so instead of showing 0. The visible line
        // keeps the short "44.9 tok/s" form; the screen reader is given the same
        // line as words (the unit spelled out, the day in words, the PC's note),
        // because "tok/s" would otherwise be read "tok slash s" (2026-11-17).
        Text(
            FocusPresets.speedLine(p),
            style = MaterialTheme.typography.labelSmall,
            color = chrome.textMid,
            modifier = Modifier.clearAndSetSemantics {
                contentDescription = FocusPresets.speedSpoken(p)
            },
        )
        if (hasDetail) {
            Quiet(
                if (show) "Hide why" else "Why this one",
                color = chrome.textMid,
            ) { show = !show }
        }
        if (show) {
            if (p.what.isNotBlank()) {
                Text(FocusPresets.WHY, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            }
            Text(p.what, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            helper?.let {
                Text(FocusPresets.HELPER + " " + it, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
            }
            if (p.cost.isNotBlank()) {
                Text(FocusPresets.COST, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            }
            Text(p.cost, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            Text(FocusPresets.WORSE, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            Text(p.worse, style = MaterialTheme.typography.bodySmall, color = chrome.warnInk)
            if (p.whyModel.isNotBlank()) {
                Text(FocusPresets.MODEL_REASON, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                Text(p.whyModel, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            }
        }
        // A heavy preset is offered like every other one (2026-11-02): the PC's
        // pooled three-card lane applies it. What it costs - all three cards, the other
        // models paused while it runs - is said here, before the button.
        FocusPresets.heavyCost(p).takeIf { it.isNotBlank() }?.let {
            Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.warnInk)
        }
        val blocker = FocusPresets.blocker(view, p, stale = stale, linkUp = link == LinkState.CONNECTED)
        Gap(6)
        // What the last press on THIS row answered, right where the button is.
        if (noticeId == p.id && busy == null) {
            notice?.let {
                Text(
                    it,
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.warnInk,
                    modifier = Modifier.liveStatus(),
                )
                Gap(4)
            }
        }
        if (blocker != null) {
            Text(blocker, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
        } else {
            Secondary(
                // The owner's report of 2026-11-21: "the preset should finish
                // loading even if i exit the app or go to another menu". The row
                // says what is happening for as long as the PC is loading it,
                // and every other button waits - one load at a time.
                text = if (busy == p.id) FocusPresets.PENDING else FocusPresets.USE_THIS,
                enabled = busy == null,
                modifier = Modifier.fillMaxWidth(),
                onClick = { onUse(p.id, null) },
            )
            // The memory-size slider (2026-12-02): General's measured stops, each a
            // real button. Pressing one applies this preset at that size - the same
            // press as above with one more number. The mark is the PC's own
            // `windows.chosen`, never the last press.
            p.windows?.let { w ->
                Gap(6)
                Text(
                    FocusPresets.WINDOW_WORDS,
                    style = MaterialTheme.typography.labelSmall,
                    color = chrome.textMid,
                )
                Gap(4)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    for (stop in w.stops) {
                        Secondary(
                            text = if (stop.ctx == w.chosen) "${stop.label} - chosen" else stop.label,
                            enabled = busy == null,
                            modifier = Modifier.weight(1f),
                            onClick = { onUse(p.id, stop.ctx) },
                        )
                    }
                }
                for (stop in w.stops) {
                    if (stop.words.isNotBlank()) {
                        Text(
                            "${stop.label}: ${stop.words}",
                            style = MaterialTheme.typography.labelSmall,
                            color = chrome.textLo,
                        )
                    }
                }
            }
        }
    }
    // BOTH halves of "which preset" are drawn under the rows: what the PC saved
    // as picked (the marks above), and what its chat is really on now, in its
    // own words. The desktop draws the same lane line, so this is parity, not a
    // new claim - and when the two disagree, the second line says the picked
    // preset is not the one running. A PC that sends no lane draws neither
    // sentence: nothing is guessed from silence.
    FocusPresets.runningLine(view)?.let {
        Gap(4)
        Text(
            it,
            style = MaterialTheme.typography.labelSmall,
            color = chrome.textMid,
            modifier = Modifier.liveStatus(),
        )
    }
    FocusPresets.chosenElsewhereLine(view)?.let {
        Text(
            it,
            style = MaterialTheme.typography.labelSmall,
            color = chrome.warnInk,
            modifier = Modifier.liveStatus(),
        )
    }
    Gap(4)
    Text(
        "These are combinations of models already on your PC; there is no catalogue here and no search.",
        style = MaterialTheme.typography.labelSmall,
        color = chrome.textLo,
    )
}
