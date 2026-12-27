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
import com.jarvis.client.net.AnswerButtonsSettings
import com.jarvis.client.ui.parts.FoldText
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/**
 * "Answer buttons" ([AnswerButtonsSettings], backend/jarvis_answer_buttons.py):
 * the same eight choices the desktop's Settings shows, in the PC's own words,
 * under "How Jarvis talks". Each tap posts ONE key; the screen is then re-read
 * from the PC, so what is drawn is the PC's value, never the tap. No approval
 * card (a button only types an answer), but held on a stale link ([canAct]).
 */
@Composable
internal fun AnswerButtonsSection(canAct: Boolean = false) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var reads by remember { mutableIntStateOf(0) }
    var view by remember { mutableStateOf<AnswerButtonsSettings.View?>(null) }
    var readError by remember { mutableStateOf<String?>(null) }
    var missing by remember { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(reads) {
        when (val r = JarvisRuntime.answerButtonsSettings()) {
            is ApiResult.Ok -> {
                view = AnswerButtonsSettings.view(r.value)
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

    Section(AnswerButtonsSettings.TITLE, trailing = { Quiet("Refresh", onClick = { reads += 1 }) }) {
        Plate {
            FoldText(
                AnswerButtonsSettings.DETAIL,
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textMid,
            )
            Gap(6)
            val v = view
            when {
                missing -> Text(
                    AnswerButtonsSettings.MISSING,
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
                    AnswerButtonsSettings.UNREAD,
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
                                        said = AnswerButtonsSettings.ASKING
                                        scope.launch {
                                            try {
                                                said = JarvisRuntime.setAnswerButtonsSetting(v, setting.key, choice.id)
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
