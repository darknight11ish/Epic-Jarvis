package com.jarvis.client.ui.screens

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.provider.Settings
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.platform.LocalContext
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.AsksFirst
import com.jarvis.client.net.PermissionsView
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/** What Android lets this app use, and the permissions behind each. */
private val PHONE_ACCESS = listOf(
    "Microphone" to listOf(Manifest.permission.RECORD_AUDIO),
    "Camera" to listOf(Manifest.permission.CAMERA),
    "Location" to listOf(
        Manifest.permission.ACCESS_COARSE_LOCATION, Manifest.permission.ACCESS_FINE_LOCATION,
    ),
    "Notifications" to listOf("android.permission.POST_NOTIFICATIONS"),
    "Read texts" to listOf(Manifest.permission.READ_SMS),
    "Send texts" to listOf(Manifest.permission.SEND_SMS),
    "Contacts" to listOf(Manifest.permission.READ_CONTACTS),
    "Photos" to listOf("android.permission.READ_MEDIA_IMAGES"),
)

/**
 * "Atlas's access at a glance" (the owner, 2026-12-28): pause, this phone,
 * recent activity, unused access. It can only make Atlas ask MORE.
 */
@Composable
internal fun PermissionsSection(canAct: Boolean) {
    val chrome = LocalChrome.current
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var reads by remember { mutableIntStateOf(0) }
    var view by remember { mutableStateOf<PermissionsView.View?>(null) }
    var lockedDown by remember { mutableStateOf<Boolean?>(null) }
    var said by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    val lockdownNow by JarvisRuntime.lockdown.collectAsState()

    LaunchedEffect(reads, lockdownNow) {
        when (val r = JarvisRuntime.asksFirst()) {
            is ApiResult.Ok -> {
                view = PermissionsView.parse(r.value)
                lockedDown = AsksFirst.parse(r.value)?.lockdown?.on
            }
            is ApiResult.Failed -> said = JarvisRuntime.noticeFor(r.error)
        }
    }

    fun change(block: suspend () -> String) {
        busy = true
        scope.launch {
            try {
                said = block()
            } finally {
                busy = false
                reads += 1
            }
        }
    }

    Section("Atlas's access at a glance", trailing = { Quiet("Refresh", onClick = { reads += 1 }) }) {
        Plate {
            Quiet(
                if (lockedDown == true) "Paused" else "Pause everything",
                color = chrome.warnInk, enabled = !busy && lockedDown == false,
                onClick = { change { JarvisRuntime.turnOnLockdown() } },
            )
            Text(
                if (lockedDown == true) {
                    "Everything that leaves your PC asks you first. Turn it off on the PC."
                } else {
                    "Makes everything that leaves your PC ask you first."
                },
                style = MaterialTheme.typography.labelSmall, color = chrome.textLo,
            )
            said?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textMid) }

            Gap(8)
            Text("This phone", style = MaterialTheme.typography.labelMedium, color = chrome.textMid)
            for ((label, names) in PHONE_ACCESS) {
                // Any one of them is enough (approximate location counts).
                val allowed = names.any {
                    context.checkSelfPermission(it) == PackageManager.PERMISSION_GRANTED
                }
                Text(
                    "$label: ${if (allowed) "allowed" else "not allowed"}",
                    style = MaterialTheme.typography.bodySmall,
                    color = if (allowed) chrome.textHi else chrome.textLo,
                )
            }
            Quiet("Change in Android settings", onClick = {
                context.startActivity(
                    Intent(
                        Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                        Uri.fromParts("package", context.packageName, null),
                    ).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
                )
            })

            val v = view ?: return@Plate
            Gap(8)
            Text("Recent activity", style = MaterialTheme.typography.labelMedium, color = chrome.textMid)
            if (v.recent.isEmpty()) {
                Text("Nothing to show.", style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
            }
            val now = System.currentTimeMillis() / 1000.0
            for (r in v.recent) {
                val times = if (r.times > 1) " (${r.times} times)" else ""
                Text(
                    "${r.what}$times · ${r.how} · ${PermissionsView.ago(r.atSeconds, now)}",
                    style = MaterialTheme.typography.bodySmall, color = chrome.textHi,
                )
            }
            if (v.unused.isNotEmpty()) {
                Gap(8)
                Text("Allowed but not used lately", style = MaterialTheme.typography.labelMedium,
                    color = chrome.textMid)
                for (u in v.unused) {
                    Text("${u.title}: not used in ${v.unusedDays} days",
                        style = MaterialTheme.typography.bodySmall, color = chrome.textHi)
                    Quiet("Ask me first from now on", enabled = !busy && canAct,
                        onClick = { change { JarvisRuntime.makeAskFirst(u.action) } })
                }
            }
        }
    }
}
