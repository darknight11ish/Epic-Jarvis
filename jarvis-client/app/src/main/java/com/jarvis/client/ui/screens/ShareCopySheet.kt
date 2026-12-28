package com.jarvis.client.ui.screens

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.selection.toggleable
import androidx.compose.material3.Checkbox
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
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
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ApiError
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.ShareCopy
import com.jarvis.client.platform.PrivateClipboard
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.TextInput
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/**
 * Share a copy, and paste the reply ([ShareCopy];
 * docs/DESIGN-SEND-A-COPY.md) - one sheet for a chat, a note, a project
 * summary or a story page.
 *
 * It shows exactly the words that would leave, with the private-looking lines
 * marked; the owner unticks any line, then saves a file or copies. Atlas
 * sends nothing. The desktop's twin is `jarvis-desktop/src/share-copy.js`.
 *
 * [canAsk] offers "Ask Atlas about this" on a pasted reply, which puts it in
 * the message box as an attached file.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
internal fun ShareCopySheet(
    kind: ShareCopy.Kind,
    id: String,
    canAsk: Boolean,
    onClose: () -> Unit,
) {
    val chrome = LocalChrome.current
    val context = LocalContext.current
    val scope = rememberCoroutineScope()

    var preview by remember(kind, id) { mutableStateOf<ShareCopy.Preview?>(null) }
    var failed by remember(kind, id) { mutableStateOf<String?>(null) }
    val kept = remember(kind, id) { mutableStateListOf<Boolean>() }
    var said by remember(kind, id) { mutableStateOf<String?>(null) }
    var replies by remember(kind, id) { mutableStateOf<List<ShareCopy.Reply>?>(null) }
    var repliesFailed by remember(kind, id) { mutableStateOf<String?>(null) }
    var reload by remember(kind, id) { mutableIntStateOf(0) }
    var from by remember(kind, id) { mutableStateOf("") }
    var replyText by remember(kind, id) { mutableStateOf("") }
    var replySaid by remember(kind, id) { mutableStateOf<String?>(null) }
    var sureId by remember(kind, id) { mutableStateOf<String?>(null) }
    var busy by remember(kind, id) { mutableStateOf(false) }

    fun why(error: ApiError): String =
        if (error == ApiError.NotFound) ShareCopy.OLDER_PC else JarvisRuntime.noticeFor(error)

    LaunchedEffect(kind, id) {
        when (val r = JarvisRuntime.sharePreview(kind, id)) {
            is ApiResult.Failed -> failed = why(r.error)
            is ApiResult.Ok -> {
                val got = ShareCopy.preview(r.value)
                if (got == null) {
                    failed = ShareCopy.refusal(r.value) ?: "The PC's answer could not be read."
                } else {
                    kept.clear()
                    repeat(got.lines.size) { kept.add(true) }
                    preview = got
                }
            }
        }
    }
    LaunchedEffect(kind, id, reload) {
        when (val r = JarvisRuntime.shareReplies(kind, id)) {
            is ApiResult.Failed -> repliesFailed = why(r.error)
            is ApiResult.Ok -> {
                replies = ShareCopy.replies(r.value)
                repliesFailed = ShareCopy.refusal(r.value)
            }
        }
    }

    val saveFile = rememberLauncherForActivityResult(
        ActivityResultContracts.CreateDocument("text/plain"),
    ) { uri ->
        val got = preview
        if (uri != null && got != null) {
            val words = ShareCopy.chosenText(got.lines, kept)
            scope.launch {
                said = withContext(Dispatchers.IO) {
                    runCatching {
                        context.contentResolver.openOutputStream(uri, "wt")!!.use {
                            it.write(words.toByteArray())
                        }
                        "Saved. Atlas sent nothing."
                    }.getOrElse { "The file could not be saved." }
                }
            }
        }
    }

    ModalBottomSheet(
        onDismissRequest = onClose,
        sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
        containerColor = chrome.surface1,
    ) {
        LazyColumn(
            Modifier.fillMaxWidth().imePadding().padding(horizontal = 16.dp),
        ) {
            item {
                Text(
                    preview?.let { "${ShareCopy.BUTTON}: ${it.title}" } ?: ShareCopy.BUTTON,
                    style = MaterialTheme.typography.titleMedium,
                    color = chrome.textHi,
                )
                Gap(8)
            }
            val got = preview
            if (got == null) {
                item { Text(failed ?: "Reading…", color = chrome.textMid, modifier = Modifier.liveStatus()) }
            } else {
                item {
                    Text(got.warning, color = chrome.textHi, style = MaterialTheme.typography.bodyMedium)
                    got.notes.forEach { Text(it, color = chrome.textMid) }
                    Gap(6)
                    if (got.lines.none { it.text.isNotEmpty() }) {
                        Text("There are no words in this to share.", color = chrome.textMid)
                    } else {
                        Text(
                            ShareCopy.markedLine(ShareCopy.markedKept(got.lines, kept)),
                            color = chrome.textMid,
                            style = MaterialTheme.typography.bodySmall,
                        )
                    }
                    Gap(6)
                }
                itemsIndexed(got.lines) { i, line ->
                    if (line.text.isEmpty()) {
                        Gap(6)
                    } else {
                        val on = kept.getOrElse(i) { true }
                        Row(
                            Modifier.fillMaxWidth().heightIn(min = 48.dp).toggleable(
                                value = on,
                                role = Role.Checkbox,
                                onValueChange = { kept[i] = it },
                            ),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            Checkbox(checked = on, onCheckedChange = null)
                            Column(Modifier.weight(1f)) {
                                Text(
                                    line.text,
                                    style = MaterialTheme.typography.bodyMedium,
                                    color = if (on) chrome.textHi else chrome.textMid,
                                    textDecoration = if (on) null else TextDecoration.LineThrough,
                                )
                                if (line.marks.isNotEmpty()) {
                                    Text(
                                        line.marks.joinToString(", "),
                                        style = MaterialTheme.typography.labelSmall,
                                        color = chrome.badInk,
                                    )
                                }
                            }
                        }
                    }
                }
                item {
                    val empty = ShareCopy.chosenText(got.lines, kept).isEmpty()
                    Gap(8)
                    Primary("Save as a file", enabled = !empty) {
                        saveFile.launch(ShareCopy.fileName(got.title))
                    }
                    Gap(6)
                    Quiet("Copy", enabled = !empty) {
                        PrivateClipboard.copy(context, ShareCopy.chosenText(got.lines, kept))
                        said = "Copied. Paste it where you want to send it. Atlas sent nothing."
                    }
                    if (empty) Text(ShareCopy.NOTHING_LEFT, color = chrome.textMid)
                    said?.let { Text(it, color = chrome.textHi, modifier = Modifier.liveStatus()) }
                    Gap(16)
                    Text("Replies", style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
                    repliesFailed?.let { Text(it, color = chrome.badInk) }
                    if (replies?.isEmpty() == true) {
                        Text("No replies pasted yet.", color = chrome.textMid)
                    }
                }
                items(replies.orEmpty(), key = { it.id }) { reply ->
                    Column(Modifier.fillMaxWidth().padding(vertical = 6.dp)) {
                        Text("From: ${reply.from}", color = chrome.textMid,
                            style = MaterialTheme.typography.labelMedium)
                        Text(reply.text, color = chrome.textHi)
                        if (canAsk) {
                            Quiet("Ask Atlas about this") {
                                val refused = JarvisRuntime.askAboutReply(reply)
                                if (refused == null) onClose() else replySaid = refused
                            }
                        }
                        Quiet(
                            if (sureId == reply.id) "Delete for good?" else "Delete",
                            color = chrome.badInk,
                            enabled = !busy,
                        ) {
                            if (sureId != reply.id) {
                                sureId = reply.id
                            } else {
                                busy = true
                                scope.launch {
                                    val refused = JarvisRuntime.shareReplyDelete(reply.id)
                                    replySaid = refused ?: "Deleted."
                                    sureId = null
                                    busy = false
                                    reload += 1
                                }
                            }
                        }
                    }
                }
                item {
                    Gap(12)
                    Text("Paste a reply", style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
                    Text(ShareCopy.PASTE_HINT, color = chrome.textMid,
                        style = MaterialTheme.typography.bodySmall)
                    Gap(6)
                    TextInput(
                        value = from,
                        onValueChange = { from = it.take(ShareCopy.NAME_MAX) },
                        label = "From",
                    )
                    Gap(6)
                    TextInput(
                        value = replyText,
                        onValueChange = { replyText = it.take(ShareCopy.REPLY_MAX) },
                        label = "Their reply",
                        singleLine = false,
                        maxLines = 8,
                    )
                    Gap(6)
                    Primary("Keep this reply", enabled = !busy && replyText.isNotBlank()) {
                        busy = true
                        scope.launch {
                            val refused = JarvisRuntime.shareReplyAdd(kind, id, from, replyText)
                            if (refused == null) {
                                replyText = ""
                                replySaid = "Kept."
                                reload += 1
                            } else {
                                replySaid = refused
                            }
                            busy = false
                        }
                    }
                    replySaid?.let { Text(it, color = chrome.textHi, modifier = Modifier.liveStatus()) }
                    Gap(8)
                    Quiet("Close", onClick = onClose)
                    Gap(24)
                }
            }
        }
    }
}
