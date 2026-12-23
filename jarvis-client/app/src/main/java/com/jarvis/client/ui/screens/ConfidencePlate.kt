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
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.Confidence
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/**
 * "How sure Atlas is" (2026-12-23): the desktop's choice of the same name, in
 * the PC's own words. Nothing is drawn for a PC without it.
 */
@Composable
internal fun ConfidencePlate(canAct: Boolean) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var reads by remember { mutableIntStateOf(0) }
    var view by remember { mutableStateOf<Confidence.View?>(null) }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(reads) {
        (JarvisRuntime.confidence() as? ApiResult.Ok)?.let { view = Confidence.parse(it.value) }
    }
    val v = view ?: return
    Plate {
        Text(v.title, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
        Text(v.detail, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
        v.choices.forEach { choice ->
            Gap(8)
            val chosen = choice.id == v.mode
            // "(in use)" as well as the colour: not by colour alone.
            Quiet(
                if (chosen) choice.label + " (in use)" else choice.label,
                enabled = canAct && !busy && !chosen,
                onClick = {
                    busy = true
                    scope.launch {
                        try {
                            said = JarvisRuntime.setConfidence(choice.id)
                        } finally {
                            busy = false
                            reads += 1
                        }
                    }
                },
            )
            Text(choice.why, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        }
        said?.let {
            Gap(8)
            Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        }
    }
}
