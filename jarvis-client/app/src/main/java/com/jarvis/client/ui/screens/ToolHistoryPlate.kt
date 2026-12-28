package com.jarvis.client.ui.screens

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.SectionRead
import com.jarvis.client.net.ToolHistory
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.ageText
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.serialization.json.JsonObject

/**
 * [ToolHistory] on the "Past approvals" screen - the phone's copy of the
 * desktop's Activity card, which holds the same. Read-only.
 *
 * WHILE HIDDEN, NOTHING IS READ OR DRAWN: the screen's own heading and Show
 * already cover it, the rule [ContentRiskSection] follows.
 *
 * @param refresh changes when the screen's Refresh is pressed.
 */
@Composable
internal fun ToolHistorySection(hidden: Boolean, refresh: Int) {
    if (hidden) return
    val chrome = LocalChrome.current
    var answer by remember { mutableStateOf<Pair<JsonObject?, SectionRead>?>(null) }
    var open by rememberSaveable { mutableStateOf(false) }

    LaunchedEffect(refresh) { answer = JarvisRuntime.readToolHistory() }

    Section(ToolHistory.TITLE) {
        Plate {
            val body = answer?.first
            val read = answer?.second
            when {
                read == null -> Text(ToolHistory.READING, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
                read == SectionRead.Absent ->
                    Text(ToolHistory.NOT_HERE, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                read is SectionRead.Failed || body == null -> Text(
                    "Could not read the tool history" +
                        ((read as? SectionRead.Failed)?.let { ": ${it.reason}" } ?: "."),
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.warnInk,
                )
                else -> {
                    val view = ToolHistory.parse(body)
                    val withheld = view.withheld
                    if (withheld != null || view.tools.isEmpty()) {
                        Text(
                            withheld ?: ToolHistory.NONE,
                            style = MaterialTheme.typography.bodySmall,
                            color = chrome.textMid,
                        )
                    } else {
                        val now = System.currentTimeMillis()
                        fun ago(seconds: Double) =
                            if (seconds > 0) ageText(now - (seconds * 1000).toLong()) else ""

                        Text(view.summary, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                        if (!view.logging) {
                            Text(ToolHistory.LOGGING_OFF, style = MaterialTheme.typography.bodySmall, color = chrome.warnInk)
                        }
                        view.changes.forEach { change ->
                            Gap(4)
                            Text(
                                "${change.label} turned ${if (change.on) "on" else "off"} · ${ago(change.atSeconds)}",
                                style = MaterialTheme.typography.labelSmall,
                                color = chrome.textMid,
                            )
                        }
                        Gap(6)
                        Quiet(if (open) ToolHistory.HIDE else ToolHistory.SHOW, onClick = { open = !open })
                        if (open) {
                            view.shown.forEach { tool ->
                                Gap(8)
                                Text(
                                    "${tool.label} (${if (tool.on) "on" else "off"})",
                                    style = MaterialTheme.typography.bodyMedium,
                                    color = chrome.textHi,
                                )
                                Text(
                                    ToolHistory.line(tool, ago(tool.lastUsedSeconds)),
                                    style = MaterialTheme.typography.labelSmall,
                                    color = if (tool.failed > 0) chrome.warnInk else chrome.textMid,
                                )
                            }
                            if (view.rest.isNotEmpty()) {
                                Gap(8)
                                Text(
                                    "Off and not used (${view.rest.size}): " +
                                        view.rest.joinToString(", ") { it.label },
                                    style = MaterialTheme.typography.labelSmall,
                                    color = chrome.textMid,
                                )
                            }
                            Gap(8)
                            Text(view.note, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                        }
                    }
                }
            }
        }
    }
}
