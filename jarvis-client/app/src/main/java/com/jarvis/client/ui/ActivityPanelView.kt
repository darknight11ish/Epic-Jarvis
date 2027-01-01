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
import androidx.compose.foundation.layout.WindowInsetsSides
import androidx.compose.foundation.layout.consumeWindowInsets
import androidx.compose.foundation.layout.displayCutout
import androidx.compose.foundation.layout.only
import androidx.compose.foundation.layout.statusBars
import androidx.compose.foundation.layout.union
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
import com.jarvis.client.net.TaskSteps
import com.jarvis.client.ui.parts.Dot
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.pressable
import com.jarvis.client.ui.parts.rememberTickingNow
import com.jarvis.client.ui.theme.Chrome
import com.jarvis.client.ui.theme.LocalChrome
import com.jarvis.client.ui.theme.LocalRadii
import kotlinx.coroutines.launch

/** Whether Home's list, with its approval cards, is on screen. */
object HomeCardList {
    var shown by mutableIntStateOf(0)
}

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
 * The small pill takes its own row above the screen, so it never covers the
 * status line or a screen's heading (it used to float over them). Only the
 * opened panel is an overlay, and it SWALLOWS taps on its own body (DEF-113's
 * lesson: a tap on an overlay must never reach a control underneath that the
 * tap did not name). Outside the panel the empty Box lets touches through.
 */
@Composable
fun ActivityPanelHost(
    pending: List<PendingItem>,
    onOpenCard: (String) -> Unit,
    content: @Composable () -> Unit,
) {
    val settings = JarvisRuntime.settings
    val mode by settings.activityPanel.collectAsState()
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

    val on = mode != ActivityPanelMode.OFF
    // On Home the steps are in the list itself (and the card is there to be
    // tapped), so nothing floats over it or takes a row there. This has to be a
    // condition on the pill and the panel, never an early return: the screen
    // itself is drawn inside this function.
    val overHome = HomeCardList.shown > 0
    val pillShown = on && !overHome && ActivityPanel.pillShown(run, nowMs)
    val panelShown = on && !overHome && open

    val chip = ActivityPanel.chip(activity, linkUp, pending.size, run, nowMs)
    val steps = TaskSteps.of(log, run, activity, CardWords.waiting(pending)?.title, nowMs)
    val current = steps?.now ?: ActivityPanel.current(activity, detail)
    val top = WindowInsets.statusBars.union(WindowInsets.displayCutout).only(WindowInsetsSides.Top)
    // The same tree shape whether or not the pill is up, so showing it never
    // resets what the screen underneath was doing.
    Column(Modifier.fillMaxSize().background(LocalChrome.current.surface0)) {
        if (pillShown && !panelShown) {
            Box(
                Modifier
                    .fillMaxWidth()
                    .windowInsetsPadding(top)
                    .padding(horizontal = 12.dp, vertical = 4.dp),
                contentAlignment = Alignment.CenterEnd,
            ) {
                PanelPill(chip, current, onOpen = { open = true })
            }
        }
        // The row above already sits below the status bar, so the screen
        // must not leave that room a second time.
        Box(
            Modifier
                .weight(1f)
                .fillMaxWidth()
                .then(if (pillShown && !panelShown) Modifier.consumeWindowInsets(top) else Modifier),
        ) {
            content()
        }
    }
    if (!panelShown) return
    Box(
        Modifier
            .fillMaxSize()
            .windowInsetsPadding(WindowInsets.systemBars)
            .padding(horizontal = 12.dp, vertical = 8.dp),
        contentAlignment = Alignment.TopEnd,
    ) {
        PanelBody(
            chip = chip,
            steps = steps,
            current = current,
            activity = activity,
            rows = ActivityPanel.rows(ActivityPanel.ofRun(log, run), running = run?.endedMs == null && run != null),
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
    steps: TaskSteps.View?,
    current: String?,
    activity: Activity,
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
                chip.text,
                style = MaterialTheme.typography.labelMedium,
                color = chrome.textHi,
                modifier = Modifier.weight(1f).semantics { liveRegion = LiveRegionMode.Polite },
            )
            Quiet("Close", color = chrome.textMid, onClick = onClose)
        }
        val log: @Composable () -> Unit = {
            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                rows.takeLast(ActivityPanel.SHOWN).forEach { row -> PanelRow(row, chrome) }
                if (rows.isNotEmpty()) Quiet("Clear", color = chrome.textMid) { JarvisRuntime.clearPanel() }
            }
        }
        if (steps != null) {
            val card = CardWords.waiting(pending)
            TaskStepsView(steps, onReview = { card?.let { onOpenCard(it.id) } }, details = log)
        } else {
            current?.let { Text(it, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi) }
            nowLines.forEach {
                Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            }
            if (rows.isEmpty()) {
                Text(ActivityPanel.EMPTY, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
            } else {
                log()
            }
        }
        val waiting = CardWords.waiting(pending)
        // The step view has its own Review button.
        if (waiting != null && steps == null) {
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
