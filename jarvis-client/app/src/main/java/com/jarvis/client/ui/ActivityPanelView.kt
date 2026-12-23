package com.jarvis.client.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.systemBars
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.windowInsetsPadding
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
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.jarvis.client.Activity
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.LinkState
import com.jarvis.client.data.ActivityPanelMode
import com.jarvis.client.net.ActivityPanel
import com.jarvis.client.net.CardWords
import com.jarvis.client.net.PendingItem
import com.jarvis.client.net.Steps
import com.jarvis.client.ui.parts.Dot
import com.jarvis.client.ui.parts.Meter
import com.jarvis.client.ui.parts.Pill
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.pressable
import com.jarvis.client.ui.parts.rememberTickingNow
import com.jarvis.client.ui.theme.Chrome
import com.jarvis.client.ui.theme.LocalChrome
import com.jarvis.client.ui.theme.LocalRadii
import kotlinx.coroutines.launch

/**
 * The live activity panel inside the app (the owner's request of 2026-12-14,
 * modelled on the floating task panel he liked in Claude's own app): a small
 * pill at the top of every screen while Atlas works, and a panel that opens
 * from it with the step Atlas is on, the last few things it did, and Stop and
 * Pause.
 *
 * What it shows is [ActivityPanel]'s - step numbers, tool names and times,
 * never what is on a screen or what is typed (security audit L4). It decides
 * nothing: a waiting card is only OPENED from here ([onOpenCard], the same
 * path as [com.jarvis.client.ui.approval.CardWaitingLine]); Stop and Pause are
 * the phone's existing calls, which only ever make Atlas do less.
 *
 * Drawn as an overlay above every screen, so the panel SWALLOWS taps on its
 * own body (DEF-113's lesson: a tap on an overlay must never reach a control
 * underneath that the tap did not name). Outside the pill and the panel the
 * empty Box lets touches through.
 */
/** Whether Home's list, with its approval cards, is on screen. */
object HomeCardList {
    var shown by mutableIntStateOf(0)
}

@Composable
fun ActivityPanelHost(
    pending: List<PendingItem>,
    onOpenCard: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    val settings = JarvisRuntime.settings
    val mode by settings.activityPanel.collectAsState()
    if (mode == ActivityPanelMode.OFF) return
    val controls by settings.activityPanelControls.collectAsState()
    val activity by JarvisRuntime.activity.collectAsState()
    val detail by JarvisRuntime.activityDetail.collectAsState()
    val log by JarvisRuntime.panelLog.collectAsState()
    val run by JarvisRuntime.panelRun.collectAsState()
    val taskNow by JarvisRuntime.taskNow.collectAsState()
    val link by JarvisRuntime.link.collectAsState()
    val stale by JarvisRuntime.stale.collectAsState()
    val linkUp = link == LinkState.CONNECTED && !stale
    // Once a second while a run is going (the chip's clock), once a quarter
    // minute otherwise (only "Done" fading to "Nothing running" moves then).
    val nowMs = rememberTickingNow(run, if (run?.endedMs == null && run != null) 1_000L else 15_000L)

    var open by rememberSaveable { mutableStateOf(false) }
    // The run the owner closed the panel on; it stays closed for that run.
    var closedFor by rememberSaveable { mutableStateOf<Long?>(null) }
    val opensItself = ActivityPanel.opensItself(mode, log, run, closedFor)
    LaunchedEffect(opensItself) { if (opensItself) open = true }

    // On Home the card is already there to be tapped: a pill saying it again
    // only covers the status line.
    val onHomeList = HomeCardList.shown > 0
    if (onHomeList && pending.isNotEmpty()) return
    val pillShown = ActivityPanel.pillShown(run, nowMs)
    if (!open && !pillShown) return

    val chip = ActivityPanel.chip(activity, linkUp, pending.size, run, nowMs)
    val current = ActivityPanel.current(activity, detail)
    Box(
        modifier
            .fillMaxSize()
            .windowInsetsPadding(WindowInsets.systemBars)
            .padding(horizontal = 12.dp, vertical = 8.dp)
            // Below Home's status line, not on top of its words.
            .padding(top = if (onHomeList) 48.dp else 0.dp),
        contentAlignment = Alignment.TopEnd,
    ) {
        if (open) {
            PanelBody(
                chip = chip,
                current = current,
                activity = activity,
                detail = detail,
                rows = ActivityPanel.rows(log, running = run?.endedMs == null && run != null),
                nowLines = taskNow.take(3).map(ActivityPanel::nowLine),
                pending = pending,
                controls = controls,
                // Field test 2026-12-18, finding 7: "Open the card" went to
                // Home but the panel stayed drawn on top of it (and the card's
                // Approve and Deny under it), so it read as doing nothing.
                // Opening a card closes the panel for this run, the same as
                // its own close button.
                onOpenCard = { id ->
                    open = false
                    closedFor = run?.startedMs
                    onOpenCard(id)
                },
                onClose = {
                    open = false
                    closedFor = run?.startedMs
                },
            )
        } else {
            PanelPill(chip, current, onOpen = { open = true })
        }
    }
}

/** The small collapsed pill: a dot, the status word and the current step. */
@Composable
private fun PanelPill(chip: ActivityPanel.Chip, current: String?, onOpen: () -> Unit) {
    val chrome = LocalChrome.current
    val shape = LocalRadii.current.chipShape
    Row(
        Modifier
            .widthIn(max = 300.dp)
            .clip(shape)
            .background(chrome.surface2)
            .border(1.dp, chrome.hairlineStrong, shape)
            .pressable(onClick = onOpen)
            .padding(horizontal = 12.dp, vertical = 8.dp)
            .semantics { liveRegion = LiveRegionMode.Polite },
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Dot(markColor(chip.state, chrome))
        Spacer(Modifier.width(8.dp))
        Text(
            listOfNotNull(chip.text, current).joinToString(" · "),
            style = MaterialTheme.typography.labelMedium,
            color = chrome.textHi,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
    }
}

@Composable
private fun PanelBody(
    chip: ActivityPanel.Chip,
    current: String?,
    activity: Activity,
    detail: String?,
    rows: List<ActivityPanel.Row>,
    nowLines: List<String>,
    pending: List<PendingItem>,
    controls: Boolean,
    onOpenCard: (String) -> Unit,
    onClose: () -> Unit,
) {
    val chrome = LocalChrome.current
    val shape = LocalRadii.current.cardShape
    val scope = rememberCoroutineScope()
    val swallow = remember { MutableInteractionSource() }
    Column(
        Modifier
            .widthIn(max = 360.dp)
            .fillMaxWidth()
            .clip(shape)
            .background(chrome.surface1)
            .border(1.dp, chrome.hairlineStrong, shape)
            // Swallows a tap on the panel's own body, so it never reaches the
            // screen underneath (see the class doc).
            .clickable(interactionSource = swallow, indication = null, onClick = {})
            .padding(12.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(
                ActivityPanel.TITLE,
                style = MaterialTheme.typography.titleSmall,
                color = chrome.textHi,
                modifier = Modifier.weight(1f).semantics { heading() },
            )
            Quiet("Clear", color = chrome.textMid) { JarvisRuntime.clearPanel() }
            Quiet("Close", color = chrome.textMid, onClick = onClose)
        }
        // The step it is on, with where and how far.
        val progress = ActivityPanel.progress(detail)?.takeIf { ActivityPanel.busy(activity) }
        if (progress != null) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                progress.where?.let { Pill(it.label) }
                Spacer(Modifier.width(8.dp))
                Text(progress.line(), style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
            }
            Spacer(Modifier.padding(top = 6.dp))
            Meter(progress.step.toFloat() / progress.of.coerceAtLeast(1))
            Spacer(Modifier.padding(top = 8.dp))
        } else if (current != null) {
            Text(current, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
            Spacer(Modifier.padding(top = 8.dp))
        }
        nowLines.forEach {
            Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        }
        ActivityPanel.summary(rows)?.let {
            Spacer(Modifier.padding(top = 4.dp))
            Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
        }
        Spacer(Modifier.padding(top = 6.dp))
        val shown = rows.takeLast(ActivityPanel.SHOWN)
        if (shown.isEmpty()) {
            Text(ActivityPanel.EMPTY, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
        } else {
            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                shown.forEach { row -> PanelRow(row, chrome) }
            }
        }
        Spacer(Modifier.padding(top = 10.dp))
        Row(verticalAlignment = Alignment.CenterVertically) {
            Dot(markColor(chip.state, chrome))
            Spacer(Modifier.width(8.dp))
            Text(
                chip.text,
                style = MaterialTheme.typography.labelMedium,
                color = chrome.textHi,
                modifier = Modifier.weight(1f).semantics { liveRegion = LiveRegionMode.Polite },
            )
        }
        val waiting = CardWords.waiting(pending)
        if (waiting != null) {
            Quiet("Open the card: ${waiting.title}", maxLines = 1, overflow = TextOverflow.Ellipsis) {
                onOpenCard(waiting.id)
            }
        }
        if (controls && ActivityPanel.busy(activity)) {
            Row(horizontalArrangement = Arrangement.End, modifier = Modifier.fillMaxWidth()) {
                if (activity == Activity.PAUSED) {
                    Quiet("Resume") { scope.launch { JarvisRuntime.resumeTask() } }
                } else {
                    Quiet("Pause") { scope.launch { JarvisRuntime.pauseTask() } }
                }
                Quiet("Stop", color = chrome.badInk) { scope.launch { JarvisRuntime.stopFromPanel() } }
            }
        }
        Text(ActivityPanel.NOTE, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
    }
}

@Composable
private fun PanelRow(row: ActivityPanel.Row, chrome: Chrome) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text(
            ActivityPanel.glyph(row.mark),
            style = MaterialTheme.typography.labelMedium,
            color = when (row.mark) {
                ActivityPanel.Mark.OK -> chrome.okMark
                ActivityPanel.Mark.FAILED -> chrome.badMark
                ActivityPanel.Mark.REFUSED -> chrome.warnMark
                else -> chrome.textMid
            },
            modifier = Modifier.width(18.dp),
        )
        Text(
            row.text + (row.where?.let { " · " + it.label } ?: ""),
            style = MaterialTheme.typography.bodySmall,
            color = chrome.textHi,
            modifier = Modifier.weight(1f),
            maxLines = 2,
            overflow = TextOverflow.Ellipsis,
        )
        Text(Steps.clock(row.atMs), style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
    }
}

private fun markColor(state: ActivityPanel.State, chrome: Chrome): Color = when (state) {
    ActivityPanel.State.WORKING -> chrome.okMark
    ActivityPanel.State.DONE -> chrome.okMark
    ActivityPanel.State.WAITING, ActivityPanel.State.PAUSED -> chrome.warnMark
    ActivityPanel.State.OFFLINE, ActivityPanel.State.STOPPED -> chrome.badMark
    ActivityPanel.State.IDLE -> chrome.textLo
}
