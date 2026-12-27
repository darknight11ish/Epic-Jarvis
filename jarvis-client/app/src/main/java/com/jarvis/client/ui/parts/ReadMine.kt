package com.jarvis.client.ui.parts

import androidx.compose.foundation.layout.Column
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
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/**
 * One of the owner's own messages: hold it for Reply, Edit, Copy message,
 * Share and "Read aloud" (or "Stop reading"). [content] draws the message with
 * the modifier it is given. [enabled] false draws it plainly (Atlas's own lines).
 */
@Composable
fun ReadMineHold(
    text: String,
    enabled: Boolean = true,
    onReply: ((String) -> Unit)? = null,
    onEdit: ((String) -> Unit)? = null,
    content: @Composable (Modifier) -> Unit,
) {
    if (!enabled || text.isBlank()) {
        content(Modifier)
        return
    }
    val scope = rememberCoroutineScope()
    val reading by JarvisRuntime.readingMine.collectAsState()
    var open by remember { mutableStateOf(false) }
    var said by remember(text) { mutableStateOf("") }
    Column {
        content(Modifier.onHold { open = true })
        if (open) {
            MessageHold(
                text = text,
                onDismiss = { open = false },
                onReply = onReply,
                onEdit = onEdit,
                more = listOf(
                    HoldItem(if (reading == text) "Stop reading" else "Read aloud") {
                        said = ""
                        scope.launch { said = JarvisRuntime.readMineAloud(text) }
                    },
                ),
            )
        }
        if (said.isNotEmpty()) {
            Text(
                said,
                style = MaterialTheme.typography.labelSmall,
                color = LocalChrome.current.textMid,
            )
        }
    }
}
