package com.jarvis.client.ui.screens

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.ChatFullness
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/**
 * "Show how full the chat is" on the phone's Settings (2026-12-13;
 * [ChatFullness], backend jarvis_chat_fullness.py), drawn under "A new
 * conversation starts after" in the same row - the desktop's half is inside
 * `settings.html#idle-new` (chat-fullness-settings.js). "Turn off the chat
 * fullness line" in chat or Atlas Live changes the same switch.
 *
 * No change raises a card, so the switch is held only by the link ([canAct]).
 */
@Composable
internal fun ChatFullnessSection(canAct: Boolean) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var reads by remember { mutableIntStateOf(0) }
    var on by remember { mutableStateOf<Boolean?>(null) }
    var missing by remember { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(reads) {
        when (val r = JarvisRuntime.chatFullness()) {
            is ApiResult.Ok -> {
                on = ChatFullness.switchOn(r.value)
                missing = false
            }
            is ApiResult.Failed -> if (ChatFullness.missing(r.error)) missing = true
        }
    }

    Plate {
        Text(ChatFullness.DETAIL, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
        Gap(8)
        val now = on
        when {
            missing -> Text(ChatFullness.MISSING, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
            now == null -> Text("Reading…", style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
            else -> SwitchRow(
                title = ChatFullness.SWITCH,
                detail = null,
                checked = now,
                enabled = canAct && !busy,
                onChange = { want ->
                    if (!busy) {
                        busy = true
                        said = null
                        scope.launch {
                            try {
                                said = JarvisRuntime.setChatFullnessEnabled(want)
                            } finally {
                                busy = false
                                reads += 1
                            }
                        }
                    }
                },
            )
        }
        said?.let {
            Gap(4)
            Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textMid, modifier = Modifier.liveStatus())
        }
    }
}
