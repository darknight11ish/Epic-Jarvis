package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Row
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
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ApiError
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.TutorSettings
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/**
 * "Teaching" ([TutorSettings], backend/jarvis_tutor_prefs.py): piece size, hints,
 * depth and how much to cover (Quick / Normal / Deep), the same four the desktop's
 * Settings shows, in the PC's own words. It sits under "How Jarvis talks", like the
 * desktop's. Each tap posts ONE key; the screen is then re-read from the PC, so what
 * is drawn is the PC's value, never the tap. No approval card (it only paces a
 * lesson), but held on a stale link like every other change ([canAct]).
 */
@Composable
internal fun TeachingSection(canAct: Boolean = false) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var reads by remember { mutableIntStateOf(0) }
    var view by remember { mutableStateOf<TutorSettings.View?>(null) }
    var readError by remember { mutableStateOf<String?>(null) }
    var missing by remember { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(reads) {
        when (val r = JarvisRuntime.tutorSettings()) {
            is ApiResult.Ok -> {
                view = TutorSettings.view(r.value)
                readError = null
                missing = false
            }
            is ApiResult.Failed -> {
                // An older PC has no such route: say so once, in words, not an error.
                missing = r.error is ApiError.NotFound || r.error is ApiError.NotAvailable
                readError = JarvisRuntime.noticeFor(r.error)
            }
        }
    }

    Section(TutorSettings.TITLE, trailing = { Quiet("Refresh", onClick = { reads += 1 }) }) {
        Plate {
            Text(
                TutorSettings.DETAIL,
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textMid,
            )
            Gap(6)
            val v = view
            when {
                missing -> Text(
                    TutorSettings.MISSING,
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textMid,
                )
                v == null && readError != null -> Text(
                    "Couldn't read it: ${readError.orEmpty()}",
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.warnInk,
                )
                v == null -> Text(
                    "Reading…",
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textLo,
                )
                !v.available -> Text(
                    TutorSettings.UNREAD,
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textMid,
                )
                else -> v.settings.forEach { setting ->
                    Gap(8)
                    Text(setting.title, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
                    setting.choices.forEach { choice ->
                        val chosen = choice.id == setting.value
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            // "(in use)" as well as the colour: not by colour alone.
                            Text(
                                if (chosen) "${choice.label} (in use)" else choice.label,
                                style = MaterialTheme.typography.bodySmall,
                                color = if (chosen) chrome.okInk else chrome.textMid,
                                modifier = Modifier.weight(1f),
                            )
                            if (!chosen) {
                                Quiet(
                                    "Use this",
                                    enabled = canAct && !busy,
                                    onClick = {
                                        busy = true
                                        said = TutorSettings.ASKING
                                        scope.launch {
                                            try {
                                                said = JarvisRuntime.setTutorSetting(v, setting.key, choice.id)
                                            } finally {
                                                busy = false
                                                reads += 1
                                            }
                                        }
                                    },
                                )
                            }
                        }
                    }
                }
            }
            said?.let {
                Gap(4)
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
