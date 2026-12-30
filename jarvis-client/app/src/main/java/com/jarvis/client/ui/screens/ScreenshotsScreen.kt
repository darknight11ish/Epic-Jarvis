package com.jarvis.client.ui.screens

import com.jarvis.client.ui.theme.liquidField
import com.jarvis.client.ui.theme.LocalLiquid
import android.Manifest
import android.app.Activity
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.os.Build
import android.provider.CalendarContract
import android.provider.MediaStore
import android.util.Size
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.IntentSenderRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.jarvis.client.screenshots.Kind
import com.jarvis.client.screenshots.ScreenshotAsks
import com.jarvis.client.screenshots.ScreenshotBook
import com.jarvis.client.screenshots.ScreenshotDates
import com.jarvis.client.screenshots.ScreenshotReader
import com.jarvis.client.screenshots.ScreenshotStore
import com.jarvis.client.screenshots.ScreenshotWorker
import com.jarvis.client.screenshots.ScreenshotWords
import com.jarvis.client.screenshots.Shot
import com.jarvis.client.screenshots.Since
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.TextInput
import com.jarvis.client.ui.parts.Toggle
import com.jarvis.client.ui.parts.pressable
import com.jarvis.client.ui.theme.LocalAccent
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.text.DateFormat
import java.time.LocalDate
import java.util.Date

/**
 * "Screenshots on this phone" (2026-12-27): search, sort by kind and date,
 * collections, notes and a date offered to the calendar, all from words read
 * on this phone (screenshots/). Works with no PC.
 */
@Composable
fun ScreenshotsScreen(
    onBack: () -> Unit,
    modifier: Modifier = Modifier,
    privateHidden: Boolean = false,
    onShowPrivate: () -> Unit = {},
    showPrivateBusy: Boolean = false,
) {
    val context = LocalContext.current
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    val version by ScreenshotStore.version.collectAsState()

    var access by remember { mutableStateOf(ScreenshotReader.access(context)) }
    val on = remember(version) { ScreenshotStore.isOn(context) }
    val shots by produceState(emptyList<Shot>(), version) {
        value = withContext(Dispatchers.IO) { ScreenshotStore.load(context) }
    }
    var progress by remember { mutableStateOf<String?>(null) }
    var reading by remember { mutableStateOf<Job?>(null) }
    var query by rememberSaveable { mutableStateOf("") }
    var since by rememberSaveable { mutableStateOf(Since.ALL) }
    var kind by rememberSaveable { mutableStateOf<Kind?>(null) }
    var collection by rememberSaveable { mutableStateOf<String?>(null) }
    var open by rememberSaveable { mutableStateOf<Long?>(null) }
    var confirm by rememberSaveable { mutableStateOf<String?>(null) }

    fun read() {
        if (reading?.isActive == true) return
        reading = scope.launch {
            val n = ScreenshotReader.readNew(context) { p ->
                progress = ScreenshotWords.reading(p.done, p.total)
            }
            progress = ScreenshotWords.readDone(n)
        }
    }

    val permissions = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
        access = ScreenshotReader.access(context)
        if (access != ScreenshotReader.Access.NONE) {
            ScreenshotStore.setOn(context, true)
            ScreenshotWorker.sync(context)
            read()
        }
    }

    fun ask() {
        val wanted = if (Build.VERSION.SDK_INT >= 34) {
            arrayOf(Manifest.permission.READ_MEDIA_IMAGES, "android.permission.READ_MEDIA_VISUAL_USER_SELECTED")
        } else {
            arrayOf(Manifest.permission.READ_MEDIA_IMAGES)
        }
        permissions.launch(wanted)
    }

    val asked by ScreenshotAsks.pending.collectAsState()
    LaunchedEffect(asked) {
        val a = asked ?: return@LaunchedEffect
        query = a.query
        kind = a.kind
        since = Since.ALL
        collection = null
        open = null
        // Forgetting is asked for, then confirmed with a tap here.
        if (a.forget) confirm = "forget"
        ScreenshotAsks.taken()
    }
    LaunchedEffect(on, access) { if (on && access != ScreenshotReader.Access.NONE) read() }

    val opened = open?.let { id -> shots.firstOrNull { it.id == id } }
    if (opened != null && !privateHidden) {
        BackHandler { open = null }
        ScreenshotDetail(opened, shots, onBack = { open = null }, modifier = modifier)
        return
    }

    Column(modifier.fillMaxSize().background(chrome.surface0).liquidField(LocalLiquid.current, LocalAccent.current, chrome.cloudInk)) {
        TopBar(
            ScreenshotWords.TITLE,
            onBack,
            subtitle = if (on) ScreenshotWords.count(shots.size) else null,
        )

        if (privateHidden) {
            HiddenSection(ScreenshotWords.TITLE, busy = showPrivateBusy, onShow = onShowPrivate)
            return@Column
        }

        if (!on || access == ScreenshotReader.Access.NONE) {
            Column(Modifier.padding(16.dp)) {
                Plate {
                    Text(ScreenshotWords.LEAD, style = MaterialTheme.typography.bodyMedium, color = chrome.textMid)
                    Gap(10)
                    Text(ScreenshotWords.ALLOW_ALL, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
                    Gap(10)
                    Primary(if (on) ScreenshotWords.ALLOW else ScreenshotWords.TURN_ON, Modifier.fillMaxWidth()) { ask() }
                }
            }
            return@Column
        }

        val found = remember(shots, query, since, kind, collection) {
            ScreenshotBook.search(shots, query, kind, collection, since)
        }
        val names = remember(shots) { ScreenshotBook.collections(shots) }

        LazyColumn(
            Modifier.weight(1f).fillMaxWidth(),
            contentPadding = PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            item(key = "search") {
                Column {
                    TextInput(query, { query = it }, placeholder = ScreenshotWords.SEARCH)
                    Gap(8)
                    Chips(Since.entries.map { it.label to (it == since) }) { i -> since = Since.entries[i] }
                    Chips(Kind.entries.map { it.label to (it == kind) }) { i ->
                        kind = Kind.entries[i].takeIf { it != kind }
                    }
                    if (names.isNotEmpty()) {
                        Chips(names.map { "${it.first} (${it.second})" to (it.first == collection) }) { i ->
                            collection = names[i].first.takeIf { it != collection }
                        }
                    }
                    if (access == ScreenshotReader.Access.SOME) {
                        Text(ScreenshotWords.SOME_ONLY, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                        Quiet(ScreenshotWords.ALLOW) { ask() }
                    }
                    progress?.let {
                        Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                    }
                }
            }
            if (found.isEmpty()) {
                item(key = "none") {
                    Text(
                        if (shots.isEmpty()) ScreenshotWords.NONE_YET else ScreenshotWords.NO_MATCH,
                        style = MaterialTheme.typography.bodyMedium,
                        color = chrome.textMid,
                    )
                }
            }
            items(found, key = { it.id }) { shot -> ShotRow(shot, query) { open = shot.id } }
            item(key = "switches") {
                Plate {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(
                            ScreenshotWords.WHILE_CHARGING,
                            Modifier.weight(1f),
                            style = MaterialTheme.typography.bodyMedium,
                            color = chrome.textHi,
                        )
                        val charging = remember(version) { ScreenshotStore.readWhileCharging(context) }
                        Toggle(charging, { v ->
                            ScreenshotStore.setReadWhileCharging(context, v)
                            ScreenshotWorker.sync(context)
                        })
                    }
                    Quiet(ScreenshotWords.READ_NOW) { read() }
                    when (confirm) {
                        "forget" -> Confirm(ScreenshotWords.FORGET_ASK, ScreenshotWords.FORGET, { confirm = null }) {
                            reading?.cancel()
                            // Off too, or the next look would read them all again.
                            ScreenshotStore.forgetAll(context)
                            ScreenshotWorker.sync(context)
                            confirm = null
                        }
                        "off" -> Confirm(ScreenshotWords.OFF_ASK, ScreenshotWords.TURN_OFF, { confirm = null }) {
                            reading?.cancel()
                            ScreenshotStore.setOn(context, false)
                            ScreenshotWorker.sync(context)
                            confirm = null
                        }
                        else -> Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Quiet(ScreenshotWords.FORGET) { confirm = "forget" }
                            Quiet(ScreenshotWords.TURN_OFF) { confirm = "off" }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun Chips(chips: List<Pair<String, Boolean>>, onPick: (Int) -> Unit) {
    val chrome = LocalChrome.current
    val accent = LocalAccent.current
    Row(Modifier.horizontalScroll(rememberScrollState())) {
        chips.forEachIndexed { i, (label, picked) ->
            Quiet(label, color = if (picked) accent else chrome.textMid) { onPick(i) }
        }
    }
}

@Composable
private fun Confirm(question: String, yes: String, onNo: () -> Unit, onYes: () -> Unit) {
    Text(question, style = MaterialTheme.typography.bodySmall, color = LocalChrome.current.textMid)
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Secondary(yes, Modifier.weight(1f), onClick = onYes)
        Secondary(ScreenshotWords.KEEP, Modifier.weight(1f), onClick = onNo)
    }
}

@Composable
private fun ShotRow(shot: Shot, query: String, onOpen: () -> Unit) {
    val chrome = LocalChrome.current
    val context = LocalContext.current
    Plate(Modifier.pressable(onClick = onOpen)) {
        Row {
            if (!shot.pictureGone) {
                val thumb by produceState<Bitmap?>(null, shot.id) {
                    value = withContext(Dispatchers.IO) { thumbnail(context, shot.id) }
                }
                val picture = thumb
                if (picture != null) {
                    Image(
                        picture.asImageBitmap(),
                        contentDescription = null,
                        modifier = Modifier.size(width = 48.dp, height = 72.dp),
                        contentScale = ContentScale.Crop,
                    )
                } else {
                    Spacer(Modifier.size(width = 48.dp, height = 72.dp))
                }
                Spacer(Modifier.width(10.dp))
            }
            Column(Modifier.weight(1f)) {
                Text(
                    ScreenshotBook.title(shot),
                    style = MaterialTheme.typography.bodyMedium,
                    color = chrome.textHi,
                    maxLines = 2,
                )
                Text(
                    day(shot.takenAt) + if (shot.pictureGone) " · ${ScreenshotWords.PICTURE_DELETED}" else "",
                    style = MaterialTheme.typography.labelSmall,
                    color = chrome.textLo,
                )
                val line = ScreenshotBook.bestLine(shot.words, query)
                if (line.isNotEmpty()) {
                    Text(line, style = MaterialTheme.typography.bodySmall, color = chrome.textMid, maxLines = 2)
                }
            }
        }
    }
}

@Composable
private fun ScreenshotDetail(shot: Shot, all: List<Shot>, onBack: () -> Unit, modifier: Modifier) {
    val context = LocalContext.current
    val chrome = LocalChrome.current
    var note by rememberSaveable(shot.id) { mutableStateOf(shot.note) }
    var newName by rememberSaveable(shot.id) { mutableStateOf("") }
    val delete = rememberLauncherForActivityResult(ActivityResultContracts.StartIntentSenderForResult()) { r ->
        if (r.resultCode == Activity.RESULT_OK) {
            ScreenshotStore.update(context, shot.id) { it.copy(pictureGone = true) }
        }
    }
    val picture by produceState<Bitmap?>(null, shot.id, shot.pictureGone) {
        value = if (shot.pictureGone) {
            null
        } else {
            withContext(Dispatchers.IO) { runCatching { ScreenshotReader.load(context, shot.id, 1600) }.getOrNull() }
        }
    }
    val date = remember(shot.words) { ScreenshotDates.find(shot.words, LocalDate.now()) }

    fun addTo(name: String) {
        val clean = ScreenshotBook.cleanCollection(name)
        if (clean.isNotEmpty() && clean !in shot.collections) {
            ScreenshotStore.update(context, shot.id) { it.copy(collections = it.collections + clean) }
        }
        newName = ""
    }

    Column(modifier.fillMaxSize().background(chrome.surface0).liquidField(LocalLiquid.current, LocalAccent.current, chrome.cloudInk)) {
        TopBar(day(shot.takenAt), onBack)
        LazyColumn(
            Modifier.weight(1f).fillMaxWidth(),
            contentPadding = PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            item(key = "picture") {
                val p = picture
                if (p != null) {
                    Image(
                        p.asImageBitmap(),
                        contentDescription = ScreenshotBook.title(shot),
                        modifier = Modifier.fillMaxWidth().heightIn(max = 420.dp),
                        contentScale = ContentScale.Fit,
                    )
                }
            }
            if (!shot.pictureGone) {
                item(key = "actions") {
                    Plate {
                        Quiet(ScreenshotWords.OPEN) { openPicture(context, shot.id) }
                        date?.let { (d, t) ->
                            Quiet(ScreenshotWords.calendar(d, t)) {
                                addToCalendar(context, ScreenshotBook.title(shot), ScreenshotDates.millis(d, t))
                            }
                            Text(ScreenshotWords.CALENDAR_SYNC, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                        }
                        Quiet(ScreenshotWords.DELETE_PICTURE) {
                            runCatching {
                                val request = MediaStore.createDeleteRequest(
                                    context.contentResolver,
                                    listOf(ScreenshotReader.uri(shot.id)),
                                )
                                delete.launch(IntentSenderRequest.Builder(request.intentSender).build())
                            }
                        }
                    }
                }
            }
            item(key = "collections") {
                Plate {
                    if (shot.collections.isNotEmpty()) {
                        Chips(shot.collections.map { "$it  ✕" to true }) { i ->
                            val gone = shot.collections[i]
                            ScreenshotStore.update(context, shot.id) { it.copy(collections = it.collections - gone) }
                        }
                    }
                    val others = ScreenshotBook.collections(all).map { it.first }.filter { it !in shot.collections }
                    if (others.isNotEmpty()) Chips(others.map { "+ $it" to false }) { i -> addTo(others[i]) }
                    TextInput(newName, { newName = it }, placeholder = ScreenshotWords.NEW_COLLECTION)
                    Quiet(ScreenshotWords.ADD, enabled = newName.isNotBlank()) { addTo(newName) }
                }
            }
            item(key = "note") {
                Plate {
                    TextInput(
                        note,
                        { note = it.take(ScreenshotBook.MAX_NOTE) },
                        placeholder = ScreenshotWords.NOTE,
                        singleLine = false,
                    )
                    Quiet(ScreenshotWords.SAVE_NOTE, enabled = note != shot.note) {
                        ScreenshotStore.update(context, shot.id) { it.copy(note = note) }
                    }
                }
            }
            item(key = "words") {
                Plate {
                    if (shot.words.isBlank()) {
                        Text(ScreenshotWords.NO_WORDS, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                    } else {
                        SelectionContainer {
                            Text(shot.words, style = MaterialTheme.typography.bodySmall, color = chrome.textHi)
                        }
                        Gap(6)
                        Text(ScreenshotWords.CAN_BE_WRONG, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                    }
                }
            }
        }
    }
}

private fun day(millis: Long): String = DateFormat.getDateInstance(DateFormat.MEDIUM).format(Date(millis))

private fun thumbnail(context: Context, id: Long): Bitmap? =
    runCatching { context.contentResolver.loadThumbnail(ScreenshotReader.uri(id), Size(144, 216), null) }.getOrNull()

private fun openPicture(context: Context, id: Long) {
    runCatching {
        context.startActivity(
            Intent(Intent.ACTION_VIEW)
                .setDataAndType(ScreenshotReader.uri(id), "image/*")
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK),
        )
    }
}

/** Opens the calendar app's own "new event" screen; the owner taps Save there, or not. */
private fun addToCalendar(context: Context, title: String, millis: Long) {
    runCatching {
        context.startActivity(
            Intent(Intent.ACTION_INSERT, CalendarContract.Events.CONTENT_URI)
                .putExtra(CalendarContract.Events.TITLE, title)
                .putExtra(CalendarContract.EXTRA_EVENT_BEGIN_TIME, millis)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
        )
    }
}
