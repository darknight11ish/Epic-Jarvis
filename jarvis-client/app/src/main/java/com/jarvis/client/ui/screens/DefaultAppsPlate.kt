package com.jarvis.client.ui.screens

import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.platform.LocalContext
import com.jarvis.client.service.PhoneDefaultApps
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.theme.LocalChrome

/**
 * "Default apps" on this phone ([PhoneDefaultApps]): one setting with two ways,
 * ask Android each time or keep a list. Nothing is looked up until the owner
 * taps the yes. Works with the PC off: it is all this phone's.
 */
@Composable
internal fun DefaultAppsSection() {
    val context = LocalContext.current
    val chrome = LocalChrome.current
    var reads by remember { mutableIntStateOf(0) }
    var asking by remember { mutableStateOf(false) }
    // Read again after a change: `reads` is the key.
    val keeping = remember(reads) { PhoneDefaultApps.keeping(context) }
    val lines = remember(reads) { if (keeping) PhoneDefaultApps.lines(context) else emptyList() }

    Section("Default apps") {
        Plate {
            Text(
                "Atlas opens the apps this phone already uses unless you say otherwise, " +
                    "for example \"use Waze for driving\". This is about this phone only.",
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textLo,
            )
            Quiet(if (keeping) "Ask Android each time" else "Ask Android each time (on)", enabled = keeping) {
                PhoneDefaultApps.forget(context)
                reads++
            }
            Quiet(if (keeping) "Keep a list (on)" else "Keep a list", enabled = !keeping) { asking = true }
            if (keeping) {
                lines.forEach { Text(it, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi) }
                Quiet("Look again") {
                    PhoneDefaultApps.scan(context)
                    reads++
                }
                Quiet("Delete the list") {
                    PhoneDefaultApps.forget(context)
                    reads++
                }
            }
        }
    }

    if (asking) {
        AlertDialog(
            onDismissRequest = { asking = false },
            title = { Text("Keep a list of default apps?") },
            text = {
                Text(
                    "Atlas reads which app this phone uses for maps, web, email, music, texts and " +
                        "calendar, and saves the names on this phone only. Nothing is sent anywhere. " +
                        "You can delete the list at any time.",
                )
            },
            confirmButton = {
                Quiet("Keep the list") {
                    PhoneDefaultApps.scan(context)
                    asking = false
                    reads++
                }
            },
            dismissButton = { Quiet("Not now") { asking = false } },
        )
    }
}
