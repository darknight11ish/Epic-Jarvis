package com.jarvis.client.ui.parts

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.jarvis.client.net.FollowUpQueue
import com.jarvis.client.ui.theme.LocalChrome

/**
 * The visible list of messages waiting to go once Atlas finishes answering.
 * Drawn only while something waits. Edit pulls a message back into the typing
 * box (only while the box is empty, so a half-typed message is never lost);
 * Remove drops it; "Send next" is the owner's tap that restarts a held list.
 * "Send now" (2026-12-15) sends that one message next, stopping an answer that
 * is still arriving; the rest keep their place.
 */
@Composable
fun FollowUpList(
    state: FollowUpQueue.State,
    boxIsEmpty: Boolean,
    onEdit: (Long) -> Unit,
    onRemove: (Long) -> Unit,
    onSendNext: () -> Unit,
    onSendNow: (Long) -> Unit = {},
) {
    if (state.items.isEmpty()) return
    val chrome = LocalChrome.current
    Column(Modifier.fillMaxWidth().padding(bottom = 6.dp)) {
        Text(
            "${FollowUpQueue.TITLE} (${state.items.size})",
            style = MaterialTheme.typography.labelMedium,
            color = chrome.textMid,
        )
        FollowUpQueue.pausedLine(state.pause)?.let { line ->
            Text(
                line,
                style = MaterialTheme.typography.labelSmall,
                color = chrome.badInk,
                modifier = Modifier.semantics { contentDescription = line },
            )
        }
        state.items.forEachIndexed { i, item ->
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text(
                    "${i + 1}. ${item.text}",
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textHi,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f),
                )
                Quiet(
                    FollowUpQueue.SEND_NOW,
                    color = chrome.textMid,
                    modifier = Modifier.semantics { contentDescription = "Send waiting message ${i + 1} now" },
                    onClick = { onSendNow(item.id) },
                )
                Quiet(
                    "Edit",
                    enabled = boxIsEmpty,
                    color = chrome.textMid,
                    modifier = Modifier.semantics { contentDescription = "Edit waiting message ${i + 1}" },
                    onClick = { onEdit(item.id) },
                )
                Quiet(
                    "Remove",
                    color = chrome.textLo,
                    modifier = Modifier.semantics { contentDescription = "Remove waiting message ${i + 1}" },
                    onClick = { onRemove(item.id) },
                )
            }
        }
        if (state.pause != FollowUpQueue.Pause.NONE) {
            Quiet("Send next", onClick = onSendNext)
        }
        Text(
            FollowUpQueue.NOT_SAVED,
            style = MaterialTheme.typography.labelSmall,
            color = chrome.textLo,
        )
    }
}
