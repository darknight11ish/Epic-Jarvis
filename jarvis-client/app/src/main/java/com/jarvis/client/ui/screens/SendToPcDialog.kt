package com.jarvis.client.ui.screens

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.DocumentsContract
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.Folders
import com.jarvis.client.net.PhoneFiles
import com.jarvis.client.net.Upload
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

/** One file found in the folder the owner gave this phone. */
data class FoundFile(val uri: Uri, val path: String, val name: String, val mime: String, val size: Long)

private const val MAX_SEEN = 5000
private const val MAX_SHOWN = 10

/** Walks the granted folder by name only. No file is opened. */
fun searchPhoneFolder(context: Context, tree: Uri, query: String): List<FoundFile> {
    val found = ArrayList<FoundFile>()
    val queue = ArrayDeque<Pair<String, String>>()
    queue.add(DocumentsContract.getTreeDocumentId(tree) to "")
    var seen = 0
    val columns = arrayOf(
        DocumentsContract.Document.COLUMN_DOCUMENT_ID,
        DocumentsContract.Document.COLUMN_DISPLAY_NAME,
        DocumentsContract.Document.COLUMN_MIME_TYPE,
        DocumentsContract.Document.COLUMN_SIZE,
    )
    while (queue.isNotEmpty() && seen < MAX_SEEN) {
        val (id, above) = queue.removeFirst()
        val children = DocumentsContract.buildChildDocumentsUriUsingTree(tree, id)
        context.contentResolver.query(children, columns, null, null, null)?.use { c ->
            while (c.moveToNext() && seen < MAX_SEEN) {
                seen += 1
                val childId = c.getString(0) ?: continue
                val name = c.getString(1) ?: continue
                val mime = c.getString(2) ?: "application/octet-stream"
                if (mime == DocumentsContract.Document.MIME_TYPE_DIR) {
                    queue.add(childId to "$above$name/")
                } else if (PhoneFiles.matches("$above$name", query)) {
                    found.add(
                        FoundFile(
                            DocumentsContract.buildDocumentUriUsingTree(tree, childId),
                            "$above$name", name, mime, c.getLong(3),
                        ),
                    )
                }
            }
        }
    }
    return found
}

/** Gives back the read access Android granted for [tree]. */
private fun forgetFolder(context: Context, tree: String) {
    runCatching {
        context.contentResolver.releasePersistableUriPermission(
            Uri.parse(tree), Intent.FLAG_GRANT_READ_URI_PERMISSION,
        )
    }
}

/**
 * The questions, one at a time: the name, the phone folder (asked once), which
 * file, and the PC folder. The send itself is the ordinary upload.
 */
@Composable
fun SendToPcDialog(first: String, onDone: () -> Unit) {
    val context = LocalContext.current
    var typed by remember { mutableStateOf(first) }
    var query by remember { mutableStateOf(first) }
    var tree by remember { mutableStateOf(JarvisRuntime.settings.phoneSearchFolder) }
    var found by remember { mutableStateOf<List<FoundFile>?>(null) }
    var chosen by remember { mutableStateOf<FoundFile?>(null) }
    var folders by remember { mutableStateOf<List<Folders.Folder>?>(null) }
    var said by remember { mutableStateOf<String?>(null) }
    var foldersFailed by remember { mutableStateOf(false) }
    var tries by remember { mutableStateOf(0) }
    var sent by remember { mutableStateOf(false) }
    val uploadNow by JarvisRuntime.uploadNow.collectAsState()
    val uploadSaid by JarvisRuntime.uploadSaid.collectAsState()

    val pickFolder = rememberLauncherForActivityResult(
        ActivityResultContracts.OpenDocumentTree(),
    ) { uri ->
        if (uri != null) {
            if (tree.isNotBlank() && tree != uri.toString()) forgetFolder(context, tree)
            context.contentResolver.takePersistableUriPermission(uri, Intent.FLAG_GRANT_READ_URI_PERMISSION)
            JarvisRuntime.settings.phoneSearchFolder = uri.toString()
            tree = uri.toString()
        }
    }

    LaunchedEffect(query, tree) {
        found = null
        said = null
        if (query.isBlank() || tree.isBlank()) return@LaunchedEffect
        found = withContext(Dispatchers.IO) {
            runCatching { searchPhoneFolder(context, Uri.parse(tree), query) }.getOrNull()
        }
        if (found == null) said = "I could not read that folder. Choose it again."
    }
    LaunchedEffect(chosen, tries) {
        if (chosen == null) return@LaunchedEffect
        folders = null
        foldersFailed = false
        // No answer is not the same as an answer with no folders in it.
        val body = (JarvisRuntime.folders() as? ApiResult.Ok)?.value
        val read = body?.let { Folders.parse(it) }
        if (read == null) foldersFailed = true else folders = read.folders
    }

    AlertDialog(
        onDismissRequest = onDone,
        title = { Text("Send a file to your PC") },
        confirmButton = { TextButton(onClick = onDone) { Text(if (sent) "Close" else "Cancel") } },
        text = {
            Column(Modifier.heightIn(max = 380.dp).verticalScroll(rememberScrollState())) {
                val file = chosen
                val matches = found
                if (sent) {
                    // The upload's own words, so a refusal is never hidden.
                    val now = uploadNow
                    Text(
                        uploadSaid ?: if (now == null || now.total <= 0 || now.waiting) {
                            "Approve the card on your PC. You can close this; the send carries on."
                        } else {
                            Upload.progress(now.name, now.sent, now.total)
                        },
                    )
                } else if (file != null) {
                    val list = folders
                    if (foldersFailed) {
                        Text("I could not reach your PC to ask which folders it has.")
                        TextButton(onClick = { tries += 1 }) { Text("Try again") }
                    } else if (list == null) {
                        Text("Reading your PC's folders…")
                    } else if (list.isEmpty()) {
                        Text("Your PC lists no folders Atlas may look in. Add one on the PC first.")
                    } else {
                        Text("Which folder on your PC should \"${file.name}\" go into?")
                        list.forEach { folder ->
                            TextButton(onClick = {
                                val refusal = Upload.refusal(file.name, file.mime, file.size, Upload.Purpose.DOCUMENT)
                                if (refusal != null) {
                                    said = refusal
                                } else {
                                    val resolver = context.applicationContext.contentResolver
                                    JarvisRuntime.clearUploadSaid()
                                    JarvisRuntime.startSendDocuments(
                                        folder.path,
                                        listOf(Upload.Queued(file.name, file.mime) { resolver.openInputStream(file.uri) }),
                                        0,
                                        null,
                                    )
                                    sent = true
                                }
                            }) { Text(folder.name) }
                        }
                    }
                } else {
                    OutlinedTextField(
                        value = typed,
                        onValueChange = { typed = it },
                        label = { Text("What is the file called?") },
                        singleLine = true,
                    )
                    TextButton(enabled = typed.isNotBlank(), onClick = { query = typed.trim() }) { Text("Find it") }
                    if (tree.isBlank()) {
                        Text("Choose the phone folder it may be in. Atlas looks at file names there and nowhere else.")
                    } else if (query.isNotBlank() && matches != null) {
                        if (matches.isEmpty()) Text("No file named like that in the chosen folder.")
                        if (matches.size > MAX_SHOWN) Text("${matches.size} match. Showing $MAX_SHOWN; add a word.")
                        matches.take(MAX_SHOWN).forEach { m ->
                            TextButton(onClick = { chosen = m }) { Text(m.path) }
                        }
                    }
                    TextButton(onClick = { pickFolder.launch(null) }) {
                        Text(if (tree.isBlank()) "Choose a phone folder" else "Look in a different folder")
                    }
                    if (tree.isNotBlank()) {
                        TextButton(onClick = {
                            forgetFolder(context, tree)
                            JarvisRuntime.settings.phoneSearchFolder = ""
                            tree = ""
                        }) { Text("Stop looking there") }
                    }
                }
                said?.let { Text(it) }
            }
        },
    )
}
