package com.jarvis.client.ui.screens

import android.graphics.Paint
import android.graphics.Typeface
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.drawIntoCanvas
import androidx.compose.ui.graphics.nativeCanvas
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import com.jarvis.client.net.StoryDesk
import com.jarvis.client.story.StoryController
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch
import kotlinx.serialization.json.put

/**
 * "See it as a book": the pages turned one at a time, drawn from the same lines the PC writes
 * into its PDF. Looking changes nothing. "Save as PDF" has the PC write one new file beside the
 * person's pages, then offers to keep a copy on this phone. Nothing is sent anywhere else.
 */
@Composable
internal fun StoryBookScreen(
    story: StoryController,
    desk: StoryDesk.Desk,
    p: StoryDesk.Person,
    family: Boolean,
    onClose: () -> Unit,
) {
    val scope = rememberCoroutineScope()
    val context = LocalContext.current
    val chrome = LocalChrome.current
    var book by remember(p.id) { mutableStateOf<StoryDesk.Book?>(null) }
    var page by rememberSaveable(p.id) { mutableIntStateOf(0) }
    var looks by remember(p.id) { mutableIntStateOf(0) }
    var saving by remember { mutableStateOf(false) }
    // Kept across the phone's file picker, which can rebuild this screen.
    var made by rememberSaveable(p.id) { mutableStateOf("") }
    LaunchedEffect(p.id, looks) { book = story.book(p.id) }
    val keep = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/pdf")) { uri ->
        val file = made
        if (uri != null && file.isNotEmpty()) {
            scope.launch {
                runCatching { context.contentResolver.openOutputStream(uri) }.getOrNull()
                    ?.use { story.copyPdf(p.id, file, it) }
            }
        }
    }
    Column(
        Modifier.verticalScroll(rememberScrollState()).padding(horizontal = 16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Quiet("Back to Finish", onClick = onClose)
        Text("See it as a book", style = MaterialTheme.typography.titleLarge)
        StoryMessage(story)
        val b = book
        if (b == null) {
            Quiet("Look again") { looks++ }
            return@Column
        }
        Text(b.said, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        StoryChips(desk.printSizes, b.size) { size ->
            scope.launch {
                story.publishSet(p.id) { put("size", size) }
                page = 0
                looks++
            }
        }
        // The warnings name people, so they stay off the screen while family is here.
        if (!family) b.warnings.forEach { Text(it, style = MaterialTheme.typography.bodyMedium, color = chrome.warnInk) }
        val last = b.pages.size - 1
        val at = page.coerceIn(0, last)
        BookPage(b, at, onTurn = { page = (at + it).coerceIn(0, last) })
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Secondary("Back a page", enabled = at > 0) { page = at - 1 }
            Text(
                if (at == 0) "Cover" else "Page $at of $last",
                style = MaterialTheme.typography.labelMedium,
                modifier = Modifier.weight(1f).padding(horizontal = 8.dp),
            )
            Secondary("Turn", enabled = at < last) { page = at + 1 }
        }
        Primary("Save as PDF", Modifier.fillMaxWidth(), busy = saving) {
            saving = true
            scope.launch {
                val file = story.savePdf(p.id)
                saving = false
                if (file != null) {
                    made = file
                    // Cancelling the picker still leaves the PDF on the PC.
                    keep.launch(file)
                }
            }
        }
        Gap(24)
    }
}

/** One page, black on white whatever the theme: it shows what will be printed. */
@Composable
private fun BookPage(book: StoryDesk.Book, at: Int, onTurn: (Int) -> Unit) {
    val lines = book.pages[at]
    val spoken = lines.joinToString(" ") { line -> line.runs.joinToString(" ") { it.text } }
    val family = if (book.font == "Courier") Typeface.MONOSPACE else Typeface.SERIF
    val paint = remember { Paint(Paint.ANTI_ALIAS_FLAG or Paint.SUBPIXEL_TEXT_FLAG or Paint.LINEAR_TEXT_FLAG) }
    val turn by rememberUpdatedState(onTurn)
    Canvas(
        Modifier
            .fillMaxWidth()
            .aspectRatio(book.width / book.height)
            .pointerInput(Unit) {
                var moved = 0f
                detectHorizontalDragGestures(
                    onDragStart = { moved = 0f },
                    onDragEnd = { if (moved < -80f) turn(1) else if (moved > 80f) turn(-1) },
                ) { _, by -> moved += by }
            }
            .semantics { contentDescription = spoken.ifEmpty { "A blank page" } },
    ) {
        val scale = size.width / book.width
        drawRect(Color.White)
        drawIntoCanvas { canvas ->
            paint.color = android.graphics.Color.BLACK
            lines.forEach { line ->
                paint.textSize = line.size * scale
                line.runs.forEach { run ->
                    // Style 0 to 3 is the same numbering as Typeface's own.
                    paint.typeface = Typeface.create(family, run.style)
                    paint.textScaleX = 1f
                    val wide = paint.measureText(run.text)
                    // Held to the width the PC measured, so lines end where the PDF's do.
                    if (wide > 0f) paint.textScaleX = run.width * scale / wide
                    canvas.nativeCanvas.drawText(run.text, run.x * scale, line.y * scale, paint)
                }
            }
        }
    }
}
