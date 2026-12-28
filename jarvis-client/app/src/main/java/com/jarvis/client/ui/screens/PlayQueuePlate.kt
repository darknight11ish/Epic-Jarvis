package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.jarvis.client.service.PlayQueuePhone
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Kicker
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.theme.LocalChrome

/**
 * The play queue running on this phone (the owner's ask, 2026-12-27): what is
 * in it, Skip and Stop, and Up and Remove for what has not played yet. Drawn
 * only while a queue runs. It works with or without the PC, so nothing here is
 * held back for a stale link.
 */
@Composable
internal fun PlayQueuePlate() {
    val view by PlayQueuePhone.view.collectAsStateWithLifecycle()
    val shown = view ?: return
    val context = LocalContext.current
    val chrome = LocalChrome.current
    val current = shown.lines.indexOfFirst { it.now }
    Plate {
        Kicker("Play queue")
        Gap(4)
        shown.lines.forEachIndexed { i, line ->
            Column {
                Text(
                    "${line.number}. ${line.words}" + if (line.now) "  (now)" else if (line.done) "  (done)" else "",
                    style = MaterialTheme.typography.bodyMedium,
                    color = if (line.done) chrome.textLo else chrome.textHi,
                )
                if (i > current) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        if (i > current + 1) Quiet("Up", onClick = { PlayQueuePhone.moveUp(line.number) })
                        Quiet("Remove", onClick = { PlayQueuePhone.remove(context, line.number) })
                    }
                }
            }
        }
        if (shown.note.isNotEmpty()) {
            Text(shown.note, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
        }
        Row(verticalAlignment = Alignment.CenterVertically) {
            Quiet("Skip", onClick = { PlayQueuePhone.skip(context) })
            Quiet("Stop", onClick = { PlayQueuePhone.stop(context) })
        }
    }
}
