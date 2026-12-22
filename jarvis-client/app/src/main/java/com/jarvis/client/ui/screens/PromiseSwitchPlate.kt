package com.jarvis.client.ui.screens

import com.jarvis.client.ui.parts.rememberSwitchMove
import com.jarvis.client.ui.parts.chargeSweep
import com.jarvis.client.ui.parts.Toggle
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.selection.toggleable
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
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.Role
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.PromiseOffer
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/**
 * Coming up: the switch for "Offer a reminder when I promise something in
 * chat" ([PromiseOffer], 2026-12-13) - the desktop's Brain -> Work -> Coming
 * up has the same one. Turning it on or off is immediate and raises no card:
 * it only decides whether Atlas ASKS; a reminder is only ever set up by the
 * owner's own tap on "Remind me". Not drawn at all when this PC has no such
 * route, and the line under the switch is painted from what the PC answered,
 * never from the tap.
 */
@Composable
internal fun PromiseSwitchRow() {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var reads by remember { mutableIntStateOf(0) }
    var status by remember { mutableStateOf<PromiseOffer.Status?>(null) }
    var said by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    LaunchedEffect(reads) { status = JarvisRuntime.promiseStatus() }
    val s = status ?: return

    Gap(12)
    val move = rememberSwitchMove(s.on, big = false)
    Row(
        Modifier.chargeSweep(move).fillMaxWidth().toggleable(
            value = s.on,
            enabled = !busy,
            role = Role.Switch,
            onValueChange = { on ->
                busy = true
                scope.launch {
                    try {
                        said = JarvisRuntime.setPromiseOffers(on)
                        reads++
                    } finally {
                        busy = false
                    }
                }
            },
        ),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(PromiseOffer.SWITCH, style = MaterialTheme.typography.bodyMedium,
            color = chrome.textHi, modifier = Modifier.weight(1f))
        Toggle(
            checked = s.on,
            onCheckedChange = null,
            enabled = !busy,
            move = move,
        )
    }
    Text(PromiseOffer.SWITCH_HINT, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
    Text(PromiseOffer.switchLine(s), style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
    said?.let { Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textMid) }
}
