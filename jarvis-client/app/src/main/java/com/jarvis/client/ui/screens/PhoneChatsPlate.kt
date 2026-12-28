package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.jarvis.client.offline.PhoneChats
import com.jarvis.client.offline.PhoneChatsAndroid
import com.jarvis.client.offline.PhoneChatsWords
import com.jarvis.client.offline.PhoneOnlyWords
import com.jarvis.client.offline.PhoneToolsAndroid
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.TextInput
import com.jarvis.client.ui.parts.Toggle
import com.jarvis.client.ui.theme.LocalChrome
import java.text.DateFormat
import java.util.Date
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

/** How many chats are drawn at once; a search narrows to the rest. */
private const val SHOWN = 30

/**
 * The chats this phone answered, with a search over them and the phone's notes.
 * Hidden like History is, while "Hide memory lists and chat history" hides.
 */
@Composable
fun PhoneChatsPlate(
    privateHidden: Boolean = false,
    onShowPrivate: () -> Unit = {},
    showPrivateBusy: Boolean = false,
) {
    val context = LocalContext.current
    val chrome = LocalChrome.current
    val changes by PhoneChatsAndroid.changes.collectAsState()
    val settings = remember(context) { PhoneChatsAndroid.settings(context) }
    val keep = remember(changes) { settings.keep }
    var query by rememberSaveable { mutableStateOf("") }
    var deleting by remember { mutableStateOf<Long?>(null) }
    var deletingAll by remember { mutableStateOf(false) }

    val rows by produceState(initialValue = emptyList<PhoneChats.Hit>(), changes, query) {
        value = withContext(Dispatchers.IO) {
            val chats = PhoneChatsAndroid.store(context).all()
            if (query.isBlank()) {
                chats.map { PhoneChats.Hit(false, it.atMillis, it.question, it.answer, it.id) }
            } else {
                val notes = runCatching { PhoneToolsAndroid.notes(context).all() }.getOrDefault(emptyList())
                PhoneChats.search(query, chats, notes)
            }
        }
    }

    Plate {
        Column {
            Text(PhoneChatsWords.TITLE, style = MaterialTheme.typography.bodyLarge, color = chrome.textHi)
            Gap(4)
            Text(PhoneChatsWords.HELP, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            Gap(10)
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    PhoneChatsWords.KEEP_LABEL,
                    style = MaterialTheme.typography.bodyMedium,
                    color = chrome.textHi,
                    modifier = Modifier.weight(1f),
                )
                Toggle(checked = keep, enabled = true, onCheckedChange = { settings.keep = it })
            }
            Gap(10)
            if (privateHidden) {
                HiddenSection(PhoneChatsWords.HIDDEN_TITLE, busy = showPrivateBusy, onShow = onShowPrivate)
                return@Column
            }
            TextInput(value = query, onValueChange = { query = it }, label = PhoneChatsWords.SEARCH_LABEL)
            Gap(8)
            if (rows.isEmpty()) {
                Text(
                    if (query.isBlank()) PhoneChatsWords.NONE else PhoneChatsWords.NOTHING_FOUND,
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textMid,
                )
            }
            for (row in rows.take(SHOWN)) {
                Gap(10)
                Text(
                    DateFormat.getDateTimeInstance(DateFormat.MEDIUM, DateFormat.SHORT).format(Date(row.atMillis)) +
                        if (row.note) " · note" else "",
                    style = MaterialTheme.typography.labelSmall,
                    color = chrome.textLo,
                )
                Text(row.question, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                if (row.answer.isNotBlank()) {
                    Text(row.answer, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                }
                row.id?.let { id -> Quiet(PhoneChatsWords.DELETE, onClick = { deleting = id }) }
            }
            if (rows.isNotEmpty() && query.isBlank()) {
                Gap(12)
                Secondary(PhoneChatsWords.DELETE_ALL, modifier = Modifier.fillMaxWidth()) { deletingAll = true }
            }
        }
    }

    deleting?.let { id ->
        ConfirmDelete(PhoneChatsWords.ASK_ONE, onNo = { deleting = null }) {
            deleting = null
            PhoneChatsAndroid.store(context).delete(id)
            PhoneChatsAndroid.changed()
        }
    }
    if (deletingAll) {
        ConfirmDelete(PhoneChatsWords.ASK_ALL, onNo = { deletingAll = false }) {
            deletingAll = false
            PhoneChatsAndroid.store(context).clear()
            PhoneChatsAndroid.changed()
        }
    }
}

@Composable
private fun ConfirmDelete(words: String, onNo: () -> Unit, onYes: () -> Unit) {
    AlertDialog(
        onDismissRequest = onNo,
        text = { Text(words) },
        confirmButton = { TextButton(onClick = onYes) { Text(PhoneChatsWords.DELETE) } },
        dismissButton = { TextButton(onClick = onNo) { Text(PhoneChatsWords.STAY) } },
    )
}

/** History on a "Just this phone" set-up: the chats this phone keeps. */
@Composable
fun PhoneChatsScreen(
    onBack: () -> Unit,
    modifier: Modifier = Modifier,
    privateHidden: Boolean = false,
    onShowPrivate: () -> Unit = {},
    showPrivateBusy: Boolean = false,
) {
    Column(modifier.verticalScroll(rememberScrollState()).padding(20.dp)) {
        Secondary(PhoneOnlyWords.BACK, onClick = onBack)
        Gap(12)
        PhoneChatsPlate(privateHidden, onShowPrivate, showPrivateBusy)
    }
}
