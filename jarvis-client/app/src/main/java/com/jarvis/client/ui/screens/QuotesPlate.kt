package com.jarvis.client.ui.screens

import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Row
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.Quotes
import com.jarvis.client.ui.parts.FoldText
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.TextInput
import com.jarvis.client.ui.parts.Toggle
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/** The most a picked file may hold before it is refused (the PC's own cap is 4 MB). */
private const val MAX_FILE_BYTES = 4_000_000

/**
 * Settings, Quotes ([Quotes], backend/jarvis_quotes.py). The owner's own list of
 * quotes, sent to this phone at the times HE chooses.
 *
 * There is no default frequency: turning the switch on with nothing chosen opens
 * the "how often?" chooser, and quotes start only once he saves a choice (the
 * owner, 2026-12-12: "Id like to choose the quote frequency"). Everything drawn
 * is the PC's own answer, re-read after each change. No approval card - a quote
 * changes nothing Atlas can do - but held on a stale link ([canAct]) like every
 * other change.
 */
@Composable
internal fun QuotesSection(canAct: Boolean = false) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    val context = LocalContext.current
    var reads by remember { mutableIntStateOf(0) }
    var view by remember { mutableStateOf<Quotes.View?>(null) }
    var unread by remember { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }
    var choosing by remember { mutableStateOf(false) }
    var turnOnAfter by remember { mutableStateOf(false) }
    var paste by remember { mutableStateOf("") }
    var confirmingClear by remember { mutableStateOf(false) }
    var favorites by remember { mutableStateOf<List<Pair<String, String>>>(emptyList()) }

    // The chooser's own fields, filled from the PC's plan when there is one.
    var mode by remember { mutableStateOf("random") }
    var count by remember { mutableStateOf("3") }
    var times by remember { mutableStateOf("08:00, 18:00") }
    var start by remember { mutableStateOf("09:00") }
    var end by remember { mutableStateOf("21:00") }
    val days = remember { mutableStateListOf(0, 1, 2, 3, 4, 5, 6) }

    LaunchedEffect(reads) {
        val v = JarvisRuntime.quotesView()
        view = v
        unread = v == null
        if (v != null) {
            favorites = if (v.favorites > 0) JarvisRuntime.quoteFavorites() else emptyList()
            v.plan?.let { p ->
                mode = p.mode
                if (p.count > 0) count = p.count.toString()
                if (p.times.isNotEmpty()) times = p.times.joinToString(", ")
                start = p.start
                end = p.end
                days.clear(); days.addAll(p.days)
            }
        }
    }

    fun act(block: suspend () -> Unit) {
        busy = true
        scope.launch {
            try { block() } finally {
                busy = false
                reads += 1
            }
        }
    }

    val pick = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri: Uri? ->
        if (uri == null) return@rememberLauncherForActivityResult
        act {
            val text = withContext(Dispatchers.IO) {
                runCatching {
                    context.contentResolver.openInputStream(uri)?.use { s ->
                        val bytes = s.readNBytesCompat(MAX_FILE_BYTES + 1)
                        if (bytes.size > MAX_FILE_BYTES) null else String(bytes, Charsets.UTF_8)
                    }
                }.getOrNull()
            }
            said = if (text == null) "That file is too big or could not be read. A text or CSV file under 4 MB works."
            else JarvisRuntime.quotesImport(text).second
        }
    }

    Section(Quotes.TITLE, trailing = { Quiet("Refresh", onClick = { reads += 1 }) }) {
        Plate {
            FoldText(Quotes.DETAIL, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            Gap(6)
            val v = view
            when {
                v == null && unread -> Text(Quotes.MISSING, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                v == null -> Text("Reading…", style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
                else -> {
                    if (v.fileUnreadable) {
                        Text(
                            "Your PC could not read its saved list, so it is keeping the file as it is and changing nothing.",
                            style = MaterialTheme.typography.bodySmall,
                            color = chrome.warnInk,
                        )
                        Gap(6)
                    }
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(Quotes.SWITCH, style = MaterialTheme.typography.titleSmall,
                            color = chrome.textHi, modifier = Modifier.weight(1f))
                        Toggle(
                            checked = v.enabled,
                            enabled = canAct && !busy,
                            onCheckedChange = { on ->
                                if (on && v.plan == null) {
                                    // No default: ask how often first.
                                    choosing = true
                                    turnOnAfter = true
                                    said = Quotes.ASK_HOW_OFTEN
                                } else act {
                                    val (_, s, needs) = JarvisRuntime.quotesSetPlan(null, on)
                                    said = s
                                    if (needs) { choosing = true; turnOnAfter = true }
                                }
                            },
                        )
                    }
                    Text(
                        "How often: ${v.planWords}" + (v.quietHours?.let { ". Never during quiet hours ($it)" } ?: ""),
                        style = MaterialTheme.typography.bodySmall,
                        color = chrome.textMid,
                    )
                    if (v.enabled && v.today.isNotEmpty()) {
                        Text("Today: ${v.today.joinToString(", ")}",
                            style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
                    }
                    if (!choosing) Quiet("Change how often", enabled = canAct && !busy, onClick = { choosing = true; turnOnAfter = false })

                    if (choosing) {
                        Gap(8)
                        Text(Quotes.ASK_HOW_OFTEN, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
                        Quotes.MODES.forEach { m ->
                            val chosen = m.id == mode
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text(
                                    (if (chosen) "${m.label} (chosen)" else m.label) + ". " + m.detail,
                                    style = MaterialTheme.typography.bodySmall,
                                    color = if (chosen) chrome.okInk else chrome.textMid,
                                    modifier = Modifier.weight(1f),
                                )
                                if (!chosen) Quiet("Choose", onClick = { mode = m.id })
                            }
                        }
                        Gap(4)
                        if (mode == "times") {
                            TextInput(times, { times = it }, label = "Times, like 08:00, 18:00",
                                placeholder = "08:00, 18:00")
                        } else {
                            TextInput(count, { count = it.filter(Char::isDigit).take(2) },
                                label = if (mode == "week") "How many a week (up to ${v.perWeek})" else "How many a day (up to ${v.perDay})")
                            Row {
                                TextInput(start, { start = it }, label = "From", modifier = Modifier.weight(1f))
                                Gap(6)
                                TextInput(end, { end = it }, label = "Until", modifier = Modifier.weight(1f))
                            }
                        }
                        Gap(4)
                        Text("Which days", style = MaterialTheme.typography.labelMedium, color = chrome.textHi)
                        Row {
                            Quotes.DAY_LETTERS.forEachIndexed { i, name ->
                                val on = i in days
                                Quiet(
                                    if (on) "[$name]" else name,
                                    color = if (on) chrome.okInk else chrome.textLo,
                                    onClick = { if (on) days.remove(i) else days.add(i) },
                                )
                            }
                        }
                        Gap(6)
                        Row {
                            Primary("Save", enabled = canAct && !busy, busy = busy, onClick = {
                                val timeList = times.split(',', ' ').mapNotNull { Quotes.cleanTime(it) }
                                val plan = Quotes.Plan(
                                    mode = mode,
                                    days = days.sorted(),
                                    times = timeList,
                                    count = count.toIntOrNull() ?: 0,
                                    start = Quotes.cleanTime(start) ?: start,
                                    end = Quotes.cleanTime(end) ?: end,
                                )
                                act {
                                    val (ok, s, _) = JarvisRuntime.quotesSetPlan(plan, if (turnOnAfter) true else null)
                                    said = s
                                    if (ok) { choosing = false; turnOnAfter = false }
                                }
                            })
                            Gap(6)
                            Secondary("Cancel", onClick = { choosing = false; turnOnAfter = false; said = null })
                        }
                    }

                    Gap(10)
                    Text(
                        if (v.usingOwn) "Your list: ${v.mine} quotes."
                        else "Your list is empty, so Atlas uses its ${v.builtIn} built-in quotes.",
                        style = MaterialTheme.typography.titleSmall,
                        color = chrome.textHi,
                    )
                    TextInput(paste, { paste = it }, label = "Add quotes", placeholder = Quotes.ADD_HINT,
                        singleLine = false, maxLines = 8)
                    Row {
                        Primary("Add", enabled = canAct && !busy && paste.isNotBlank(), onClick = {
                            val text = paste
                            act {
                                val (ok, s) = JarvisRuntime.quotesImport(text)
                                said = s
                                if (ok) paste = ""
                            }
                        })
                        Gap(6)
                        Secondary("Pick a file", enabled = canAct && !busy, onClick = {
                            pick.launch(arrayOf("text/plain", "text/csv", "text/comma-separated-values", "application/csv"))
                        })
                    }
                    Row {
                        Quiet("Send one now", enabled = canAct && !busy, onClick = {
                            act { said = JarvisRuntime.quotesAnother().second }
                        })
                        if (v.mine > 0) {
                            Quiet("Clear my list", color = chrome.warnInk, enabled = canAct && !busy,
                                onClick = { confirmingClear = true })
                        }
                    }

                    if (favorites.isNotEmpty()) {
                        Gap(8)
                        Text("Favorites", style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
                        favorites.forEach { (id, line) ->
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text(line, style = MaterialTheme.typography.bodySmall, color = chrome.textMid,
                                    modifier = Modifier.weight(1f))
                                Quiet("Unfavorite", enabled = canAct && !busy, onClick = {
                                    act { said = JarvisRuntime.quotesFavorite(id).second }
                                })
                            }
                        }
                    }
                }
            }
            said?.let {
                Gap(4)
                Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textMid,
                    modifier = Modifier.liveStatus())
            }
        }
    }

    if (confirmingClear) {
        AlertDialog(
            onDismissRequest = { confirmingClear = false },
            title = { Text("Clear your list?") },
            text = { Text(Quotes.CLEAR_ASK) },
            confirmButton = {
                TextButton(onClick = {
                    confirmingClear = false
                    act { said = JarvisRuntime.quotesClear().second }
                }) { Text("Clear it") }
            },
            dismissButton = { TextButton(onClick = { confirmingClear = false }) { Text("Keep it") } },
        )
    }
}

/** Reads at most [limit] bytes (InputStream.readNBytes is API 33+). */
private fun java.io.InputStream.readNBytesCompat(limit: Int): ByteArray {
    val out = java.io.ByteArrayOutputStream()
    val buf = ByteArray(16 * 1024)
    while (out.size() < limit) {
        val n = read(buf, 0, minOf(buf.size, limit - out.size()))
        if (n < 0) break
        out.write(buf, 0, n)
    }
    return out.toByteArray()
}
