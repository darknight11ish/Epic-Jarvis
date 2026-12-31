package com.jarvis.client.ui.screens

import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.collectIsDraggedAsState
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.AttachFile
import com.jarvis.client.net.NoteCapture
import com.jarvis.client.net.ReaderText
import com.jarvis.client.ui.BackButton
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.theme.LocalAccent
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

private val READER_SPEEDS = listOf(0.75f, 1f, 1.25f, 1.5f)

private const val SCREEN_WHAT =
    "Atlas can read aloud, in your PC's voice, the words it reads off this phone's screen when you " +
        "ask it to look. It never reads password boxes, password managers, banks, payment or PIN pages, " +
        "or anything the screen features already leave alone, and never while the phone is locked. The " +
        "words are kept in memory only and are dropped when you leave the Reader."

/**
 * The Reader: its own copy of a text, read aloud with the sentence marked. "Interactive" adds
 * a note or a question on the current sentence; both go through the routes chat already uses.
 */
@Composable
internal fun ReaderScreen(
    canAct: Boolean,
    onBack: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val reader = JarvisRuntime.reader
    val state by reader.state.collectAsState()
    val interactive by reader.interactive.collectAsState()
    val screenAllowed by reader.screenAllowed.collectAsState()
    val offer by reader.offer.collectAsState()
    var confirmScreen by remember { mutableStateOf(false) }

    // Leaving by any road: screen words are dropped, anything else waits, paused.
    DisposableEffect(Unit) { onDispose { reader.leave() } }
    BackHandler { onBack() }

    if (confirmScreen) {
        AlertDialog(
            onDismissRequest = { confirmScreen = false },
            title = { Text("Let the Reader read your screen aloud?") },
            text = { Text(SCREEN_WHAT) },
            confirmButton = {
                TextButton(onClick = {
                    confirmScreen = false
                    reader.setScreenAllowed(true)
                }) { Text("Turn it on") }
            },
            dismissButton = { TextButton(onClick = { confirmScreen = false }) { Text("Not now") } },
        )
    }

    Column(modifier.padding(horizontal = 16.dp)) {
        BackButton(onBack)
        if (state.said.isNotEmpty()) {
            Text(state.said, style = MaterialTheme.typography.bodySmall, color = LocalChrome.current.warnInk)
        }
        if (state.pieces.isEmpty()) {
            ReaderStart(
                screenAllowed = screenAllowed,
                offeredApp = offer?.app,
                onScreen = { on -> if (on) confirmScreen = true else reader.setScreenAllowed(false) },
                modifier = Modifier.weight(1f),
            )
        } else {
            ReaderPlay(canAct, interactive, Modifier.weight(1f))
        }
    }
}

/** Nothing to read yet: paste, type or open a file. */
@Composable
private fun ReaderStart(
    screenAllowed: Boolean,
    offeredApp: String?,
    onScreen: (Boolean) -> Unit,
    modifier: Modifier = Modifier,
) {
    val reader = JarvisRuntime.reader
    val chrome = LocalChrome.current
    val context = LocalContext.current
    val clipboard = LocalClipboardManager.current
    val scope = rememberCoroutineScope()
    var draft by rememberSaveable { mutableStateOf("") }
    val open = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri == null) return@rememberLauncherForActivityResult
        scope.launch {
            val text = withContext(Dispatchers.IO) {
                runCatching {
                    context.contentResolver.openInputStream(uri)?.use { input ->
                        val max = ReaderText.MAX_CHARS * 4 + 1
                        val buffer = java.io.ByteArrayOutputStream()
                        val chunk = ByteArray(64 * 1024)
                        while (buffer.size() < max) {
                            val n = input.read(chunk)
                            if (n < 0) break
                            buffer.write(chunk, 0, n)
                        }
                        buffer.toByteArray().toString(Charsets.UTF_8)
                    }
                }.getOrNull()
            }
            if (text == null) reader.tell("That file could not be read.") else reader.load(text)
        }
    }
    Column(modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text("Reader", style = MaterialTheme.typography.titleMedium)
        Text(
            "Paste or type something, or open a text file. Atlas reads it in your PC's voice.",
            style = MaterialTheme.typography.bodyMedium,
            color = chrome.textMid,
        )
        BasicTextField(
            value = draft,
            onValueChange = { draft = it },
            textStyle = MaterialTheme.typography.bodyLarge.copy(color = chrome.textHi),
            cursorBrush = SolidColor(LocalAccent.current),
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(min = 140.dp, max = 300.dp)
                .background(chrome.surface1)
                .padding(10.dp)
                .semantics { contentDescription = "Text to read" },
        )
        Primary("Read this", enabled = draft.isNotBlank(), modifier = Modifier.fillMaxWidth()) {
            reader.load(draft)
            draft = ""
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Secondary("Paste") { clipboard.getText()?.text?.let { draft = it } }
            Secondary("Open a file") { open.launch(arrayOf("text/*")) }
        }
        if (screenAllowed && offeredApp != null) {
            Secondary("Read what Atlas just saw in $offeredApp") { reader.readOffered() }
        }
        Gap(8)
        SwitchRow(
            title = "Let the Reader read my screen aloud",
            detail = "Off unless you turn it on. It reads only what the screen features already allow.",
            checked = screenAllowed,
            onChange = onScreen,
        )
    }
}

/** The text with the current sentence marked, the controls, and the interactive actions. */
@Composable
private fun ReaderPlay(canAct: Boolean, interactive: Boolean, modifier: Modifier = Modifier) {
    val reader = JarvisRuntime.reader
    val state by reader.state.collectAsState()
    val chrome = LocalChrome.current
    val accent = LocalAccent.current
    val list = rememberLazyListState()
    val dragged by list.interactionSource.collectIsDraggedAsState()
    var following by remember(state.text) { mutableStateOf(true) }
    var noting by rememberSaveable(state.text) { mutableStateOf(false) }
    var asking by rememberSaveable(state.text) { mutableStateOf(false) }

    LaunchedEffect(dragged) { if (dragged) following = false }
    LaunchedEffect(state.index, following) {
        if (following) list.animateScrollToItem(state.index, -120)
    }

    Column(modifier) {
        SwitchRow(
            title = "Interactive",
            detail = "Adds \"Note this\" and \"Ask about this\" for the current sentence.",
            checked = interactive,
            onChange = { on ->
                reader.setInteractive(on)
                if (!on) {
                    noting = false
                    asking = false
                }
            },
        )
        LazyColumn(Modifier.weight(1f).fillMaxWidth(), state = list) {
            itemsIndexed(state.pieces) { i, piece ->
                if (piece.newParagraph && i > 0) Spacer(Modifier.height(10.dp))
                val now = i == state.index
                Text(
                    piece.text,
                    style = MaterialTheme.typography.bodyLarge,
                    color = if (now) chrome.textHi else chrome.textMid,
                    modifier = Modifier
                        .fillMaxWidth()
                        .background(if (now) accent.copy(alpha = 0.22f) else androidx.compose.ui.graphics.Color.Transparent)
                        .clickable {
                            following = true
                            reader.jumpTo(i, true)
                        }
                        .padding(horizontal = 6.dp, vertical = 3.dp),
                )
            }
        }
        if (!following) {
            Row {
                Quiet("Back to the voice") { following = true }
                Quiet("Read from here") {
                    following = true
                    reader.jumpTo(list.firstVisibleItemIndex, true)
                }
            }
        }
        if (interactive && !noting && !asking) {
            Row {
                Quiet("Note this") {
                    reader.pause()
                    noting = true
                }
                Quiet("Ask about this", enabled = canAct) {
                    reader.pause()
                    asking = true
                }
            }
        }
        if (noting) NotePlate(canAct, onDone = { noting = false })
        if (asking) AskPlate(canAct, onDone = { asking = false })
        Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            Quiet("Back") {
                following = true
                reader.back()
            }
            if (state.playing) {
                Primary("Pause") { reader.pause() }
            } else {
                Primary(if (state.preparing) "Getting ready" else "Play", enabled = canAct) {
                    following = true
                    reader.play()
                }
            }
            Quiet("Next") {
                following = true
                reader.next()
            }
            Quiet("Stop") { reader.stop() }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            READER_SPEEDS.forEach { s ->
                Quiet(
                    if (s == state.speed) "[${readerSpeedLabel(s)}]" else readerSpeedLabel(s),
                    color = if (s == state.speed) accent else null,
                ) { reader.setSpeed(s) }
            }
            Quiet("New text") { reader.clear() }
        }
    }
}

private fun readerSpeedLabel(speed: Float): String = if (speed == speed.toInt().toFloat()) "${speed.toInt()}x" else "${speed}x"

/** The owner's own words, filed with the sentence through the note routes chat uses. */
@Composable
private fun NotePlate(canAct: Boolean, onDone: () -> Unit) {
    val reader = JarvisRuntime.reader
    val state by reader.state.collectAsState()
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    val notice by JarvisRuntime.notice.collectAsState()
    var words by rememberSaveable { mutableStateOf("") }
    var targets by remember { mutableStateOf<NoteCapture.Targets?>(null) }
    var busy by remember { mutableStateOf(false) }
    val sentence = state.pieces.getOrNull(state.index)?.text.orEmpty()
    LaunchedEffect(Unit) { targets = JarvisRuntime.noteTargets() }
    Plate {
        Text("Note this sentence", style = MaterialTheme.typography.titleSmall)
        Text(sentence, style = MaterialTheme.typography.bodySmall, color = chrome.textMid, maxLines = 3)
        BasicTextField(
            value = words,
            onValueChange = { words = it },
            textStyle = MaterialTheme.typography.bodyMedium.copy(color = chrome.textHi),
            cursorBrush = SolidColor(LocalAccent.current),
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(min = 48.dp)
                .padding(vertical = 6.dp)
                .semantics { contentDescription = "Your own words (optional)" },
        )
        val known = targets as? NoteCapture.Targets.Known
        val none = targets?.let { NoteCapture.noTargetsLine(it) }
        if (targets == null) Text("Asking your PC which note apps are set up", style = MaterialTheme.typography.labelSmall)
        if (known?.names.isNullOrEmpty() && none != null) Text(none, style = MaterialTheme.typography.labelSmall, color = chrome.warnInk)
        Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            known?.names?.forEach { target ->
                Quiet("Save to ${NoteCapture.name(target)}", enabled = canAct && !busy) {
                    busy = true
                    scope.launch {
                        val resume = state.index
                        val done = JarvisRuntime.fileNote(target, ReaderText.noteText(sentence, words))
                        busy = false
                        if (done is ApiResult.Ok) {
                            onDone()
                            reader.jumpTo(resume, true)
                        }
                    }
                }
            }
            Quiet("Cancel", onClick = onDone)
        }
        if (notice.orEmpty().isNotEmpty()) Text(notice.orEmpty(), style = MaterialTheme.typography.labelSmall)
    }
}

/** A typed question about the passage, sent as an ordinary chat turn with the passage attached. */
@Composable
private fun AskPlate(canAct: Boolean, onDone: () -> Unit) {
    val reader = JarvisRuntime.reader
    val state by reader.state.collectAsState()
    val chrome = LocalChrome.current
    val chat = JarvisRuntime.chat
    val asked by chat.question.collectAsState()
    val reply by chat.reply.collectAsState()
    val streaming by chat.streaming.collectAsState()
    var question by rememberSaveable { mutableStateOf("") }
    var sent by rememberSaveable { mutableStateOf<String?>(null) }
    Plate {
        Text("Ask about this", style = MaterialTheme.typography.titleSmall)
        val mine = sent
        if (mine == null) {
            BasicTextField(
                value = question,
                onValueChange = { question = it },
                textStyle = MaterialTheme.typography.bodyMedium.copy(color = chrome.textHi),
                cursorBrush = SolidColor(LocalAccent.current),
                modifier = Modifier
                    .fillMaxWidth()
                    .heightIn(min = 48.dp)
                    .padding(vertical = 6.dp)
                    .semantics { contentDescription = "Your question" },
            )
            Text(
                "The sentence and a few around it go to your PC with your question.",
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textLo,
            )
            Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                Quiet("Ask", enabled = canAct && question.isNotBlank() && !streaming) {
                    val passage = ReaderText.passage(state.pieces, state.index)
                    val file = AttachFile.picked(passage.toByteArray(Charsets.UTF_8), "reading.txt", "text/plain")
                    if (file is AttachFile.Picked.Ok) {
                        sent = question.trim()
                        JarvisRuntime.askAboutReading(question.trim(), file.file)
                    } else if (file is AttachFile.Picked.Refused) {
                        reader.tell(file.why)
                    }
                }
                Quiet("Cancel", onClick = onDone)
            }
        } else {
            Text(mine, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            val answer = if (asked == mine) reply else ""
            Text(
                answer.ifEmpty { if (streaming) "Thinking" else "The answer is in your chat." },
                style = MaterialTheme.typography.bodyMedium,
                modifier = Modifier.heightIn(max = 180.dp).verticalScroll(rememberScrollState()),
            )
            Row {
                Quiet("Carry on reading") {
                    onDone()
                    reader.jumpTo(state.index, true)
                }
                Quiet("Close", onClick = onDone)
            }
        }
    }
}
