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
import com.jarvis.client.net.CloudDial
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import java.text.DateFormat
import java.util.Date
import kotlinx.coroutines.launch

/**
 * Settings' "Cloud dial" ([CloudDial]): where the dial is, one button for each
 * tighter position, and the newest sends. Looser is chosen on the PC.
 */
@Composable
internal fun CloudDialSection() {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var reads by remember { mutableIntStateOf(0) }
    var view by remember { mutableStateOf<CloudDial.View?>(null) }
    var problem by remember { mutableStateOf<String?>(null) }
    var said by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }

    LaunchedEffect(reads) {
        when (val r = JarvisRuntime.cloudDial()) {
            is ApiResult.Ok -> {
                view = CloudDial.parse(r.value)
                problem = if (view == null) CloudDial.MISSING else null
            }
            is ApiResult.Failed -> problem = CloudDial.replyLine(r)
        }
    }

    Section(CloudDial.TITLE) {
        val small = MaterialTheme.typography.bodySmall
        Text(CloudDial.ABOUT, style = small, color = chrome.textMid)
        problem?.let { Text(it, style = small, color = chrome.warnInk) }
        val v = view ?: return@Section
        val now = v.positions.firstOrNull { it.mode == v.mode }
        Text("Now: ${v.name}", style = MaterialTheme.typography.bodyMedium)
        now?.let { Text(it.words, style = small, color = chrome.textMid) }
        if (v.why.isNotEmpty()) Text(v.why, style = small, color = chrome.warnInk)
        v.tighter.forEach { position ->
            Quiet(
                text = "Move to ${position.name}",
                enabled = !busy,
                color = chrome.textMid,
                onClick = {
                    busy = true
                    scope.launch {
                        said = JarvisRuntime.setCloudDial(position.mode)
                        busy = false
                        reads++
                    }
                },
            )
        }
        said?.let { Text(it, style = small, color = chrome.textMid, modifier = Modifier.liveStatus()) }
        Text(CloudDial.LOOSER_ON_PC, style = small, color = chrome.textMid)
        Text(CloudDial.SENDS_TITLE, style = MaterialTheme.typography.bodyMedium)
        Text(CloudDial.SENDS_ABOUT, style = small, color = chrome.textMid)
        if (v.sends.isEmpty()) Text(CloudDial.NOTHING_SENT, style = small, color = chrome.textMid)
        val clock = DateFormat.getDateTimeInstance(DateFormat.MEDIUM, DateFormat.SHORT)
        v.sends.forEach { send ->
            Text(
                CloudDial.sendLine(send, clock.format(Date((send.at * 1000).toLong()))),
                style = small,
                color = chrome.textMid,
            )
        }
    }
}
