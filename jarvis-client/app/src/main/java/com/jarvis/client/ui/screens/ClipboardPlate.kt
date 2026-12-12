package com.jarvis.client.ui.screens

import android.content.ClipData
import android.content.ClipDescription
import android.content.ClipboardManager
import android.content.Context
import android.os.Build
import android.os.PersistableBundle
import androidx.compose.foundation.layout.Arrangement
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
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.Devices
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/**
 * One-button clipboard push (2026-12-12, docs/JARVIS-API.md section 242).
 *
 * Two buttons, never automatic. "Send my clipboard to the PC" reads this
 * phone's clipboard at the moment it is pressed (the app is on screen, which is
 * the only time Android lets an app read it) and hands it to the PC's holding
 * slot. What the PC sent waits here until "Copy" is pressed, so nothing ever
 * lands on this phone's clipboard by itself. The copy is marked sensitive, so
 * Android does not show it in the clipboard preview.
 */
@Composable
internal fun ClipboardSection() {
    val chrome = LocalChrome.current
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var inbox by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(Unit) { inbox = JarvisRuntime.clipInbox() }

    Section("Clipboard") {
        Plate {
            Text(
                "Send what you copied on this phone to your PC, or copy what your PC sent. Only when you " +
                    "press a button, never by itself. Nothing is kept for more than ten minutes.",
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textMid,
            )
            Gap(10)
            Primary(
                text = "Send my clipboard to the PC",
                modifier = Modifier.fillMaxWidth(),
                enabled = !busy,
                onClick = {
                    scope.launch {
                        busy = true
                        try {
                            val manager = context.getSystemService(Context.CLIPBOARD_SERVICE) as? ClipboardManager
                            val text = runCatching {
                                manager?.primaryClip?.takeIf { it.itemCount > 0 }
                                    ?.getItemAt(0)?.coerceToText(context)?.toString()
                            }.getOrNull()
                            said = JarvisRuntime.pushClipboard(text)
                        } finally {
                            busy = false
                        }
                    }
                },
            )
            inbox?.let { text ->
                Gap(12)
                Text(
                    Devices.clipInboxLine(text.length),
                    style = MaterialTheme.typography.labelLarge,
                    color = chrome.textHi,
                )
                Gap(6)
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Secondary(text = "Copy", enabled = !busy, onClick = {
                        copySensitive(context, text)
                        said = "Copied to this phone's clipboard."
                        scope.launch { JarvisRuntime.clearClipInbox() }
                        inbox = null
                    })
                    Quiet("Forget it", color = chrome.textMid, enabled = !busy) {
                        scope.launch { JarvisRuntime.clearClipInbox() }
                        inbox = null
                        said = "Forgotten."
                    }
                }
            }
            said?.let {
                Gap(8)
                Text(
                    it,
                    style = MaterialTheme.typography.labelSmall,
                    color = chrome.textMid,
                    modifier = Modifier.liveStatus(),
                )
            }
        }
    }
}

/** Puts [text] on this phone's clipboard, marked sensitive so the preview hides it. */
private fun copySensitive(context: Context, text: String) {
    val manager = context.getSystemService(Context.CLIPBOARD_SERVICE) as? ClipboardManager ?: return
    val clip = ClipData.newPlainText("Atlas", text)
    if (Build.VERSION.SDK_INT >= 33) {
        clip.description.extras = PersistableBundle().apply {
            putBoolean(ClipDescription.EXTRA_IS_SENSITIVE, true)
        }
    }
    manager.setPrimaryClip(clip)
}
