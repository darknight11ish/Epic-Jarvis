package com.jarvis.client.ui.screens

import android.content.Context
import android.content.Intent
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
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
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.data.AppControlStore
import com.jarvis.client.net.CloseApps
import com.jarvis.client.platform.CloseAppsShizuku
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/**
 * "Close apps" (the owner's choice of 2026-12-31): the switch, the list and
 * what was done all live on the PC ([CloseApps]); this screen shows them and
 * asks for one change at a time. Turning on and adding raise a card; turning
 * off and removing only make Atlas do less, so they are at once.
 */
@Composable
internal fun CloseAppsSection(stale: Boolean) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var reads by remember { mutableIntStateOf(0) }
    var view by remember { mutableStateOf<CloseApps.View?>(null) }
    var said by remember { mutableStateOf("") }
    var shizuku by remember { mutableStateOf(CloseApps.Shizuku.NOT_RUNNING) }
    var picking by remember { mutableStateOf(false) }
    var choices by remember { mutableStateOf<List<CloseApps.App>>(emptyList()) }

    var asked by remember { mutableStateOf(false) }

    LaunchedEffect(reads, stale) {
        shizuku = CloseAppsShizuku.state(context)
        view = if (stale) null else JarvisRuntime.closeAppsView()
        asked = !stale
    }

    fun send(body: String, waiting: String) {
        said = waiting
        scope.launch {
            said = JarvisRuntime.closeAppsChange(body)
            reads += 1
        }
    }

    val chrome = LocalChrome.current
    val small = MaterialTheme.typography.bodySmall
    Section(CloseApps.TITLE, trailing = { Quiet("Refresh", onClick = { reads += 1 }) }) {
        Plate {
            val now = view
            SwitchRow(
                title = CloseApps.TITLE,
                big = true,
                detail = CloseApps.DETAIL,
                checked = now?.on == true,
                onChange = { wanted ->
                    send(
                        CloseApps.action(if (wanted) "on" else "off"),
                        if (wanted) "Waiting for your yes on the card." else "",
                    )
                },
            )
            Gap(8)
            Text(CloseApps.WARNING, style = small, color = chrome.warnInk)
            Gap(4)
            Text(CloseApps.HONEST, style = small, color = chrome.textMid)
            Gap(12)
            Text(shizuku.words ?: "Shizuku is running and allows Atlas.", style = small, color = chrome.textHi)
            if (shizuku == CloseApps.Shizuku.NOT_ALLOWED) {
                Gap(8)
                Secondary("Allow in Shizuku", modifier = Modifier.fillMaxWidth(), onClick = { CloseAppsShizuku.askPermission() })
            }
            Gap(12)
            if (now == null) {
                Text(
                    when {
                        stale -> "Not connected to your PC."
                        asked -> "Your PC did not answer. Its Atlas may need updating."
                        else -> "Asking your PC..."
                    },
                    style = small,
                    color = chrome.textLo,
                )
            } else {
                now.apps.forEach { app ->
                    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
                        Text(app.name, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi, modifier = Modifier.weight(1f))
                        Quiet("Remove", onClick = { send(CloseApps.remove(app), "") })
                    }
                }
                if (now.apps.isEmpty()) Text("No apps on the list yet.", style = small, color = chrome.textMid)
                Gap(8)
                Secondary(
                    if (picking) "Done adding" else "Add an app",
                    modifier = Modifier.fillMaxWidth(),
                    onClick = {
                        picking = !picking
                        if (picking) scope.launch { choices = withContext(Dispatchers.Default) { closable(context) } }
                    },
                )
                if (picking) {
                    val listed = now.apps.map { it.packageName }.toSet()
                    choices.filter { it.packageName !in listed }.forEach { app ->
                        Quiet(app.name, onClick = { send(CloseApps.add(app), "Waiting for your yes on the card.") })
                    }
                }
                Gap(8)
                Text(CloseApps.HOW_TO, style = small, color = chrome.textMid)
                if (now.on && now.apps.isNotEmpty()) {
                    Gap(8)
                    Secondary(
                        "Close them now",
                        modifier = Modifier.fillMaxWidth(),
                        onClick = { send(CloseApps.action("close"), "Asking...") },
                    )
                }
                now.runs.forEach {
                    Gap(4)
                    Text(it, style = small, color = chrome.textLo)
                }
            }
            if (said.isNotBlank()) {
                Gap(8)
                Text(said, style = small, color = chrome.textHi)
            }
            Gap(12)
            Text("Android does not let Atlas see what uses your battery. Android shows it here:", style = small, color = chrome.textMid)
            Gap(4)
            Secondary(
                "Battery use",
                modifier = Modifier.fillMaxWidth(),
                onClick = {
                    runCatching {
                        context.startActivity(Intent(Intent.ACTION_POWER_USAGE_SUMMARY).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                    }
                },
            )
        }
    }
}

/** Apps with an icon that Atlas would be willing to close, by name. */
private fun closable(context: Context): List<CloseApps.App> {
    val pm = context.packageManager
    val store = AppControlStore(context)
    val launchable = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
    return pm.queryIntentActivities(launchable, 0)
        .map { CloseApps.App(it.loadLabel(pm).toString(), it.activityInfo.packageName) }
        .distinctBy { it.packageName }
        .filter { JarvisRuntime.closeRefusal(context, store, it.packageName) == null }
        .sortedBy { it.name.lowercase() }
}
