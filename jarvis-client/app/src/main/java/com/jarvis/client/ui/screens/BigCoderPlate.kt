package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.fillMaxWidth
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
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.BigCoder
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Kicker
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/**
 * "The big coding model (30B coder)" on the phone (2026-12-12; words and rules
 * are [BigCoder], the route is docs/JARVIS-API.md section 126). Drawn inside
 * the "Big model (slow)" plate, where the desktop keeps the same switch.
 *
 * The button IS the switch, as on the desktop. ON raises one approval card on
 * the PC and waits for a live link ([canAct]); OFF works at once. After every
 * press the PC is asked again, so the label shows what the PC reports.
 */
@Composable
internal fun BigCoderSection(canAct: Boolean) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var view by remember { mutableStateOf<BigCoder.View?>(null) }
    var problem by remember { mutableStateOf<String?>(null) }
    var said by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    var reads by remember { mutableIntStateOf(0) }

    LaunchedEffect(reads) {
        when (val r = JarvisRuntime.bigCoder()) {
            is ApiResult.Ok -> {
                view = BigCoder.view(r.value)
                problem = if (view == null) BigCoder.OLD_PC else null
            }
            is ApiResult.Failed -> problem = BigCoder.failed(r.error)
        }
    }

    Gap(10)
    Plate {
        Kicker(BigCoder.TITLE, Modifier.semantics { heading() })
        Gap(4)
        val v = view
        if (v == null) {
            Text(
                problem ?: BigCoder.ASKING,
                style = MaterialTheme.typography.bodySmall,
                color = if (problem == null) chrome.textMid else chrome.warnInk,
            )
            return@Plate
        }
        Text(v.line, style = MaterialTheme.typography.bodySmall, color = chrome.textHi)
        if (v.runningLine.isNotEmpty()) {
            Gap(2)
            Text(v.runningLine, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        }
        // Turning it ON raises a card, so it needs a live link; OFF never waits.
        val held = !v.on && !canAct
        Gap(6)
        Secondary(
            text = if (v.on) BigCoder.TURN_OFF else BigCoder.TURN_ON,
            enabled = !busy && !held,
            busy = busy,
            modifier = Modifier.fillMaxWidth(),
            onClick = {
                val want = !v.on
                busy = true
                said = if (want) BigCoder.WAITING_CARD else BigCoder.ASKING
                scope.launch {
                    said = JarvisRuntime.setBigCoder(want)
                    busy = false
                    reads += 1
                }
            },
        )
        if (held) {
            Gap(4)
            Text(BigCoder.WAITING_LINK, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
        }
        said?.let {
            Gap(4)
            Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textMid, modifier = Modifier.liveStatus())
        }
    }
}
