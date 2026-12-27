package com.jarvis.client.ui.screens

import android.content.ActivityNotFoundException
import android.content.ClipData
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Environment
import android.provider.MediaStore
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.core.content.FileProvider
import com.jarvis.client.net.VisualChat
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.VisualCard
import com.jarvis.client.ui.theme.LocalAccent
import com.jarvis.client.ui.theme.LocalChrome
import java.io.File
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.JsonObject

/** What Home passes down for the picture card under the answer on screen. */
@Immutable
internal data class VisualAnswer(
    /** The `: jarvis-visual` id of THIS answer, or null when it has no card. */
    val visualId: String?,
    /** "Hide memory lists and chat history" is on: no saving (the card is part of the answer). */
    val hidden: Boolean,
    /** `GET /api/chat/visual` ([com.jarvis.client.JarvisRuntime.visualCard]). */
    val load: suspend (String?) -> VisualChat.Read,
    /** `POST /api/chat/visual/export` ([com.jarvis.client.JarvisRuntime.exportVisual]). */
    val export: suspend (JsonObject, String) -> Pair<VisualChat.Exported?, String>,
    /** A product list's next step, sent as typed words. */
    val onSend: ((String) -> Unit)? = null,
    /** "Ask a cloud model" on a product list; null draws no button. */
    val onCloud: ((String) -> Unit)? = null,
)

/**
 * The card under an answer (docs/JARVIS-API.md section 270), with Share and
 * Save to phone. Nothing when the answer has none. The card is held in this
 * composable's memory only.
 */
@Composable
internal fun VisualAnswerBlock(answer: VisualAnswer) {
    val id = answer.visualId ?: return
    if (!VisualChat.isId(id)) return
    val chrome = LocalChrome.current
    var read by remember(id) { mutableStateOf<VisualChat.Read?>(null) }
    LaunchedEffect(id) { read = answer.load(id) }
    Gap(8)
    when (val r = read) {
        null -> Unit
        is VisualChat.Read.Gone -> Text(r.message, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
        is VisualChat.Read.Failed -> Text(r.why, style = MaterialTheme.typography.labelSmall, color = chrome.warnInk)
        is VisualChat.Read.Shown -> {
            VisualCard(r.card.visual, onSend = answer.onSend, onCloud = answer.onCloud)
            if (answer.hidden) {
                Text(VisualChat.HIDDEN, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
            } else {
                SaveRow(r.card, answer)
            }
        }
    }
}

@Composable
private fun SaveRow(card: VisualChat.Card, answer: VisualAnswer) {
    if (card.formats.isEmpty()) return
    val chrome = LocalChrome.current
    val accent = LocalAccent.current
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var format by remember(card) { mutableStateOf(card.formats.first()) }
    var busy by remember(card) { mutableStateOf(false) }
    var said by remember(card) { mutableStateOf("") }

    fun give(use: suspend (VisualChat.Exported) -> String) {
        busy = true
        said = ""
        scope.launch {
            val (file, why) = answer.export(card.visual, format)
            said = if (file == null) why else use(file)
            busy = false
        }
    }

    Gap(8)
    Text("Save it as:", style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
    Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState())) {
        card.formats.forEach { f ->
            val words = VisualChat.FORMAT_WORDS[f] ?: f
            Quiet(
                if (f == format) "● $words" else words,
                color = if (f == format) accent else chrome.textMid,
            ) { format = f }
        }
    }
    Secondary("Share", Modifier.fillMaxWidth(), busy = busy) {
        give { file -> withContext(Dispatchers.IO) { shareCard(context, file) } }
    }
    Gap(6)
    Secondary("Save to phone", Modifier.fillMaxWidth(), busy = busy) {
        give { file -> withContext(Dispatchers.IO) { saveCard(context, file) } }
    }
    if (said.isNotEmpty()) {
        Text(said, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
    }
}

/**
 * Android's Share sheet, with the file in this app's private cache handed over
 * read-only (`${applicationId}.cards`, res/xml/card_share_paths.xml). Only the
 * newest card file is kept there.
 */
private fun shareCard(context: Context, file: VisualChat.Exported): String = try {
    val dir = File(context.cacheDir, "cards")
    dir.listFiles()?.forEach { it.delete() }
    dir.mkdirs()
    val out = File(dir, file.name)
    out.writeText(file.text, Charsets.UTF_8)
    val uri = FileProvider.getUriForFile(context, "${context.packageName}.cards", out)
    val send = Intent(Intent.ACTION_SEND)
        .setType(file.mime)
        .putExtra(Intent.EXTRA_STREAM, uri)
        .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
    send.clipData = ClipData.newRawUri(file.name, uri)
    context.startActivity(
        Intent.createChooser(send, null)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_GRANT_READ_URI_PERMISSION),
    )
    ""
} catch (e: ActivityNotFoundException) {
    VisualChat.NOT_SAVED
} catch (e: Exception) {
    VisualChat.NOT_SAVED
}

/** The file in the phone's Downloads, under `Downloads/Atlas` (minSdk 33). */
private fun saveCard(context: Context, file: VisualChat.Exported): String {
    val resolver = context.contentResolver
    var uri: Uri? = null
    var saved = false
    try {
        val values = ContentValues().apply {
            put(MediaStore.MediaColumns.DISPLAY_NAME, file.name)
            put(MediaStore.MediaColumns.MIME_TYPE, file.mime)
            put(MediaStore.MediaColumns.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS + "/Atlas")
            put(MediaStore.MediaColumns.IS_PENDING, 1)
        }
        val inserted = resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values)
            ?: return VisualChat.NOT_SAVED
        uri = inserted
        val stream = resolver.openOutputStream(inserted) ?: return VisualChat.NOT_SAVED
        stream.use { it.write(file.text.toByteArray(Charsets.UTF_8)) }
        resolver.update(inserted, ContentValues().apply { put(MediaStore.MediaColumns.IS_PENDING, 0) }, null, null)
        saved = true
        return "Saved to Downloads/Atlas: ${file.name}"
    } catch (e: Exception) {
        return VisualChat.NOT_SAVED
    } finally {
        // Nothing half-written is left behind.
        if (!saved) uri?.let { runCatching { resolver.delete(it, null, null) } }
    }
}
