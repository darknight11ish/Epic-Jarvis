package com.jarvis.client.ui.parts

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.jarvis.client.offline.PcWaitList
import com.jarvis.client.offline.PcWaitWords
import com.jarvis.client.ui.theme.LocalChrome

/**
 * Messages kept on this phone for the PC while it could not be reached
 * (2026-12-14, `offline/PcWait.kt`). Drawn only while something waits. Send
 * hands one message to the PC now, and only while the PC can be reached
 * ([canSend]); Remove drops it. [isStale] marks a message kept for over a day,
 * which never goes by itself.
 */
@Composable
fun KeptForPcList(
    state: PcWaitList.State,
    canSend: Boolean,
    isStale: (PcWaitList.Item) -> Boolean,
    onSend: (Long) -> Unit,
    onRemove: (Long) -> Unit,
) {
    if (state.items.isEmpty()) return
    val chrome = LocalChrome.current
    Column(Modifier.fillMaxWidth().padding(bottom = 6.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            StatusArt(com.jarvis.client.ui.theme.MotionArea.HOURGLASS, Modifier.padding(end = 6.dp), size = 14.dp)
            Text(
                "${PcWaitWords.TITLE} (${state.items.size})",
                style = MaterialTheme.typography.labelMedium,
                color = chrome.textMid,
            )
        }
        PcWaitWords.holdLine(state.hold)?.let { line ->
            Text(
                line,
                style = MaterialTheme.typography.labelSmall,
                color = chrome.badInk,
                modifier = Modifier.semantics { contentDescription = line },
            )
        }
        // A few rows high, then it scrolls: twenty kept messages used to push
        // the chat down to a sliver (field test of 2026-12-21).
        Column(
            Modifier.fillMaxWidth().heightIn(max = 132.dp).verticalScroll(rememberScrollState()),
        ) {
            state.items.forEachIndexed { i, item ->
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text(
                            "${i + 1}. ${item.text}",
                            style = MaterialTheme.typography.bodySmall,
                            color = chrome.textHi,
                            maxLines = 2,
                            overflow = TextOverflow.Ellipsis,
                        )
                        if (item.otherPc || isStale(item)) {
                            Text(
                                if (item.otherPc) PcWaitWords.OTHER_PC else PcWaitWords.STALE,
                                style = MaterialTheme.typography.labelSmall,
                                color = chrome.textLo,
                            )
                        }
                    }
                    Quiet(
                        "Send",
                        enabled = canSend,
                        color = chrome.textMid,
                        modifier = Modifier.semantics { contentDescription = "Send kept message ${i + 1} to your PC" },
                        onClick = { onSend(item.id) },
                    )
                    Quiet(
                        "Remove",
                        color = chrome.textLo,
                        modifier = Modifier.semantics { contentDescription = "Remove kept message ${i + 1}" },
                        onClick = { onRemove(item.id) },
                    )
                }
            }
        }
        Text(
            PcWaitWords.KEPT_NOTE,
            style = MaterialTheme.typography.labelSmall,
            color = chrome.textLo,
        )
    }
}
