package com.jarvis.client.ui.screens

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
import androidx.compose.ui.text.font.FontWeight
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.OutsideLog
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.theme.LocalChrome
import java.text.DateFormat
import java.util.Date

/**
 * "What left this PC" ([OutsideLog], `GET /api/outside-log`): the PC's list of
 * every outside connection - when, which feature, which service, how big - and,
 * under it, in the PC's own words, what it cannot see. A read; nothing here sends
 * anything or changes anything.
 */
@Composable
internal fun OutsideLogSection() {
    val chrome = LocalChrome.current
    var reads by remember { mutableIntStateOf(0) }
    var view by remember { mutableStateOf<OutsideLog.View?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(reads) {
        when (val r = JarvisRuntime.outsideLog()) {
            is ApiResult.Ok -> { view = OutsideLog.view(r.value); error = null }
            is ApiResult.Failed -> error = JarvisRuntime.noticeFor(r.error)
        }
    }
    Section(OutsideLog.TITLE, trailing = { Quiet("Refresh", onClick = { reads += 1 }) }) {
        Plate {
            Text(OutsideLog.NOTE, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            Gap(6)
            val v = view
            when {
                v == null && error != null -> Text("Couldn't read it: ${error.orEmpty()}", style = MaterialTheme.typography.bodySmall, color = chrome.warnInk)
                v == null -> Text("Reading…", style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
                !v.available -> Text(v.why, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                else -> {
                    if (v.rows.isEmpty()) {
                        Text(OutsideLog.NONE, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                    } else {
                        Text(
                            "${v.rows.size} ${if (v.rows.size == 1) "entry" else "entries"} in the last ${v.days} days: " +
                                "${OutsideLog.bytes(v.bytesOut)} out, ${OutsideLog.bytes(v.bytesIn)} in.",
                            style = MaterialTheme.typography.labelMedium,
                            color = chrome.textHi,
                        )
                        v.rows.take(60).forEach { r ->
                            Gap(8)
                            Text(
                                DateFormat.getDateTimeInstance(DateFormat.SHORT, DateFormat.SHORT).format(Date(r.at * 1000)),
                                style = MaterialTheme.typography.labelSmall,
                                color = chrome.textLo,
                            )
                            Text(
                                "${r.feature} → ${r.service} (${r.where})",
                                style = MaterialTheme.typography.bodyMedium,
                                color = chrome.textHi,
                                fontWeight = FontWeight.Medium,
                            )
                            Text(
                                r.size + if (r.connections > 1) ", ${r.connections} connections" else "",
                                style = MaterialTheme.typography.bodySmall,
                                color = chrome.textMid,
                            )
                        }
                    }
                    v.sends?.let { s ->
                        Gap(12)
                        Text(s.title, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
                        Text(s.note, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                        if (s.rows.isEmpty()) {
                            Text(s.none, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                        }
                        s.rows.take(60).forEach { r ->
                            Gap(8)
                            Text(
                                DateFormat.getDateTimeInstance(DateFormat.SHORT, DateFormat.SHORT).format(Date(r.at * 1000)),
                                style = MaterialTheme.typography.labelSmall,
                                color = chrome.textLo,
                            )
                            Text(
                                "${r.what} → ${r.host}",
                                style = MaterialTheme.typography.bodyMedium,
                                color = chrome.textHi,
                                fontWeight = FontWeight.Medium,
                            )
                            Text(r.detail, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                        }
                        Gap(4)
                        Text(s.limits, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
                    }
                    if (v.cannotSee.isNotEmpty()) {
                        Gap(12)
                        Text(OutsideLog.SEE_TITLE, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
                        v.cannotSee.forEach {
                            Gap(4)
                            Text("• $it", style = MaterialTheme.typography.bodySmall, color = chrome.textMid, modifier = Modifier)
                        }
                    }
                }
            }
        }
    }
}
