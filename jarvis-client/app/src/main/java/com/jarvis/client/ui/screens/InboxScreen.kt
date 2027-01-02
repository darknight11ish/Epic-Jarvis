package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Box
import com.jarvis.client.ui.theme.liquidField
import com.jarvis.client.ui.theme.LocalLiquid
import com.jarvis.client.ui.theme.LocalAccent
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.minimumInteractiveComponentSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import com.jarvis.client.InboxRead
import com.jarvis.client.LinkState
import com.jarvis.client.SectionRead
import com.jarvis.client.net.Attention
import com.jarvis.client.net.DigestItem
import com.jarvis.client.net.GateHistoryItem
import com.jarvis.client.net.JobRecord
import com.jarvis.client.net.Jobs
import com.jarvis.client.net.PastApprovals
import com.jarvis.client.ui.parts.Freshness
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Notice
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.pressable
import com.jarvis.client.ui.theme.LocalChrome

/**
 * The brief, the shelf and the running jobs.
 *
 * The send-hold queue is deliberately absent: the API can cancel a hold but has
 * no route that lists them, so a phone cannot learn a handle. A section for
 * data that can never arrive is worse than no section.
 *
 * One screen rather than three, because none of it is urgent — that is the point
 * of a digest — and four tabs for a handful of rows each is navigation for its
 * own sake.
 *
 * The rules here are all about what is *absent*. There is no approve-all. There
 * is no re-sorting: the digest arrives ranked by consequence, server-side, and
 * sorting it by anything in an item's own text would let the text decide its own
 * priority. There is no control that clears a rush latch.
 *
 * Past approvals are the one thing here that is only a way in: the rows live on
 * their own read-only screen ([ApprovalsScreen]), opened from the ACTIVITY row,
 * so that list can hide by the same rule as the phone's
 * other history surfaces.
 */
@Composable
fun InboxScreen(
    link: LinkState,
    stale: Boolean,
    attention: Attention,
    digest: List<DigestItem>,
    jobs: List<JobRecord>,
    /**
     * How many approval cards are waiting for the owner - `JarvisRuntime.pending.size`,
     * the same list Home's "N waiting" line counts (`HomeScreen.kt`) and the
     * "Open the card" line shows. Required, so a caller cannot leave the header
     * counting something else again.
     *
     * This is NOT [Attention.pending]. That field counts the arbiter's queued
     * intents - things Atlas wants to TELL the owner (`jarvis_arbiter.pending_count`,
     * the "notches the reactor's rim ring draws"), which is what Brain's budget
     * plate says as "N things waiting to be told". This header used it to say
     * "waiting" too, so the 2026-10-29 field test read "3 of 3 spoken
     * interruptions left. 0 waiting." directly above a "Needs your OK" card -
     * twice, four minutes apart - while Home's count of the list below said
     * "1 waiting" at the same moment.
     */
    pendingCards: Int,
    onOpenApproval: (String) -> Unit,
    onCancelJob: (JobRecord) -> Unit,
    onMarkSeen: () -> Unit,
    onBack: () -> Unit,
    modifier: Modifier = Modifier,
    /**
     * How each list's last read came back - `JarvisRuntime.inboxRead`. Null
     * keeps the old untimed "Live." line and treats every list as read, for
     * a caller that does not pass it yet.
     */
    read: InboxRead? = null,
    /**
     * What a Cancel, mute or Mark read failed with - the shared
     * `JarvisRuntime.notice`. Null hides it.
     */
    notice: String? = null,
    onDismissNotice: () -> Unit = {},
    /** Re-reads the Inbox after a failed read. Null draws no Retry. */
    onRetry: (() -> Unit)? = null,
    /**
     * "Past approvals" (the ease-of-use audit's row 11). The Inbox keeps the
     * heading and hands the list itself to its own screen: the approvals audit
     * of 2026-09-30 found the rows were "only reachable via Inbox", and a
     * surface of its own is also the only way this list can hide under "Hide
     * memory lists and chat history" without the same rows still showing here.
     */
    pastApprovals: List<GateHistoryItem> = emptyList(),
    /** Opens the "Past approvals" screen ([ApprovalsScreen]). */
    onOpenApprovals: () -> Unit = {},
    /** The Tasks screen (ui/screens/TasksScreen.kt). */
    onOpenTasks: () -> Unit = {},
    /** The task board (2026-12-19, net/TaskBoard.kt): lanes over the jobs. Off by default. */
    board: Boolean = false,
) {
    val chrome = LocalChrome.current
    // Rule 4, on this screen: Cancel is an action, so a stream we
    // cannot confirm is live disables it. `JarvisRuntime.actionBlocker`
    // refuses it again on the way out - this is the visible half of the same
    // rule, not a substitute for it.
    val canAct = link == LinkState.CONNECTED && !stale
    // A list whose route is not on this backend shows no rows, even ones left
    // over from an earlier read: "not here" and "here, with these in it" are
    // different sentences.
    val showDigest = digest.isNotEmpty() && read?.digest != SectionRead.Absent
    val showJobs = jobs.isNotEmpty() && read?.jobs != SectionRead.Absent
    // The task board's chosen lane; none shows every job, as without the board.
    var lane by androidx.compose.runtime.saveable.rememberSaveable {
        androidx.compose.runtime.mutableStateOf<com.jarvis.client.net.TaskBoard.Lane?>(null)
    }
    if (!board) lane = null
    val shownJobs = com.jarvis.client.net.TaskBoard.inLane(jobs, lane)
    // The rows themselves are on their own screen now ([ApprovalsScreen]), so
    // the Inbox draws the way in and nothing else. It is drawn even with
    // nothing decided: a way in that vanishes when the list is empty cannot be
    // told apart from a list that is not on this backend at all - and "nothing
    // decided yet" is said in words on the screen behind it.
    val showApprovals = read?.activity != SectionRead.Absent
    // Only for the "Nothing waiting" claim below: with no rows to draw here,
    // past approvals must not count as something waiting.
    val showActivity = pastApprovals.isNotEmpty() && read?.activity != SectionRead.Absent
    // "Nothing waiting" is a claim that every list was read and came back
    // empty. Before the first read, or after a read that failed, the phone
    // does not know that - and this screen used to say it anyway.
    val reads = read?.let { listOf(it.digest, it.jobs, it.activity) }
    val allAnswered = reads == null || (
        reads.all { it == SectionRead.Read || it == SectionRead.Absent } &&
            reads.any { it == SectionRead.Read }
        )
    Column(modifier.fillMaxSize().background(chrome.surface0).liquidField(LocalLiquid.current, LocalAccent.current, chrome.cloudInk)) {
        // `null`, not "", when the line has nothing to say: TopBar would draw an
        // empty second line under the title and make the bar taller for nothing.
        TopBar("Jobs and approvals", onBack, subtitle = budgetLine(attention, pendingCards).takeIf { it.isNotEmpty() })

        LazyColumn(
            Modifier.weight(1f).fillMaxWidth(),
            contentPadding = PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            // This screen used to take neither `link` nor `stale`, so it showed
            // a shelf and a job list with no indication of how old either was,
            // and offered Revert and Cancel against them. It also rendered no
            // notice surface - `_notice` was only on Home - so the refusal that
            // followed a tap on a dead link was invisible: the row simply did
            // not change. Rule 4's "block acting when the stream is stale" was
            // being enforced nowhere the user could see.
            item(key = "freshness") {
                if (read != null) {
                    Freshness(
                        link,
                        stale,
                        read.fetchedAtMs,
                        readWhat = "Jobs and approvals",
                        refreshing = read.refreshing,
                    )
                } else {
                    Freshness(link, stale)
                }
            }

            // The other half of the comment above. Dimming covers the stale
            // case; a real failure on a live link still landed only in the
            // shared notice that Home, Mind and Appearance drew, so a
            // failed Cancel or mute on a LIVE link showed up only after
            // going back to Home, and the row here just did not change.
            if (notice != null) {
                item(key = "notice") { Notice(notice, onDismissNotice) }
            }

            // The Tasks screen: what is running, scheduled and finished.
            item(key = "tasks-page") {
                Quiet("Tasks: now, scheduled and history", onClick = onOpenTasks)
            }

            if (read != null) {
                val problems = listOf(
                    Triple("digest", "Today's brief", read.digest),
                    Triple("jobs", "Background jobs", read.jobs),
                    Triple("activity", "Past approvals", read.activity),
                )
                problems.forEach { (key, name, state) ->
                    if (state is SectionRead.Failed || state == SectionRead.Absent) {
                        // Past approvals keeps no rows on this screen any more,
                        // so nothing of it is "shown below" either way - the
                        // rows it last read are on its own screen.
                        val showingOld = when (key) {
                            "digest" -> showDigest
                            "jobs" -> showJobs
                            else -> false
                        }
                        item(key = "read-$key") {
                            ReadProblem(
                                name = name,
                                state = state,
                                showingOld = showingOld,
                                onRetry = if (read.refreshing) null else onRetry,
                                retryShown = onRetry != null,
                            )
                        }
                    }
                }
            }

            if (showDigest) {
                item(key = "digest-label") {
                    Column {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            // Headings, these three labels, so TalkBack's
                            // "navigate by headings" can jump between lists.
                            Text(
                                "TODAY'S BRIEF",
                                style = MaterialTheme.typography.labelSmall,
                                color = chrome.warnInk,
                                modifier = Modifier.weight(1f).semantics { heading() },
                            )
                            Quiet("Mark read", onClick = onMarkSeen)
                        }
                        // In the same eyeline as the button, deliberately. The brief
                        // lists approvals; "read" and "approved" are one plausible
                        // misreading apart, and that misreading is irreversible.
                        Text(
                            "Marking read approves nothing.",
                            style = MaterialTheme.typography.labelSmall,
                            color = chrome.textMid,
                        )
                    }
                }
                // Already ranked by consequence. Rendered in the order it
                // arrived, deliberately.
                items(digest, key = { "d-" + it.id }) { entry ->
                    Plate {
                        Text(
                            entry.title.ifBlank { entry.kind },
                            style = MaterialTheme.typography.titleSmall,
                            color = chrome.textHi,
                        )
                        if (entry.summary.isNotBlank()) {
                            Gap(4)
                            Text(
                                entry.summary,
                                style = MaterialTheme.typography.bodySmall,
                                color = chrome.textMid,
                            )
                        }
                        if (entry.opensCard) {
                            // The brief lists approvals and cannot decide them.
                            // Each one opens its own gate card.
                            Gap(8)
                            Text(
                                "Open the approval →",
                                style = MaterialTheme.typography.labelMedium,
                                color = chrome.warnInk,
                                modifier = Modifier
                                    .pressable { onOpenApproval(entry.id) }
                                    .minimumInteractiveComponentSize(),
                            )
                        }
                    }
                }
            }

            if (showJobs) {
                item(key = "jobs-label") {
                    // The list holds finished jobs too, so the heading names
                    // the list, not a state.
                    Text(
                        Jobs.HEADING.uppercase(),
                        style = MaterialTheme.typography.labelSmall,
                        color = chrome.warnInk,
                        modifier = Modifier.semantics { heading() },
                    )
                }
                if (board) {
                    item(key = "jobs-board") {
                        TaskBoardLanes(
                            counts = com.jarvis.client.net.TaskBoard.counts(jobs, pendingCards),
                            lane = lane,
                            onPick = { lane = it },
                        )
                    }
                    if (shownJobs.isEmpty()) {
                        item(key = "jobs-board-empty") {
                            Text(
                                com.jarvis.client.net.TaskBoard.EMPTY_LANE,
                                style = MaterialTheme.typography.bodySmall,
                                color = chrome.textMid,
                            )
                        }
                    }
                }
                items(shownJobs, key = { "j-" + it.id }) { job ->
                    Plate {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text(
                                job.title,
                                style = MaterialTheme.typography.titleSmall,
                                color = chrome.textHi,
                                modifier = Modifier.weight(1f),
                            )
                            if (job.private) {
                                Text(
                                    "PRIVATE",
                                    style = MaterialTheme.typography.labelSmall,
                                    color = chrome.okInk,
                                )
                            }
                        }
                        Gap(4)
                        Text(
                            buildString {
                                append(Jobs.stateWords(job.state.ifBlank { "running" }))
                                job.progress?.let { append(" · ${(it * 100).toInt()}%") }
                                if (job.frozen.isNotEmpty()) {
                                    append(" · ${job.frozen.size} frozen permissions")
                                }
                                if (job.tainted) append(" · read private data, stays on the PC")
                            },
                            style = MaterialTheme.typography.labelSmall,
                            color = chrome.textMid,
                        )
                        if (Jobs.canCancel(job.state)) {
                            Gap(8)
                            // A cancelled job is not resumable, so the label says
                            // "cancel" rather than "pause".
                            Action("Cancel", chrome.textMid, enabled = canAct) { onCancelJob(job) }
                        }
                    }
                }
            }

            // The undo shelf that stood here was retired on 2026-12-13 (it read
            // `/api/undo`, which nothing on the PC filled). Undo sits under the
            // answer that made the change now - see UndoChangePlate.kt.

            // "Past approvals" - the way in. It was a list of rows here until
            // the approvals audit of 2026-09-30 found it was "only reachable
            // via Inbox"; the heading and this row keep it reachable from where
            // it always was, and the rows moved to their own screen, where they
            // can hide under "Hide memory lists and chat history" like every
            // other history surface. Nothing here decides anything either way.
            if (showApprovals) {
                item(key = "approvals-entry") {
                    Column {
                        Text(
                            "ACTIVITY",
                            style = MaterialTheme.typography.labelSmall,
                            color = chrome.textMid,
                            modifier = Modifier.semantics { heading() },
                        )
                        Gap(6)
                        Plate {
                            Text(
                                PastApprovals.TITLE,
                                style = MaterialTheme.typography.titleSmall,
                                color = chrome.textHi,
                            )
                            Gap(4)
                            Text(
                                PastApprovals.ENTRY_ABOUT,
                                style = MaterialTheme.typography.labelSmall,
                                color = chrome.textMid,
                            )
                            Gap(8)
                            Quiet(PastApprovals.OPEN, onClick = onOpenApprovals)
                        }
                    }
                }
            }

            if (allAnswered && !showDigest && !showJobs && !showActivity) {
                item(key = "empty") {
                    Text(
                        "Nothing waiting.",
                        style = MaterialTheme.typography.bodyMedium,
                        color = chrome.textMid,
                    )
                }
            }
        }
    }
}

/**
 * One Inbox list that did not come back: it could not be read, or it is not
 * on this backend. Said per list, because the three are read separately and
 * one failing says nothing about the other two.
 *
 * @param showingOld true when the list's rows from an earlier read are still
 *   on screen below, which a failed re-read leaves in place.
 * @param onRetry null while a read is already out (the button then says
 *   "Retrying…"); [retryShown] false draws no button at all.
 */
@Composable
private fun ReadProblem(
    name: String,
    state: SectionRead,
    showingOld: Boolean,
    onRetry: (() -> Unit)?,
    retryShown: Boolean,
) {
    val chrome = LocalChrome.current
    val link by com.jarvis.client.JarvisRuntime.link.collectAsState()
    if (state is SectionRead.Failed) {
        Plate(tone = chrome.warnInk.copy(alpha = 0.10f), outline = chrome.warnInk.copy(alpha = 0.35f)) {
            Text(
                "Could not read ${name.replaceFirstChar { it.lowercase() }}: " +
                    com.jarvis.client.net.PlainErrors.sectionReason(state.reason, link == LinkState.CONNECTED),
                style = MaterialTheme.typography.bodyMedium,
                color = chrome.warnInk,
            )
            if (showingOld) {
                Gap(4)
                Text(
                    "What is shown below is from the last read that worked.",
                    style = MaterialTheme.typography.labelSmall,
                    color = chrome.textMid,
                )
            }
            if (retryShown) {
                Quiet(
                    if (onRetry == null) "Retrying…" else "Retry",
                    enabled = onRetry != null,
                    onClick = { onRetry?.invoke() },
                )
            }
        }
    } else {
        Text(
            "$name: not on this backend.",
            style = MaterialTheme.typography.bodySmall,
            color = chrome.textMid,
        )
    }
}

/**
 * The Inbox's one subtitle line: the interruption budget (a real fact, worded
 * as it always was) and then how many approval cards are waiting for the owner.
 *
 * The count is [pendingCards] - the size of the same list Home's "N waiting"
 * line counts and the "Open the card" line shows - and NOT [Attention.pending].
 * `Attention.pending` counts queued things Atlas wants to tell the owner; this
 * header was using it to say "0 waiting", so the 2026-10-29 field test saw
 *
 *     Inbox / 3 of 3 spoken interruptions left. 0 waiting.
 *
 * printed directly above a "Needs your OK / Atlas wants to switch to a
 * different AI model / Open the card →" card, twice, four minutes apart, while
 * Home said "Connected · 1 waiting" at the same moment. Counting a different
 * fact is how a screen says "nothing is waiting" over something that is.
 *
 * A zero-card line makes NO claim about waiting at all rather than "0 waiting.":
 * the whole fault was the word "waiting" describing a fact that does not decide
 * the card below it. The interruption-budget words themselves are untouched.
 *
 * `internal` rather than `private` so [com.jarvis.client.InboxCountTest] can
 * hold this rule without drawing Compose, the same way `brainSection` and
 * `PlateList` are tested.
 */
internal fun budgetLine(a: Attention, pendingCards: Int): String {
    val budget = when {
        a.blockedBy != null -> "Silent — ${a.blockedBy}."
        a.limit > 0 -> "${a.remaining} of ${a.limit} spoken interruptions left."
        else -> ""
    }
    val cards = when {
        pendingCards == 1 -> "1 card waiting."
        pendingCards > 1 -> "$pendingCards cards waiting."
        else -> ""
    }
    return listOf(budget, cards).filter { it.isNotEmpty() }.joinToString(" ")
}

@Composable
private fun Action(
    label: String,
    tint: androidx.compose.ui.graphics.Color,
    enabled: Boolean = true,
    onClick: () -> Unit,
) {
    // Dimmed and unclickable rather than hidden. A control that vanishes when
    // the link drops reads as "this was never possible"; one that greys out
    // reads as "not right now", which is the true statement and the one the
    // freshness row at the top of this screen is already making.
    val shade = if (enabled) tint else tint.copy(alpha = 0.35f)
    // The outer box takes the 48dp touch area; the tint keeps the words'
    // own shape, with the words in the middle of it.
    Box(
        Modifier
            .pressable(enabled = enabled, onClick = onClick)
            .minimumInteractiveComponentSize(),
        contentAlignment = Alignment.Center,
    ) {
        Text(
            label,
            style = MaterialTheme.typography.labelMedium,
            color = shade,
            modifier = Modifier
                .background(shade.copy(alpha = 0.12f), RoundedCornerShape(8.dp))
                .padding(horizontal = 12.dp, vertical = 6.dp),
        )
    }
}

/**
 * The task board's lanes (2026-12-19, net/TaskBoard.kt): one button per lane
 * with its count, the chosen one marked, and a second tap shows all again.
 */
@Composable
private fun TaskBoardLanes(
    counts: Map<com.jarvis.client.net.TaskBoard.Lane, Int>,
    lane: com.jarvis.client.net.TaskBoard.Lane?,
    onPick: (com.jarvis.client.net.TaskBoard.Lane?) -> Unit,
) {
    val chrome = LocalChrome.current
    val accent = com.jarvis.client.ui.theme.LocalAccent.current
    @OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
    androidx.compose.foundation.layout.FlowRow(
        horizontalArrangement = androidx.compose.foundation.layout.Arrangement.spacedBy(6.dp),
        modifier = Modifier.semantics { contentDescription = "Task board" },
    ) {
        for (l in com.jarvis.client.net.TaskBoard.Lane.entries) {
            val chosen = l == lane
            val ink = when {
                chosen -> accent
                l == com.jarvis.client.net.TaskBoard.Lane.NEEDS -> chrome.warnInk
                else -> chrome.textMid
            }
            // Touch area outside, pill inside: on one Text the 48dp height
            // drew a tall oval with the words at its top.
            Box(
                Modifier
                    .semantics { selected = chosen }
                    .pressable { onPick(if (chosen) null else l) },
                contentAlignment = Alignment.Center,
            ) {
                Text(
                    com.jarvis.client.net.TaskBoard.label(l, counts),
                    style = MaterialTheme.typography.labelMedium,
                    color = ink,
                    modifier = Modifier
                        .border(1.dp, if (chosen) accent else chrome.hairline, RoundedCornerShape(50))
                        .padding(horizontal = 9.dp, vertical = 6.dp),
                )
            }
        }
    }
}
