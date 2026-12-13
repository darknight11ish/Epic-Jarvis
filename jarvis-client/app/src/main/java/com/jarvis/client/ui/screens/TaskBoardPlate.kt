package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.TaskBoard
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/**
 * One Tasks board - the desktop's card at the top of Brain, Work, here on Brain ([TaskBoard]).
 *
 * Four columns, one under the other on a narrow phone: Working, Ready for you,
 * Stopped, Done. Every word is the PC's. The only button is Close, and only on an
 * item the PC marks closable; it takes that ONE item off the board and cancels
 * nothing. Pause, cancel and answers stay in the lists each item names.
 */
@Composable
internal fun TaskBoardPlate() {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var view by remember { mutableStateOf<TaskBoard.View?>(null) }
    var read by remember { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(Unit) {
        view = JarvisRuntime.taskBoardView()
        read = true
    }

    fun close(id: String) {
        busy = true
        said = "Closing…"
        scope.launch {
            said = JarvisRuntime.closeTaskBoardItem(id)
            view = JarvisRuntime.taskBoardView()
            busy = false
        }
    }

    Section("Tasks board") {
        Plate {
            Text(TaskBoard.ABOUT, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            Gap(8)
            val v = view
            if (v == null) {
                Text(
                    if (read) "Your PC's Atlas has no Tasks board to show here yet." else "Reading…",
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textLo,
                )
            } else {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    v.columns.forEach { column ->
                        Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                            Text("${column.title} (${column.count})", style = MaterialTheme.typography.titleSmall,
                                color = chrome.textHi)
                            if (column.items.isEmpty()) {
                                Text("Nothing here.", style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
                            }
                            column.items.forEach { item ->
                                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                                    Column(Modifier.weight(1f)) {
                                        Text(item.what, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                                        Text(TaskBoard.detail(item), style = MaterialTheme.typography.labelSmall,
                                            color = chrome.textLo)
                                    }
                                    if (item.canClose) {
                                        Quiet("Close", enabled = !busy, onClick = { close(item.id) })
                                    }
                                }
                            }
                            if (column.older > 0) {
                                Text("And ${column.older} older.", style = MaterialTheme.typography.labelSmall,
                                    color = chrome.textLo)
                            }
                        }
                    }
                }
                TaskBoard.unreadLine(v)?.let {
                    Gap(6)
                    Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.warnInk)
                }
            }
            said?.let {
                Gap(6)
                Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textHi,
                    modifier = Modifier.liveStatus())
            }
        }
    }
}
