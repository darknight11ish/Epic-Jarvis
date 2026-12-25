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
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.text.AnnotatedString
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.PhoneUpdate
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * "Update Atlas" on the phone (the owner's ask of 2026-11-18; shapes and the
 * PC's sentences are [PhoneUpdate], the routes are docs/JARVIS-API.md section
 * 226).
 *
 * This screen only READS the PC's update state and ASKS. Asking raises ONE
 * approval card on the PC; it is approved there with Windows Hello or on this
 * phone's Home screen with its own fingerprint or PIN, never from this
 * screen. It updates Atlas on the PC, not this phone's app, and says so.
 */
@Composable
internal fun UpdateSection(canAct: Boolean) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var view by remember { mutableStateOf<PhoneUpdate.View?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var said by remember { mutableStateOf<PhoneUpdate.Said?>(null) }
    var asking by remember { mutableStateOf(false) }
    var reads by remember { mutableIntStateOf(0) }
    val clipboard = LocalClipboardManager.current
    val save: (String) -> Unit = { body ->
        scope.launch {
            JarvisRuntime.saveUpdateChoice(body)?.let {
                said = PhoneUpdate.Said(it, waiting = false)
            }
            reads += 1
        }
    }

    LaunchedEffect(reads) {
        when (val r = JarvisRuntime.updateStatus()) {
            is ApiResult.Ok -> {
                view = PhoneUpdate.view(r.value)
                error = null
            }
            is ApiResult.Failed -> error = PhoneUpdate.failure(r.error) ?: JarvisRuntime.noticeFor(r.error)
        }
    }
    // While a card is waiting or an update is running, read the PC again every
    // few seconds so the line is true; otherwise leave it alone.
    val active = view?.let { it.waiting || it.busy } == true
    LaunchedEffect(active) {
        while (active) {
            delay(PhoneUpdate.POLL_MS)
            reads += 1
        }
    }

    Section("Update Atlas", trailing = { Quiet("Refresh", onClick = { reads += 1 }) }) {
        Plate {
            Text(
                PhoneUpdate.SCOPE,
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textMid,
            )
            Gap(8)

            error?.let {
                Text(
                    "Couldn't read the update state: $it",
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.warnInk,
                )
                Gap(8)
            }

            val v = view
            if (v == null) {
                Text(
                    "Reading the update state…",
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textLo,
                )
            } else {
                Column {
                    Text(
                        PhoneUpdate.headline(v),
                        style = MaterialTheme.typography.bodyMedium,
                        color = if (v.failed) chrome.badInk else chrome.textHi,
                        modifier = Modifier.liveStatus(),
                    )
                    PhoneUpdate.versions(v)?.let {
                        Gap(2)
                        Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
                    }
                    v.outOfStep?.let {
                        Gap(6)
                        Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.warnInk)
                    }
                    if (v.waiting) {
                        Gap(2)
                        Text(
                            "Approve it on your PC or on this phone's Home screen. It runs out in " +
                                "${v.expiresIn ?: 0} seconds if you do nothing, and then nothing changes.",
                            style = MaterialTheme.typography.labelSmall,
                            color = chrome.textLo,
                        )
                    }
                    if (v.failed && (v.reason.isNotEmpty() || v.ending.isNotEmpty())) {
                        Gap(2)
                        Text(
                            v.reason.ifEmpty { v.ending },
                            style = MaterialTheme.typography.labelSmall,
                            color = chrome.textLo,
                        )
                    }
                    PhoneUpdate.lastOutcomeWords(v)?.let {
                        Gap(2)
                        Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                    }
                    v.problem?.let {
                        Gap(6)
                        Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.warnInk)
                        v.report?.let { report ->
                            Quiet("Copy report", onClick = { clipboard.setText(AnnotatedString(report)) })
                        }
                    }
                    v.onFailedCheck?.let { choice ->
                        Gap(6)
                        Text(
                            PhoneUpdate.CHOICE_TITLE + ": " +
                                if (choice == "undo") PhoneUpdate.CHOICE_UNDO else PhoneUpdate.CHOICE_KEEP,
                            style = MaterialTheme.typography.labelSmall,
                            color = chrome.textHi,
                        )
                        Text(
                            PhoneUpdate.CHOICE_NOTE,
                            style = MaterialTheme.typography.labelSmall,
                            color = chrome.textLo,
                        )
                        Quiet(
                            "Change to: " +
                                if (choice == "undo") PhoneUpdate.CHOICE_KEEP else PhoneUpdate.CHOICE_UNDO,
                            onClick = { save(PhoneUpdate.choiceBody(choice != "undo")) },
                        )
                        if (v.trimming) {
                            Quiet(
                                PhoneUpdate.STOP_TRIMMING,
                                onClick = { save(PhoneUpdate.STOP_TRIMMING_BODY) },
                            )
                        }
                    }
                }
                Gap(6)
                Secondary(
                    "Ask to update Atlas on my PC",
                    enabled = canAct && v.canRequest && !asking,
                    busy = asking,
                    onClick = {
                        asking = true
                        scope.launch {
                            said = JarvisRuntime.requestUpdate()
                            asking = false
                            reads += 1
                        }
                    },
                )
                PhoneUpdate.greyedWhy(v)?.let {
                    Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                }
            }

            said?.let {
                Gap(8)
                Text(
                    it.text,
                    style = MaterialTheme.typography.bodySmall,
                    color = if (it.waiting) chrome.textHi else chrome.warnInk,
                    modifier = Modifier.liveStatus(),
                )
            }
            if (!canAct) {
                Gap(4)
                Text(PhoneUpdate.STALE, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            }
            Gap(8)
            Text(
                PhoneUpdate.CARD_WORDS,
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textLo,
            )
        }
    }
}
