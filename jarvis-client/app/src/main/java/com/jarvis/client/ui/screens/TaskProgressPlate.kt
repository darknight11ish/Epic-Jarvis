package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableDoubleStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.MiniAgents
import com.jarvis.client.net.TaskProgress
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Kicker
import com.jarvis.client.ui.parts.Meter
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Rule
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * "Task progress" on the Brain screen, under "What Atlas is doing" (the
 * owner's ask of 2026-12-15): what the PC is doing now, how far it has got and
 * - when the PC can guess - how long is left; and the tasks it finished
 * lately, each with a "See more" that opens its own details in place.
 *
 * **Light on purpose.** It asks the PC nothing itself: it draws
 * [JarvisRuntime.taskProgress], which the existing 4-second read of
 * `GET /api/task` already fills (the same read as the "Loading the ...
 * preset" line). The only timer here is a 30-second tick, while the plate is
 * on screen, so "5 min ago" does not go stale.
 *
 * It reads only, with one exception (2026-12-24): each mini agent at work has
 * its own Stop, which ends only that one. Pause and Stop for everything else
 * stay where they always were (the job list below, the stop button).
 *
 * Nothing is drawn when both lists are empty: the Brain screen leaves the
 * plate out then ([TaskProgress.Reading.isEmpty]).
 */
@Composable
internal fun TaskProgressSection(
    /** The Tasks screen shows one half at a time (ui/screens/TasksScreen.kt). */
    showNow: Boolean = true,
    showRecent: Boolean = true,
    /** Start with every recent task showing, not the folded few. */
    allRecent: Boolean = false,
    title: String = "Task progress",
    /** A recent task's shown name, and a last line for its "See more". */
    titleOf: (TaskProgress.Past) -> String = { it.title },
    extraOf: (TaskProgress.Past) -> String? = { null },
) {
    val reading by JarvisRuntime.taskProgress.collectAsState()
    val nowShown = showNow && reading.now.isNotEmpty()
    val recentShown = showRecent && reading.history.isNotEmpty()
    if (!nowShown && !recentShown) return
    val chrome = LocalChrome.current
    // "How long ago" is worked out from the phone's clock, ticked every
    // 30 seconds while the plate is drawn.
    var nowSeconds by remember { mutableDoubleStateOf(System.currentTimeMillis() / 1000.0) }
    LaunchedEffect(Unit) {
        while (true) {
            nowSeconds = System.currentTimeMillis() / 1000.0
            delay(TICK_MS)
        }
    }
    // Which recent tasks are opened by "See more", and whether all are shown.
    var opened by remember { mutableStateOf(setOf<String>()) }
    var showAll by remember { mutableStateOf(allRecent) }

    Section(title) {
        Plate {
            if (nowShown) {
                Kicker("Now", Modifier.semantics { heading() })
                Gap(4)
                reading.now.forEachIndexed { i, item ->
                    if (i > 0) {
                        Gap(6)
                        Rule()
                        Gap(6)
                    }
                    NowRow(item)
                    if (item.kind == MiniAgents.KIND) reading.agents.forEach { MiniAgentRow(it) }
                }
            }
            if (recentShown) {
                if (nowShown) Gap(12)
                Kicker("Recent", Modifier.semantics { heading() })
                Gap(4)
                val shown = if (showAll) reading.history else reading.history.take(TaskProgress.RECENT_FOLDED)
                shown.forEachIndexed { i, item ->
                    if (i > 0) {
                        Gap(4)
                        Rule()
                        Gap(4)
                    }
                    // The PC's id when it sent one; otherwise the place in the
                    // list and the finish time, which is enough to keep one
                    // row open across the 4-second re-reads.
                    val key = item.id ?: "$i:${item.finished}:${item.title}"
                    PastRow(
                        item = item,
                        nowSeconds = nowSeconds,
                        title = titleOf(item),
                        extra = extraOf(item),
                        open = key in opened,
                        onToggle = { opened = if (key in opened) opened - key else opened + key },
                    )
                }
                val hidden = reading.history.size - TaskProgress.RECENT_FOLDED
                if (hidden > 0) {
                    Quiet(
                        if (showAll) "Show fewer" else "Show all ($hidden more)",
                        color = chrome.textMid,
                        onClick = { showAll = !showAll },
                    )
                }
            }
        }
    }
}

/** One mini agent: what it is doing, and a Stop for that one alone. */
@Composable
private fun MiniAgentRow(row: MiniAgents.Row) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var stopping by remember(row.n, row.canStop) { mutableStateOf(false) }
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(
            row.line,
            style = MaterialTheme.typography.labelSmall,
            color = if (row.state == "needs_you" || row.state == "stuck") chrome.warnInk else chrome.textMid,
            modifier = Modifier.weight(1f),
        )
        if (row.canStop) {
            Quiet(
                if (stopping) "Stopping" else "Stop",
                modifier = Modifier.semantics { contentDescription = "Stop ${row.name}" },
                enabled = !stopping,
                onClick = {
                    stopping = true
                    scope.launch {
                        // When it could not, JarvisRuntime has already said why, and Stop is offered again.
                        if (JarvisRuntime.stopMiniAgent(row.n) is ApiResult.Failed) stopping = false
                    }
                },
            )
        }
    }
}

/** One thing the PC is doing now: its line, a bar when there is a percent, and the small print. */
@Composable
private fun NowRow(item: TaskProgress.Now) {
    val chrome = LocalChrome.current
    // No live region here: the seconds change on every 4-second read, and a
    // screen reader would be interrupted each time. Home's one line has one.
    Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
        Text(TaskProgress.line(item), style = MaterialTheme.typography.bodySmall, color = chrome.textHi)
        item.percent?.let { pct ->
            Meter(
                fraction = (pct / 100.0).toFloat(),
                modifier = Modifier.semantics { contentDescription = "${Math.round(pct)} percent done" },
            )
        }
        val small = listOfNotNull(TaskProgress.runningWords(item.seconds), TaskProgress.basisWords(item.basis))
        if (small.isNotEmpty()) {
            Text(small.joinToString(" "), style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
        }
        if (item.stuck) {
            Text(
                item.note ?: "This looks stuck.",
                style = MaterialTheme.typography.labelSmall,
                color = chrome.warnInk,
            )
        }
    }
}

/** One finished task: folded to one line, or opened to its times, how far it got and each step. */
@Composable
private fun PastRow(
    item: TaskProgress.Past,
    title: String,
    extra: String?,
    nowSeconds: Double,
    open: Boolean,
    onToggle: () -> Unit,
) {
    val chrome = LocalChrome.current
    Column(Modifier.fillMaxWidth()) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(
                    title,
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textHi,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                )
                Text(
                    TaskProgress.pastSummary(item, nowSeconds),
                    style = MaterialTheme.typography.labelSmall,
                    color = if (item.outcome == "failed") chrome.warnInk else chrome.textMid,
                )
            }
            Quiet(
                if (open) "See less" else "See more",
                color = chrome.textMid,
                modifier = Modifier.semantics {
                    contentDescription = (if (open) "Hide details of " else "Show details of ") + title
                },
                onClick = onToggle,
            )
        }
        if (open) {
            Column(
                Modifier.padding(start = 8.dp, bottom = 4.dp),
                verticalArrangement = Arrangement.spacedBy(2.dp),
            ) {
                val detail = listOfNotNull(TaskProgress.timesWords(item), TaskProgress.reachedWords(item))
                for (line in detail) {
                    Text(line, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
                }
                for (step in item.lines) {
                    Text(
                        TaskProgress.stepLine(step),
                        style = MaterialTheme.typography.labelSmall,
                        color = chrome.textHi,
                    )
                }
                extra?.let {
                    Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
                }
                if (detail.isEmpty() && item.lines.isEmpty() && extra == null) {
                    Text(
                        "Your PC kept no more detail about this one.",
                        style = MaterialTheme.typography.labelSmall,
                        color = chrome.textLo,
                    )
                }
            }
        }
    }
}

/**
 * One line above Home's chat box while the PC works on a task, next to the
 * preset line: "Computer control - step 2 of 4 - about 30 s left (estimate)".
 * The same reading as the Brain plate; nothing is drawn when the PC is doing
 * nothing that is not already shown there (a preset load, the chat answer
 * itself, an approval card - [TaskProgress.homeItem]).
 */
@Composable
internal fun TaskProgressHomeLine() {
    val reading by JarvisRuntime.taskProgress.collectAsState()
    val item = TaskProgress.homeItem(reading) ?: return
    Text(
        TaskProgress.line(item),
        style = MaterialTheme.typography.labelMedium,
        color = LocalChrome.current.textMid,
        maxLines = 2,
        overflow = TextOverflow.Ellipsis,
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 12.dp, vertical = 4.dp)
            .liveStatus(),
    )
}

private const val TICK_MS = 30_000L
