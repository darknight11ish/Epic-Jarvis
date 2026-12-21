package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.selection.toggleable
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.Role
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.WarmAhead
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/**
 * "Warm up while I type" (2026-12-21; [WarmAhead]): one switch, the PC's own,
 * off by default. One tap is one change, held on a stale link and re-read
 * after every write. No approval card for a tap; asked for in chat, the PC
 * shows a card first.
 */
@Composable
internal fun WarmAheadPlate(canAct: Boolean) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var reads by remember { mutableIntStateOf(0) }
    var view by remember { mutableStateOf<WarmAhead.View?>(null) }
    var problem by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(reads) {
        when (val r = JarvisRuntime.warmAhead()) {
            is ApiResult.Ok -> {
                view = WarmAhead.parse(r.value)
                problem = if (view == null) WarmAhead.MISSING else null
            }
            is ApiResult.Failed -> problem = if (WarmAhead.missing(r.error)) {
                WarmAhead.MISSING
            } else {
                "Couldn't read it: ${JarvisRuntime.noticeFor(r.error)}"
            }
        }
    }

    val v = view
    Row(
        Modifier
            .fillMaxWidth()
            .toggleable(
                value = v?.on == true,
                enabled = canAct && !busy && v != null,
                role = Role.Switch,
                onValueChange = { on ->
                    busy = true
                    said = null
                    scope.launch {
                        try {
                            said = JarvisRuntime.setWarmAhead(on)
                        } finally {
                            busy = false
                            reads += 1
                        }
                    }
                },
            ),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(WarmAhead.TITLE, style = MaterialTheme.typography.bodyMedium,
            color = chrome.textHi, modifier = Modifier.weight(1f))
        Switch(checked = v?.on == true, enabled = canAct && !busy && v != null, onCheckedChange = null)
    }
    Text(v?.detail ?: WarmAhead.DETAIL, style = MaterialTheme.typography.bodySmall,
        color = chrome.textMid)
    (problem ?: said)?.let {
        Gap(4)
        Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
    }
}
