package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Column
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.MediaIndex
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome

/**
 * "Searchable recordings and videos" on the phone (2026-12-12; shapes and
 * words are [MediaIndex], the route is docs/JARVIS-API.md section 149). Drawn
 * inside the Folders row, because the index only ever looks inside the folders
 * listed there. Read-only: the PC's own state line, its disclosure and the
 * counts. The switch is spoken in chat and Delete stays on the PC, because the
 * PC refuses a phone's POST to this route.
 */
@Composable
internal fun MediaIndexSection() {
    val chrome = LocalChrome.current
    var view by remember { mutableStateOf<MediaIndex.View?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var reads by remember { mutableIntStateOf(0) }

    LaunchedEffect(reads) {
        when (val r = JarvisRuntime.mediaIndex()) {
            is ApiResult.Ok -> {
                view = MediaIndex.view(r.value)
                error = null
            }
            is ApiResult.Failed -> error = MediaIndex.failure(r.error) ?: JarvisRuntime.noticeFor(r.error)
        }
    }

    Section("Searchable recordings and videos", trailing = { Quiet("Refresh", onClick = { reads += 1 }) }) {
        Plate {
            error?.let {
                Text(
                    it,
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.warnInk,
                    modifier = Modifier.liveStatus(),
                )
                Gap(8)
            }
            val v = view
            if (v == null) {
                if (error == null) {
                    Text("Asking your PC…", style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
                }
            } else {
                Column {
                    v.line?.let {
                        Text(it, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                    }
                    MediaIndex.countsLine(v)?.let {
                        Gap(4)
                        Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                    }
                    v.disclosure?.let {
                        Gap(6)
                        Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                    }
                    Gap(6)
                    Text(MediaIndex.WHERE_TO_CHANGE, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                }
            }
        }
    }
}
