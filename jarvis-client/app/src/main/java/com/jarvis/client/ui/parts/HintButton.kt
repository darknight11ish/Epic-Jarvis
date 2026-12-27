package com.jarvis.client.ui.parts

import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.compositionLocalOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.data.OffersPrefs
import com.jarvis.client.net.Hints

/** The hint of the screen on show, or null (none, or hints are off). Set by MainActivity. */
val LocalScreenHint = compositionLocalOf<Hints.Hint?> { null }

/** The hint for [screen] (its enum name), from the copy in this app's assets. */
@Composable
fun screenHint(screen: String): Hints.Hint? {
    val context = LocalContext.current
    val all = remember(context) {
        runCatching { context.assets.open(Hints.ASSET).bufferedReader().use { Hints.read(it.readText()) } }
            .getOrDefault(emptyList())
    }
    val mode by OffersPrefs.of(context).hints.collectAsState()
    return if (mode == Hints.OFF) null else Hints.forScreen(all, screen)
}

/** "?" in a screen's top bar. "Try it" puts the sentence in the chat box; nothing is sent. */
@Composable
fun HintButton() {
    val hint = LocalScreenHint.current ?: return
    var open by remember(hint.id) { mutableStateOf(false) }
    Quiet("?", modifier = Modifier.semantics { contentDescription = "Hint about this screen" }) { open = true }
    if (!open) return
    AlertDialog(
        onDismissRequest = { open = false },
        text = { Text(hint.text) },
        confirmButton = {
            Quiet("Try it: ${hint.tryIt}") {
                open = false
                JarvisRuntime.askInChat.value = hint.tryIt
            }
        },
        dismissButton = { Quiet("Close") { open = false } },
    )
}
