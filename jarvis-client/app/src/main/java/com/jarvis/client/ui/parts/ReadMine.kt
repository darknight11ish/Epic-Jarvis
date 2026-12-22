package com.jarvis.client.ui.parts

import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Column
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.platform.PrivateClipboard
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/**
 * One of the owner's own messages: hold it for "Read aloud" (or "Stop
 * reading") and "Copy". [content] draws the message with the modifier it is
 * given. [enabled] false draws it plainly (Atlas's own lines).
 */
@OptIn(ExperimentalFoundationApi::class)
@Composable
fun ReadMineHold(text: String, enabled: Boolean = true, content: @Composable (Modifier) -> Unit) {
    if (!enabled || text.isBlank()) {
        content(Modifier)
        return
    }
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val reading by JarvisRuntime.readingMine.collectAsState()
    var open by remember { mutableStateOf(false) }
    var said by remember(text) { mutableStateOf("") }
    Column {
        content(
            Modifier.combinedClickable(
                onClick = {},
                onLongClickLabel = "Read aloud or copy",
                onLongClick = { open = true },
            ),
        )
        DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
            DropdownMenuItem(
                text = { Text(if (reading == text) "Stop reading" else "Read aloud") },
                onClick = {
                    open = false
                    said = ""
                    scope.launch { said = JarvisRuntime.readMineAloud(text) }
                },
            )
            DropdownMenuItem(
                text = { Text("Copy") },
                onClick = {
                    open = false
                    PrivateClipboard.copy(context, text)
                },
            )
        }
        if (said.isNotBlank()) {
            Text(said, style = MaterialTheme.typography.labelSmall, color = LocalChrome.current.textMid)
        }
    }
}
