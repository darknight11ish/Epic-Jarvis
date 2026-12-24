package com.jarvis.client.ui.screens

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
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ModelFinder
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/** Models the PC found that fit its cards ([ModelFinder]). */
@Composable
internal fun ModelFinderSection(canAct: Boolean, onInstall: (String) -> Unit) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var found by remember { mutableStateOf<ModelFinder.Found?>(null) }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(Unit) { found = JarvisRuntime.modelSuggestions() }

    Plate {
        Quiet(ModelFinder.TITLE, enabled = canAct && !busy, onClick = {
            busy = true
            said = null
            scope.launch {
                val (answer, why) = JarvisRuntime.checkForModels()
                if (answer != null) found = answer
                said = why
                busy = false
            }
        })
        if (busy) {
            Text(ModelFinder.CHECKING, style = MaterialTheme.typography.labelSmall, color = chrome.textLo,
                modifier = Modifier.liveStatus())
        }
        said?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.warnInk) }
        val f = found
        if (f != null && !f.checked) {
            Text(ModelFinder.NOT_CHECKED, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        } else if (f != null) {
            val rows = ModelFinder.offered(f)
            if (rows.isEmpty()) {
                Text(ModelFinder.NONE, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            } else {
                Text(ModelFinder.NOT_MEASURED, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            }
            rows.forEach { c ->
                Gap(8)
                Text(c.ref, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                ModelFinder.sizeLine(c)?.let {
                    Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                }
                if (c.why.isNotEmpty()) {
                    Text(c.why, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
                }
                Quiet("Download", enabled = canAct, onClick = { onInstall(c.ref) })
            }
        }
    }
}
