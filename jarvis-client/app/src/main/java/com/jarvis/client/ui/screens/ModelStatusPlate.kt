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
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ApiError
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.ModelStatus
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.serialization.json.JsonObject

/**
 * "Loaded now" on the phone (2026-12-12; shapes and words are [ModelStatus],
 * the route is docs/JARVIS-API.md section 160.1): what is loaded into Atlas on
 * the PC right now, on which graphics card, and what Atlas itself is using -
 * in the PC's own words. Read when the plate opens and on Refresh. Read-only.
 */
@Composable
internal fun ModelLoadedSection() {
    ModelStatusSection(title = "Loaded now", read = { JarvisRuntime.modelResources() })
}

/**
 * "Measured results" on the phone (2026-12-12; docs/JARVIS-API.md section
 * 160.2): the speed runs and scorecards benchmarks already stored on the PC,
 * newest first. Starting a benchmark stays on the PC; this only reads.
 */
@Composable
internal fun ModelMeasuredSection() {
    ModelStatusSection(title = "Measured results", read = { JarvisRuntime.modelMeasured() })
}

@Composable
private fun ModelStatusSection(title: String, read: suspend () -> ApiResult<JsonObject>) {
    val chrome = LocalChrome.current
    var view by remember { mutableStateOf<ModelStatus.View?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var reads by remember { mutableIntStateOf(0) }

    LaunchedEffect(reads) {
        when (val r = read()) {
            is ApiResult.Ok -> {
                view = ModelStatus.view(r.value)
                error = null
            }
            is ApiResult.Failed -> error = failureWords(r.error)
        }
    }

    Section(title, trailing = { Quiet("Refresh", onClick = { reads += 1 }) }) {
        Plate {
            Text(ModelStatus.SCOPE, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            Gap(8)
            error?.let {
                Text(
                    it,
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.warnInk,
                    modifier = Modifier.liveStatus(),
                )
                Gap(8)
            }
            val v = view
            if (v == null) {
                if (error == null) {
                    Text("Asking your PC…", style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
                }
            } else {
                Column {
                    if (v.lines.isEmpty()) {
                        Text(ModelStatus.NO_WORDS, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
                    }
                    v.lines.forEachIndexed { i, line ->
                        if (i > 0) Gap(4)
                        Text(
                            line,
                            style = if (i == 0) MaterialTheme.typography.bodyMedium else MaterialTheme.typography.bodySmall,
                            color = if (i == 0 && v.available) chrome.textHi else chrome.textMid,
                        )
                    }
                    v.warnings.forEach { w ->
                        Gap(4)
                        Text(w, style = MaterialTheme.typography.bodySmall, color = chrome.warnInk)
                    }
                    v.rows.forEach { row ->
                        Gap(6)
                        Text(
                            listOf(row.day, row.title).filter { it.isNotEmpty() }.joinToString(" · "),
                            style = MaterialTheme.typography.labelSmall,
                            color = chrome.textLo,
                        )
                        Text(row.words, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                    }
                    ModelStatus.readAtLine(v)?.let {
                        Gap(6)
                        Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                    }
                }
            }
        }
    }
}

private fun failureWords(e: ApiError): String =
    ModelStatus.failure(e) ?: JarvisRuntime.noticeFor(e)
