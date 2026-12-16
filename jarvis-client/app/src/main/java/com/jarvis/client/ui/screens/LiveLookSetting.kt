package com.jarvis.client.ui.screens

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.platform.LocalContext
import com.jarvis.client.data.LiveLookStore
import com.jarvis.client.ui.LiveFullScreen
import com.jarvis.client.ui.LiveLook
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.theme.LocalChrome

/**
 * "How Live looks" in Settings -> Atlas Live (2026-12-14, the owner's "2A"):
 * full screen or the classic layout. See [LiveLook].
 *
 * Saved at once and drawn on the Live screen at once; there is nothing to
 * confirm because nothing leaves the phone, and the other choice puts it
 * back. Its own file so the Settings screen gains one line, not a block.
 */
@Composable
internal fun LiveLookSetting() {
    val chrome = LocalChrome.current
    val context = LocalContext.current
    LaunchedEffect(Unit) { LiveLookStore.load(context) }
    val look by LiveLookStore.look.collectAsState()
    Plate {
        Text(LiveFullScreen.TITLE, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
        Gap(8)
        Choices(
            options = LiveLook.entries,
            isSelected = { it == look },
            label = { it.label },
            onPick = { LiveLookStore.save(context, it) },
        )
        Gap(8)
        Text(look.line, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
        Gap(4)
        Text(
            "Before Live starts, the screen is the same either way. Only this phone changes.",
            style = MaterialTheme.typography.bodySmall,
            color = chrome.textLo,
        )
    }
}
