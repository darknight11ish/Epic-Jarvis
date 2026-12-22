package com.jarvis.client.ui.screens

import android.app.role.RoleManager
import android.content.Context
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import com.jarvis.client.data.UnknownCallerStore
import com.jarvis.client.data.UnknownCallers
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import java.util.Calendar

private fun roles(context: Context): RoleManager? =
    runCatching { context.getSystemService(RoleManager::class.java) }.getOrNull()

private fun roleAvailable(context: Context): Boolean =
    roles(context)?.let { runCatching { it.isRoleAvailable(RoleManager.ROLE_CALL_SCREENING) }.getOrDefault(false) } ?: false

private fun roleHeld(context: Context): Boolean =
    roles(context)?.let { runCatching { it.isRoleHeld(RoleManager.ROLE_CALL_SCREENING) }.getOrDefault(false) } ?: false

private fun startOfToday(): Long = Calendar.getInstance().apply {
    set(Calendar.HOUR_OF_DAY, 0); set(Calendar.MINUTE, 0); set(Calendar.SECOND, 0); set(Calendar.MILLISECOND, 0)
}.timeInMillis

/**
 * "Unknown callers", under Call recording in Settings (2026-12-12; the rules
 * are in [UnknownCallers], the Android half in AtlasCallScreener). Off by
 * default. Choosing a mode other than Off asks Android for the "Caller ID and
 * spam" role on Android's own screen, from the owner's tap only; the choice is
 * kept only once Android says yes. Off is immediate.
 */
@Composable
internal fun UnknownCallersCard() {
    val chrome = LocalChrome.current
    val context = LocalContext.current
    val store = remember { UnknownCallerStore(context) }
    var mode by remember { mutableStateOf(store.mode()) }
    var list by remember { mutableStateOf(store.all()) }
    var held by remember { mutableStateOf(roleHeld(context)) }
    var wanted by remember { mutableStateOf<UnknownCallers.Mode?>(null) }
    var said by remember { mutableStateOf<String?>(null) }

    val askRole = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) {
        held = roleHeld(context)
        val next = wanted
        wanted = null
        if (held && next != null) {
            store.setMode(next)
            mode = next
            said = null
        } else if (!held) {
            said = UnknownCallers.ROLE_REFUSED
        }
    }

    fun choose(m: UnknownCallers.Mode) {
        said = null
        if (m == UnknownCallers.Mode.OFF || held) {
            store.setMode(m)
            mode = m
            return
        }
        if (!roleAvailable(context)) {
            said = UnknownCallers.NO_ROLE_ON_PHONE
            return
        }
        val intent = roles(context)?.createRequestRoleIntent(RoleManager.ROLE_CALL_SCREENING)
        if (intent == null) {
            said = UnknownCallers.NO_ROLE_ON_PHONE
            return
        }
        wanted = m
        runCatching { askRole.launch(intent) }.onFailure { wanted = null; said = UnknownCallers.NO_ROLE_ON_PHONE }
    }

    Section(UnknownCallers.HEADING) {
        Plate {
            Text(UnknownCallers.INTRO, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            Gap(8)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                UnknownCallers.Mode.entries.forEach { m ->
                    val marked = Modifier.semantics { selected = mode == m }
                    if (mode == m) Primary(text = UnknownCallers.label(m), modifier = marked, onClick = { choose(m) })
                    else Secondary(text = UnknownCallers.label(m), modifier = marked, onClick = { choose(m) })
                }
            }
            if (mode == UnknownCallers.Mode.OFF && !held) {
                Gap(6)
                Text(UnknownCallers.NEEDS_ROLE, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            }
            if (mode == UnknownCallers.Mode.OFF && held) {
                Gap(6)
                Text(UnknownCallers.LET_GO, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            }
            said?.let {
                Gap(6)
                Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.warnInk, modifier = Modifier.liveStatus())
            }
            Gap(10)
            if (list.isEmpty()) {
                Text(UnknownCallers.EMPTY, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
            } else {
                Text(UnknownCallers.writeUp(list, startOfToday()), style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                Gap(4)
                list.take(10).forEach { c ->
                    Text(UnknownCallers.line(c), style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
                }
                Gap(6)
                Quiet(text = UnknownCallers.CLEAR, onClick = {
                    store.clear()
                    list = emptyList()
                    said = null
                })
            }
        }
    }
}
