package com.jarvis.client.ui.screens

import com.jarvis.client.ui.theme.liquidField
import com.jarvis.client.ui.theme.LocalLiquid
import com.jarvis.client.ui.theme.LocalAccent
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.rememberScrollState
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
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import com.jarvis.client.Activity
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.LinkState
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.Schedule
import com.jarvis.client.net.TaskProgress
import com.jarvis.client.ui.parts.Notice
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/**
 * The Tasks screen (2026-12-27): what is running, what is scheduled, what
 * finished and what you approved, in one place - the phone's half of the
 * desktop's Tasks tab.
 *
 * Almost everything here is the same plate Brain already draws ([JobsSection],
 * [TasksSection], [ComingUpSection], [LooseEndsSection], [TaskProgressSection]),
 * so there is one way each thing is done. It asks the PC for nothing new
 * except one schedule read, on the History part, to name a scheduled run.
 * "Approvals" opens the existing [ApprovalsScreen].
 */
@Composable
internal fun TasksScreen(
    link: LinkState,
    stale: Boolean,
    activity: Activity,
    notice: String?,
    onDismissNotice: () -> Unit,
    onOpenApprovals: () -> Unit,
    onBack: () -> Unit,
    modifier: Modifier = Modifier,
    privateHidden: Boolean = false,
    onShowPrivate: () -> Unit = {},
    showPrivateBusy: Boolean = false,
) {
    val chrome = LocalChrome.current
    val canAct = link == LinkState.CONNECTED && !stale
    val scope = rememberCoroutineScope()
    val reading by JarvisRuntime.taskProgress.collectAsState()
    val tick by JarvisRuntime.scheduleTick.collectAsState()
    // Saved as a name, so a rotation keeps the owner's place.
    var part by rememberSaveable { mutableStateOf(PART_NOW) }
    var jobs by remember { mutableStateOf<Map<String, Schedule.Job>>(emptyMap()) }

    // Only History needs the schedule here: Coming up reads its own.
    LaunchedEffect(part, tick, privateHidden) {
        if (part != PART_HISTORY) return@LaunchedEffect
        val answer = JarvisRuntime.schedule()
        if (answer is ApiResult.Ok) {
            val view = Schedule.parse(answer.value) ?: return@LaunchedEffect
            val shown = if (privateHidden) Schedule.hide(view) else view
            jobs = (shown.jobs + shown.wentOff).associateBy { it.id }
        }
    }

    Column(modifier.fillMaxSize().background(chrome.surface0).liquidField(LocalLiquid.current, LocalAccent.current, chrome.cloudInk)) {
        TopBar(TITLE, onBack)
        Row(
            Modifier
                .fillMaxWidth()
                .horizontalScroll(rememberScrollState())
                .padding(horizontal = 16.dp, vertical = 6.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            for ((id, label) in PARTS) {
                Quiet(
                    label,
                    color = if (part == id) chrome.textHi else chrome.textLo,
                    modifier = Modifier.semantics { selected = part == id },
                    onClick = { if (id == PART_APPROVALS) onOpenApprovals() else part = id },
                )
            }
        }
        LazyColumn(
            Modifier.weight(1f).fillMaxWidth(),
            contentPadding = PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            if (notice != null) {
                item(key = "notice") { Notice(notice, onDismissNotice) }
            }
            when (part) {
                PART_NOW -> {
                    val paused = activity == Activity.PAUSED
                    if (reading.taskRunning || paused) {
                        item(key = "controls") {
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                if (paused) {
                                    Quiet("Continue", enabled = canAct,
                                        onClick = { scope.launch { JarvisRuntime.resumeTask() } })
                                } else {
                                    Quiet("Pause",
                                        onClick = { scope.launch { JarvisRuntime.pauseTask() } })
                                }
                                Quiet("Stop", color = chrome.badInk,
                                    onClick = { scope.launch { JarvisRuntime.stopTask() } })
                            }
                        }
                    }
                    if (reading.now.isEmpty()) {
                        item(key = "nothing-now") {
                            Text(NOTHING_RUNNING, style = MaterialTheme.typography.bodyMedium,
                                color = chrome.textMid)
                        }
                    }
                    item(key = "progress") { TaskProgressSection(showRecent = false, title = "Running now") }
                    item(key = "jobs") { JobsSection(canAct = canAct) }
                    item(key = "tasks") { TasksSection(canAct = canAct) }
                }
                PART_SCHEDULED -> {
                    item(key = "coming-up") {
                        ComingUpSection(
                            canAct = canAct,
                            privateHidden = privateHidden,
                            showPrivateBusy = showPrivateBusy,
                            onShowPrivate = onShowPrivate,
                        )
                    }
                    item(key = "loose-ends") {
                        LooseEndsSection(canAct = canAct, privateHidden = privateHidden)
                    }
                }
                PART_HISTORY -> {
                    if (reading.history.isEmpty()) {
                        item(key = "nothing-done") {
                            Text(NOTHING_FINISHED, style = MaterialTheme.typography.bodyMedium,
                                color = chrome.textMid)
                        }
                    }
                    item(key = "history") {
                        TaskProgressSection(
                            showNow = false,
                            allRecent = true,
                            title = "History",
                            titleOf = { past ->
                                if (past.kind == TaskProgress.KIND_SCHEDULED) {
                                    TaskProgress.scheduledTitle(past.job?.let { jobs[it]?.text })
                                } else {
                                    past.title
                                }
                            },
                            extraOf = { past ->
                                if (past.kind == TaskProgress.KIND_SCHEDULED) {
                                    TaskProgress.answerLine(past.job?.let { jobs[it]?.note })
                                } else {
                                    null
                                }
                            },
                        )
                    }
                }
            }
        }
    }
}

private const val TITLE = "Tasks"
private const val PART_NOW = "now"
private const val PART_SCHEDULED = "scheduled"
private const val PART_HISTORY = "history"
private const val PART_APPROVALS = "approvals"
private val PARTS = listOf(
    PART_NOW to "Now",
    PART_SCHEDULED to "Scheduled",
    PART_HISTORY to "History",
    PART_APPROVALS to "Approvals",
)
private const val NOTHING_RUNNING = "Nothing is running."
private const val NOTHING_FINISHED = "Nothing has finished yet."
