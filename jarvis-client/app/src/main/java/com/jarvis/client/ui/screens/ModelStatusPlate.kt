package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ApiError
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.BenchChoices
import com.jarvis.client.net.ModelStatus
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.Toggle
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
 * newest first. The list only reads.
 *
 * Below it, "Benchmark choices" (2026-12-16, [BenchChoices]): pick suites and
 * sizes, and [onBenchInChat] gets ONE chat sentence to put in the chat box.
 * Nothing is sent from here: the owner reads and sends it, and the PC checks it
 * through the same door a typed request goes through. Null hides the box.
 */
@Composable
internal fun ModelMeasuredSection(onBenchInChat: ((String) -> Unit)? = null) {
    val box: (@Composable () -> Unit)? = if (onBenchInChat == null) null else { { BenchChoicesBox(onBenchInChat) } }
    ModelStatusSection(
        title = "Measured results",
        read = { JarvisRuntime.modelMeasured() },
        extra = box,
    )
}

/** The benchmark choices box: the phone's copy of the desktop's, word for word. */
@Composable
private fun BenchChoicesBox(onPut: (String) -> Unit) {
    val chrome = LocalChrome.current
    var picks by remember { mutableStateOf(BenchChoices.DEFAULTS) }
    Plate {
        Text(BenchChoices.TITLE, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
        Gap(4)
        Text(BenchChoices.NOTE, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        Gap(8)
        BenchChoices.SUITES.forEach { suite ->
            val on = suite.id in picks.suites
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    suite.label,
                    style = MaterialTheme.typography.bodyMedium,
                    color = chrome.textHi,
                    modifier = Modifier.weight(1f),
                )
                Toggle(
                    checked = on,
                    onCheckedChange = { want ->
                        val ids = BenchChoices.SUITES.map { it.id }
                            .filter { if (it == suite.id) want else it in picks.suites }
                        picks = picks.copy(suites = ids.toSet())
                    },
                    modifier = Modifier.semantics { contentDescription = "Run the ${suite.label} suite" },
                )
            }
        }
        Gap(8)
        val speed = "speed" in picks.suites
        BenchDial("Window size", BenchChoices.sizeLabel(picks.numCtx), enabled = true) {
            picks = picks.copy(numCtx = BenchChoices.next(BenchChoices.NUM_CTX, picks.numCtx))
        }
        BenchDial("Prompt length (Speed)", BenchChoices.sizeLabel(picks.prefillTokens), enabled = speed) {
            picks = picks.copy(prefillTokens = BenchChoices.next(BenchChoices.PREFILL_TOKENS, picks.prefillTokens))
        }
        BenchDial("Answer length (Speed)", BenchChoices.sizeLabel(picks.numPredict), enabled = speed) {
            picks = picks.copy(numPredict = BenchChoices.next(BenchChoices.NUM_PREDICT, picks.numPredict))
        }
        BenchDial("Repeats (Speed)", picks.repeats.toString(), enabled = speed) {
            picks = picks.copy(repeats = BenchChoices.next(BenchChoices.REPEATS, picks.repeats))
        }
        Text(BenchChoices.SPEED_ONLY, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
        Gap(8)
        Text(
            BenchChoices.saidLine(picks),
            style = MaterialTheme.typography.bodySmall,
            color = chrome.textMid,
            modifier = Modifier.liveStatus(),
        )
        Gap(8)
        val words = BenchChoices.sentence(picks)
        Primary(BenchChoices.PUT_IN_CHAT, enabled = words.isNotEmpty()) { onPut(words) }
    }
}

/** One size: its name, and a button showing the value that steps to the next. */
@Composable
private fun BenchDial(title: String, value: String, enabled: Boolean, onNext: () -> Unit) {
    val chrome = LocalChrome.current
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text(
            title,
            style = MaterialTheme.typography.bodyMedium,
            color = if (enabled) chrome.textHi else chrome.textLo,
            modifier = Modifier.weight(1f),
        )
        Quiet(
            value,
            enabled = enabled,
            modifier = Modifier.semantics { contentDescription = "$title: $value. Tap for the next size." },
            onClick = onNext,
        )
    }
}

@Composable
private fun ModelStatusSection(
    title: String,
    read: suspend () -> ApiResult<JsonObject>,
    extra: (@Composable () -> Unit)? = null,
) {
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
        if (extra != null) {
            Gap(10)
            extra()
        }
    }
}

private fun failureWords(e: ApiError): String =
    ModelStatus.failure(e) ?: JarvisRuntime.noticeFor(e)
