package com.jarvis.client.ui.screens

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import com.jarvis.client.ui.parts.Meter
import com.jarvis.client.ui.theme.LocalAccent
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.jarvis.client.net.StoryDesk
import com.jarvis.client.story.StoryController
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

private val SPEEDS = listOf(0.8f, 1f, 1.25f, 1.5f)

/** The recordings, then one of them with its transcript and a player that stays at the bottom. */
@Composable
internal fun StoryListenTab(story: StoryController, p: StoryDesk.Person, family: Boolean) {
    var rec by rememberSaveable(p.id) { mutableStateOf("") }
    val row = p.recordings.firstOrNull { it.id == rec }
    if (row == null) {
        RecordingList(story, p) { rec = it }
    } else {
        // Read it again whenever it is opened or its transcript arrives.
        LaunchedEffect(row.id, row.transcript) { story.openRecording(p.id, row.id) }
        val close = {
            story.closeRecording()
            rec = ""
        }
        BackHandler(onBack = close)
        OneRecording(story, p, row, family, close)
    }
}

@Composable
private fun RecordingList(story: StoryController, p: StoryDesk.Person, onOpen: (String) -> Unit) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    Column(
        Modifier.verticalScroll(rememberScrollState()).padding(horizontal = 16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        if (p.card.waiting || p.card.said.isNotEmpty()) {
            Text(p.card.said, style = MaterialTheme.typography.bodyMedium, color = chrome.warnInk)
        }
        if (p.recordings.isEmpty()) {
            Text("No recordings yet. Make one on Talk.", style = MaterialTheme.typography.bodyMedium)
        }
        p.recordings.forEach { r ->
            Plate {
                Text(r.title, style = MaterialTheme.typography.titleSmall)
                val state = when (r.transcript) {
                    "ready" -> "written out"
                    "waiting" -> "waiting for your yes"
                    "working" -> "being written out"
                    "failed" -> "could not be written out. " + r.transcriptSaid
                    else -> "not written out yet"
                }
                Text(
                    "${r.added} - ${storyClock(r.seconds)} long - $state",
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textMid,
                )
                Row {
                    Quiet("Open") { onOpen(r.id) }
                    if (r.transcript == "none" || r.transcript == "failed") {
                        Quiet("Write it out") { scope.launch { story.make(p.id, "transcribe", r.id) } }
                    }
                }
            }
        }
        p.aside.forEach { a ->
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    "Put aside: ${a.title}",
                    style = MaterialTheme.typography.bodySmall,
                    modifier = Modifier.weight(1f),
                )
                Quiet("Put back") { scope.launch { story.setRecordingAside(p.id, a.id, back = true) } }
            }
        }
        Gap(24)
    }
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun OneRecording(
    story: StoryController,
    p: StoryDesk.Person,
    row: StoryDesk.RecordingRow,
    family: Boolean,
    onClose: () -> Unit,
) {
    val detail by story.detail.collectAsState()
    val playing by story.playing.collectAsState()
    val chrome = LocalChrome.current
    val accent = LocalAccent.current
    val scope = rememberCoroutineScope()
    var line by remember { mutableStateOf<StoryDesk.Line?>(null) }
    var withMe by rememberSaveable { mutableStateOf(false) }
    var renaming by remember { mutableStateOf(false) }
    val open = detail?.takeIf { it.row.id == row.id }
    val lines = open?.lines.orEmpty()
    val mine = playing.rec == row.id
    val here = if (mine) playing.positionS else 0.0
    val current = if (mine) lines.indexOfLast { it.at <= here + 0.3 } else -1
    val list = rememberLazyListState()
    LaunchedEffect(current) { if (current >= 0 && playing.playing) list.animateScrollToItem(maxOf(0, current - 2)) }

    Column(Modifier.padding(horizontal = 16.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Quiet("All recordings", onClick = onClose)
            Text(row.title, style = MaterialTheme.typography.titleSmall, modifier = Modifier.weight(1f))
            Quiet("Change") { renaming = true }
        }
        LazyColumn(Modifier.weight(1f).fillMaxWidth(), state = list) {
            if (lines.isEmpty()) {
                item {
                    Text(
                        "No transcript yet. You can still listen.",
                        style = MaterialTheme.typography.bodyMedium,
                        color = chrome.textMid,
                    )
                }
            }
            items(lines, key = { it.i }) { l ->
                val index = lines.indexOf(l)
                val until = lines.getOrNull(index + 1)?.at ?: (l.at + 15)
                val mark = open?.marks?.firstOrNull { it.at >= l.at && it.at < until }
                Column(
                    Modifier
                        .fillMaxWidth()
                        .heightIn(min = 48.dp)
                        .background(if (index == current) accent.copy(alpha = 0.14f) else chrome.surface0)
                        .combinedClickable(
                            onClickLabel = "Play from here",
                            onLongClickLabel = "Mark, keep out, fix or ask",
                            onLongClick = { line = l },
                        ) { story.play(p.id, row.id, l.at) }
                        .padding(vertical = 6.dp),
                ) {
                    Text(
                        "${storyClock(l.at)}  ${l.speaker}" +
                            (mark?.let { if (it.out) "  [kept out]" else "  [marked]" } ?: ""),
                        style = MaterialTheme.typography.labelSmall,
                        color = chrome.textLo,
                    )
                    Text(l.words, style = MaterialTheme.typography.bodyLarge)
                }
            }
            val marks = open?.marks.orEmpty()
            if (marks.isNotEmpty()) {
                item { Text("Marks", style = MaterialTheme.typography.titleSmall) }
                items(marks, key = { it.id }) { m ->
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(
                            "${storyClock(m.at)} ${if (m.out) "kept out" else "marked"} ${m.words}",
                            style = MaterialTheme.typography.bodySmall,
                            modifier = Modifier.weight(1f),
                        )
                        Quiet("Remove") { scope.launch { story.removeMark(p.id, m.id) } }
                    }
                }
            }
        }
        if (withMe) ListenWithMe(story, p.id, row.id, here) { withMe = false }
        // The player stays here, under the thumb.
        Plate {
            Meter(if (row.seconds > 0) (here / row.seconds).toFloat() else 0f)
            Text(
                "${storyClock(here)} of ${storyClock(row.seconds)}" + if (playing.loading) " - fetching" else "",
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textLo,
            )
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                Quiet("Back 10", enabled = mine) { story.seek(here - 10) }
                Quiet(if (mine && playing.playing) "Pause" else "Play") {
                    when {
                        mine && playing.playing -> story.pausePlaying()
                        mine -> story.resumePlaying()
                        else -> story.play(p.id, row.id)
                    }
                }
                Quiet("Forward 10", enabled = mine) { story.seek(here + 10) }
                Quiet(
                    "${playing.speed}x",
                    modifier = Modifier.semantics { contentDescription = "Speed ${playing.speed}. Press to change" },
                ) {
                    story.setSpeed(SPEEDS[(SPEEDS.indexOf(playing.speed) + 1) % SPEEDS.size])
                }
            }
        }
        if (!withMe) Secondary("Listen with me", Modifier.fillMaxWidth()) { withMe = true }
        Gap(6)
    }

    line?.let { l -> LineSheet(story, p, row.id, l, family) { line = null } }
    if (renaming) {
        var title by rememberSaveable { mutableStateOf(row.title) }
        var about by rememberSaveable { mutableStateOf(row.about) }
        StorySheet("This recording", { renaming = false }) {
            StoryMessage(story)
            StoryBox(story, "rec-name", title, { title = it }, label = "Title")
            StoryBox(story, "rec-about", about, { about = it }, label = "A line about it", singleLine = false)
            Primary("Save", Modifier.fillMaxWidth()) {
                scope.launch { if (story.setRecording(p.id, row.id, title, about).ok) renaming = false }
            }
            Quiet("Put aside (nothing is deleted)") {
                scope.launch {
                    if (story.setRecordingAside(p.id, row.id).ok) {
                        renaming = false
                        onClose()
                    }
                }
            }
        }
    }
}

/** One card at a time, only after "Listen with me" is pressed. */
@Composable
private fun ListenWithMe(story: StoryController, person: String, rec: String, at: Double, onClose: () -> Unit) {
    var got by remember { mutableStateOf<StoryDesk.Listened?>(null) }
    var busy by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    var question by rememberSaveable { mutableStateOf("") }
    val latestAt by rememberUpdatedState(at)
    fun go(ask: String?) {
        busy = true
        scope.launch {
            got = story.listenWith(person, rec, latestAt, ask)
            busy = false
        }
    }
    LaunchedEffect(Unit) { go(null) }
    Plate(Modifier.heightIn(max = 260.dp)) {
        Column(Modifier.verticalScroll(rememberScrollState())) {
            val g = got
            if (busy) Text("Listening…", style = MaterialTheme.typography.bodyMedium)
            if (g != null && !busy) {
                g.line?.let { Text("\"${it.words}\"", style = MaterialTheme.typography.bodyMedium) }
                if (g.why.isNotEmpty()) Text(g.why, style = MaterialTheme.typography.bodySmall)
                if (g.question.isNotEmpty()) Text(g.question, style = MaterialTheme.typography.titleMedium)
                if (g.answer.isNotEmpty()) Text(g.answer, style = MaterialTheme.typography.bodyMedium)
                g.lines.forEach { l ->
                    Quiet("${storyClock(l.at)} ${l.words}") { story.play(person, rec, l.at) }
                }
                if (g.said.isNotEmpty()) Text(g.said, style = MaterialTheme.typography.bodySmall)
            }
            StoryBox(story, "listen-ask", question, { question = it }, label = "Ask about this recording")
            Row {
                Quiet("Ask", enabled = question.isNotBlank() && !busy) { go(question.trim()) }
                Quiet("Another one", enabled = !busy) { go(null) }
                Quiet("Close", onClick = onClose)
            }
        }
    }
}

@Composable
private fun LineSheet(
    story: StoryController,
    p: StoryDesk.Person,
    rec: String,
    line: StoryDesk.Line,
    family: Boolean,
    onClose: () -> Unit,
) {
    val scope = rememberCoroutineScope()
    var words by rememberSaveable(line.i) { mutableStateOf(line.words) }
    var ask by rememberSaveable(line.i) { mutableStateOf("") }
    var answer by remember { mutableStateOf<StoryDesk.Listened?>(null) }
    StorySheet("${storyClock(line.at)} ${line.speaker}", onClose) {
        StoryMessage(story)
        Text(line.words, style = MaterialTheme.typography.bodyMedium)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Secondary("Mark") {
                scope.launch { if (story.addMark(p.id, rec, line.at, line.words).ok) onClose() }
            }
            Secondary("Keep out") {
                scope.launch {
                    val next = story.detail.value?.lines?.firstOrNull { it.at > line.at }?.at ?: (line.at + 15)
                    if (story.addMark(p.id, rec, line.at, line.words, keepOut = true, until = next).ok) onClose()
                }
            }
        }
        StoryBox(story, "fix", words, { words = it }, label = "Fix what was heard", singleLine = false)
        Quiet("Save the fix", enabled = words.isNotBlank() && words != line.words) {
            scope.launch { if (story.fixLine(p.id, rec, line.i, line.words, words.trim()).ok) onClose() }
        }
        if (!family) {
            StoryBox(story, "line-ask", ask, { ask = it }, label = "Ask about this")
            Quiet("Ask", enabled = ask.isNotBlank()) {
                scope.launch { answer = story.listenWith(p.id, rec, line.at, ask.trim()) }
            }
            answer?.let { Text(it.answer.ifEmpty { it.said }, style = MaterialTheme.typography.bodyMedium) }
        }
    }
}
