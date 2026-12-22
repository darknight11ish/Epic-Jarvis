package com.jarvis.client.ui.screens

import com.jarvis.client.ui.parts.rememberSwitchMove
import com.jarvis.client.ui.parts.chargeSweep
import com.jarvis.client.ui.parts.Toggle
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.selection.toggleable
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.unit.dp
import com.jarvis.client.data.AbilityTipsPrefs
import com.jarvis.client.net.AbilityTips
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

/** Reads the catalogue from this app's assets; empty when it cannot be read (then no tips). */
/** The parsed tips, kept for the life of the app: the file never changes while it runs. */
@Volatile private var cachedTips: List<AbilityTips.Tip>? = null

private suspend fun readTips(context: android.content.Context): List<AbilityTips.Tip> {
    cachedTips?.let { return it }
    return withContext(Dispatchers.IO) {
        runCatching {
            AbilityTips.read(context.assets.open(AbilityTips.ASSET).bufferedReader().use { it.readText() })
        }.getOrDefault(emptyList())
    }.also { if (it.isNotEmpty()) cachedTips = it }
}

/**
 * Settings: the off switch for gentle tips, and "start again". This phone only
 * ([AbilityTipsPrefs]); no request to the PC, no approval card. The line under
 * the switch is painted from what was really saved, never from the tap.
 */
@Composable
internal fun AbilityTipsPlate() {
    val chrome = LocalChrome.current
    val context = LocalContext.current
    val prefs = remember { AbilityTipsPrefs.of(context) }
    val state by prefs.state.collectAsState()
    var tips by remember { mutableStateOf<List<AbilityTips.Tip>>(emptyList()) }
    var said by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(Unit) { tips = readTips(context) }

    Gap(16)
    Text(AbilityTips.SETTINGS_TITLE, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
    Gap(4)
    val move = rememberSwitchMove(state.enabled, big = false)
    Row(
        Modifier.chargeSweep(move).fillMaxWidth().toggleable(
            value = state.enabled,
            role = Role.Switch,
            onValueChange = { on ->
                said = if (prefs.update { AbilityTips.setEnabled(it, on) }) {
                    if (on) "Tips are on." else "Tips are off."
                } else {
                    "Not saved: this phone could not keep the choice."
                }
            },
        ),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(AbilityTips.SETTINGS_SWITCH, style = MaterialTheme.typography.titleSmall,
            color = chrome.textHi, modifier = Modifier.weight(1f))
        Toggle(
            checked = state.enabled,
            onCheckedChange = null,
            move = move,
        )
    }
    Text(AbilityTips.SETTINGS_DETAIL, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
    val progress = AbilityTips.progressLine(tips, state)
    if (progress.isNotEmpty()) {
        Text(progress, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
    }
    Quiet(AbilityTips.SETTINGS_RESET) {
        said = if (prefs.update { AbilityTips.startOver(it) }) {
            "Done. Tips will start from the beginning."
        } else {
            "Not saved."
        }
    }
    said?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textMid) }
}

/**
 * Home: one quiet card under the status lines when the words the owner just
 * sent are close to something else Atlas can do. [said] is held in memory only;
 * only the tip's id and the day are stored. Waits until the answer has finished
 * ([streaming] false). "Got it" and "Not for me" only remember the answer.
 */
@Composable
internal fun AbilityTipLine(said: String?, streaming: Boolean) {
    val chrome = LocalChrome.current
    val context = LocalContext.current
    val prefs = remember { AbilityTipsPrefs.of(context) }
    var tip by remember { mutableStateOf<AbilityTips.Tip?>(null) }
    LaunchedEffect(said, streaming) {
        if (said.isNullOrBlank() || streaming) return@LaunchedEffect
        val today = java.time.LocalDate.now().toString()
        // Cheap checks first (the same two AbilityTips.pick makes): tips off, or one already
        // shown today, means nothing to read or parse.
        val now = prefs.state.value
        if (!now.enabled || now.lastDay == today) return@LaunchedEffect
        val pick = AbilityTips.pick(readTips(context), prefs.state.value, said, today) ?: return@LaunchedEffect
        // Remember it was shown BEFORE drawing it: a crash must not make it repeat.
        if (prefs.update { AbilityTips.markShown(it, pick.id, today) }) tip = pick
    }
    val t = tip ?: return
    Column(
        Modifier.fillMaxWidth().background(chrome.surface1).padding(start = 16.dp, end = 8.dp, top = 6.dp),
    ) {
        Text(AbilityTips.KICKER, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
        Text(t.title, style = MaterialTheme.typography.labelMedium, color = chrome.textHi)
        Text("${t.text} ${t.tryIt}", style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
        Row(verticalAlignment = Alignment.CenterVertically) {
            Quiet(AbilityTips.GOT_IT) {
                prefs.update { AbilityTips.answer(it, t.id, notForMe = false) }
                tip = null
            }
            Quiet(AbilityTips.NOT_FOR_ME, color = chrome.textMid) {
                prefs.update { AbilityTips.answer(it, t.id, notForMe = true) }
                tip = null
            }
        }
    }
}
