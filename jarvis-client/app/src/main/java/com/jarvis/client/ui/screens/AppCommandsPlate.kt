package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.selection.selectable
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import com.jarvis.client.data.AppCommands
import com.jarvis.client.data.AppControl
import com.jarvis.client.data.AppControlStore
import com.jarvis.client.platform.OtherAppShortcuts
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.TextInput
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

/**
 * The owner's saved commands, inside the App control plate (2026-12-26). Saving
 * one runs nothing: each use still raises its own approval card on the PC.
 */
@Composable
internal fun SavedCommandsBlock(refresh: Int) {
    val chrome = LocalChrome.current
    val context = LocalContext.current
    val store = remember { AppControlStore(context) }
    var version by remember { mutableIntStateOf(0) }
    var commands by remember { mutableStateOf<List<AppCommands.Command>>(emptyList()) }
    var adding by remember { mutableStateOf(false) }
    LaunchedEffect(version, refresh) { commands = store.commands() }

    Gap(12)
    Text(AppCommands.TITLE, style = MaterialTheme.typography.labelLarge, color = chrome.textHi)
    Gap(4)
    Text(AppCommands.DETAIL, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
    Gap(8)
    if (commands.isEmpty()) {
        Text(AppCommands.EMPTY, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
    } else {
        val apps = remember(version, refresh) { store.entries().associate { it.packageName to it.label } }
        commands.forEach { command ->
            Row(Modifier.fillMaxWidth().heightIn(min = 48.dp), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text(
                        "\"${command.phrase}\"",
                        style = MaterialTheme.typography.bodyMedium,
                        color = chrome.textHi,
                    )
                    Text(
                        AppCommands.summary(command, apps[command.packageName] ?: command.packageName),
                        style = MaterialTheme.typography.bodySmall,
                        color = chrome.textMid,
                    )
                }
                Quiet(
                    AppControl.REMOVE,
                    modifier = Modifier.semantics {
                        contentDescription = "Remove the command ${command.phrase}"
                    },
                    onClick = {
                        store.removeCommand(command.phrase)
                        version += 1
                    },
                )
            }
        }
    }
    Gap(8)
    Secondary(
        if (adding) AppCommands.CLOSE else AppCommands.ADD,
        modifier = Modifier.fillMaxWidth(),
        onClick = { adding = !adding },
    )
    if (adding) {
        AddCommandForm(store) {
            adding = false
            version += 1
        }
    }
}

@Composable
private fun AddCommandForm(store: AppControlStore, onSaved: () -> Unit) {
    val chrome = LocalChrome.current
    val context = LocalContext.current
    val apps = remember { store.entries() }
    var phrase by remember { mutableStateOf("") }
    var app by remember { mutableStateOf(apps.singleOrNull()) }
    var shortcut by remember { mutableStateOf<OtherAppShortcuts.Item?>(null) }
    var press by remember { mutableStateOf("") }
    var message by remember { mutableStateOf<String?>(null) }

    Gap(10)
    Text(AppCommands.PHRASE_LABEL, style = MaterialTheme.typography.labelMedium, color = chrome.textHi)
    Gap(4)
    TextInput(
        value = phrase,
        onValueChange = { phrase = it.take(AppCommands.PHRASE_MAX) },
        placeholder = AppCommands.PHRASE_HINT,
    )
    Gap(10)
    Text(AppCommands.APP_LABEL, style = MaterialTheme.typography.labelMedium, color = chrome.textHi)
    if (apps.isEmpty()) {
        Gap(4)
        Text(AppCommands.NO_APPS_YET, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
        return
    }
    apps.forEach { entry ->
        Choice(entry.label, selected = app?.packageName == entry.packageName) {
            app = entry
            shortcut = null
        }
    }
    val chosen = app ?: return
    val shortcuts by produceState(initialValue = emptyList<OtherAppShortcuts.Item>(), chosen.packageName) {
        value = withContext(Dispatchers.IO) { OtherAppShortcuts.list(context, chosen.packageName) }
    }
    Gap(10)
    Text(AppCommands.SHORTCUT_LABEL, style = MaterialTheme.typography.labelMedium, color = chrome.textHi)
    if (shortcuts.isNotEmpty()) {
        Choice(AppCommands.SHORTCUT_PRESS, selected = shortcut == null) { shortcut = null }
        shortcuts.forEach { item ->
            Choice("Shortcut: ${item.label}", selected = shortcut?.id == item.id) { shortcut = item }
        }
    } else if (!remember { OtherAppShortcuts.canRead(context) }) {
        Gap(4)
        Text(
            AppCommands.SHORTCUTS_NEED_ASSISTANT,
            style = MaterialTheme.typography.bodySmall,
            color = chrome.textLo,
        )
    }
    Gap(8)
    Text(
        if (shortcut == null) AppCommands.PRESS_LABEL else AppCommands.PRESS_BACKUP_LABEL,
        style = MaterialTheme.typography.bodySmall,
        color = chrome.textMid,
    )
    Gap(4)
    TextInput(
        value = press,
        onValueChange = { press = it.take(AppCommands.PRESS_MAX) },
        placeholder = AppCommands.PRESS_HINT,
    )
    message?.let {
        Gap(6)
        Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.warnInk)
    }
    Gap(8)
    Secondary(
        AppCommands.SAVE,
        modifier = Modifier.fillMaxWidth(),
        enabled = phrase.isNotBlank(),
        onClick = {
            val result = store.addCommand(
                AppCommands.Command(
                    phrase = phrase,
                    packageName = chosen.packageName,
                    press = press,
                    shortcutId = shortcut?.id.orEmpty(),
                    shortcutLabel = shortcut?.label.orEmpty(),
                ),
            )
            message = result.error
            if (result.error == null) onSaved()
        },
    )
}

@Composable
private fun Choice(words: String, selected: Boolean, onPick: () -> Unit) {
    val chrome = LocalChrome.current
    Row(
        Modifier
            .fillMaxWidth()
            .heightIn(min = 48.dp)
            .selectable(selected = selected, role = Role.RadioButton, onClick = onPick),
        horizontalArrangement = Arrangement.spacedBy(10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        RadioButton(selected = selected, onClick = null)
        Text(words, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
    }
}
