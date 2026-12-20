package com.jarvis.client.ui.parts

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.SideQuestions
import com.jarvis.client.ui.theme.LocalChrome

/**
 * The side questions asked while a plan task runs ([SideQuestions]), drawn
 * just above the chat box beside the waiting list ([FollowUpList]).
 *
 * Each one is marked "Side question" so it is never mistaken for part of the
 * conversation: it was asked on its own request, it is not in the chat that
 * is sent back to the PC, and it did not interrupt the task. The answer fills
 * in as it arrives; a failure says so plainly in the same place. Dismiss
 * takes one off the screen. Nothing here is saved.
 *
 * Reads [JarvisRuntime.sideQuestions] directly (the same way Home's preset
 * line reads its flow), so nothing new is threaded through Home's state.
 */
@Composable
fun SideQuestionList() {
    val items by JarvisRuntime.sideQuestions.items.collectAsState()
    if (items.isEmpty()) return
    val chrome = LocalChrome.current
    Column(Modifier.fillMaxWidth().padding(bottom = 6.dp)) {
        for (item in items) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Kicker(SideQuestions.LABEL, Modifier.weight(1f), color = chrome.textMid)
                Quiet(
                    "Dismiss",
                    color = chrome.textLo,
                    modifier = Modifier.semantics { contentDescription = "Dismiss this side question" },
                    onClick = { JarvisRuntime.sideQuestions.dismiss(item.id) },
                )
            }
            Text(
                item.question,
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textMid,
                maxLines = 3,
                overflow = TextOverflow.Ellipsis,
            )
            if (item.answer.isNotBlank()) {
                Text(
                    item.answer,
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textHi,
                    // Long answers scroll with the chat box's own area; kept to a
                    // readable size so the chat box stays in reach.
                    maxLines = 12,
                    overflow = TextOverflow.Ellipsis,
                )
            }
            when (item.phase) {
                SideQuestions.Phase.ASKING -> Text(
                    SideQuestions.ASKING,
                    style = MaterialTheme.typography.labelSmall,
                    color = chrome.textMid,
                    modifier = Modifier.liveStatus(),
                )
                SideQuestions.Phase.FAILED -> Text(
                    listOfNotNull(SideQuestions.FAILED_PREFIX, item.failLine?.takeIf { it != SideQuestions.FAILED_PREFIX })
                        .joinToString(" "),
                    style = MaterialTheme.typography.labelSmall,
                    color = chrome.badInk,
                    modifier = Modifier.liveStatus(),
                )
                SideQuestions.Phase.ANSWERED -> Unit
            }
        }
        Text(SideQuestions.NOTE, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
    }
}
