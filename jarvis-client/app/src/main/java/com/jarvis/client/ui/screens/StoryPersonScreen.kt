package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.Box
import android.graphics.BitmapFactory
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.StoryDesk
import com.jarvis.client.story.StoryController
import com.jarvis.client.ui.parts.scifiTrace
import com.jarvis.client.ui.BackButton
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Meter
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.TextInput
import com.jarvis.client.ui.parts.Toggle
import com.jarvis.client.ui.parts.pressable
import com.jarvis.client.ui.theme.LocalAccent
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

private val TABS = listOf("Talk", "Board", "Listen", "Write", "More")
private const val MORE = 4

/** One person: their tree at the top, and a row of five places at the bottom, within thumb reach. */
@Composable
internal fun StoryPersonScreen(
    personId: String,
    canAct: Boolean,
    family: Boolean,
    onFamily: (Boolean) -> Unit,
    onBack: () -> Unit,
    modifier: Modifier = Modifier,
    onRenamed: (String) -> Unit = {},
) {
    val story = JarvisRuntime.story
    val desk by story.desk.collectAsState()
    val person by story.person.collectAsState()
    val page by story.page.collectAsState()
    val recording by story.recording.collectAsState()
    var tab by rememberSaveable(personId) { mutableIntStateOf(0) }
    // Which of More's own pages is open: "", "finish", "print", "book", "cover" or "checkin".
    var inside by rememberSaveable(personId) { mutableStateOf("") }
    val asked by story.askedBook.collectAsState()
    LaunchedEffect(asked, personId) {
        if (asked == personId) {
            tab = MORE
            inside = "book"
            story.askedBook.value = null
        }
    }

    LaunchedEffect(personId) {
        story.openPerson(personId)
        story.startNoticing(personId)
    }
    DisposableEffect(personId) { onDispose { story.stopNoticing() } }

    val p = person?.takeIf { it.id == personId }
    val d = desk
    val chrome = LocalChrome.current

    // A page being written takes the whole screen; a recording takes over the Talk tab.
    if (p != null && d != null && page != null && !recording.active) {
        StoryWritePage(story, d, p, canAct, family, modifier)
        return
    }

    Column(modifier) {
        Column(Modifier.padding(horizontal = 16.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                if (!family) BackButton(onBack)
                Column(Modifier.weight(1f).padding(start = 8.dp)) {
                    Text(
                        p?.profile?.called?.ifEmpty { p.name } ?: "Reading…",
                        style = MaterialTheme.typography.titleLarge,
                        modifier = Modifier.semantics { heading() },
                    )
                    if (p != null) {
                        Text(p.tree.name, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
                    }
                }
                if (p != null && !recording.active) {
                    // Tapping the tree asks for a check-in.
                    Box(
                        Modifier
                            .size(72.dp)
                            .pressable {
                                tab = MORE
                                inside = "checkin"
                            }
                            .semantics { contentDescription = "Story tree: ${p.tree.name}. Press to check in" },
                    ) {
                        StoryTree(p.tree, Modifier.size(72.dp), animate = true, small = true, who = p.name)
                    }
                }
            }
            if (family) {
                Text(
                    "Family is here: a tidy view, not a lock.",
                    style = MaterialTheme.typography.labelSmall,
                    color = chrome.textLo,
                )
            }
            StoryMessage(story)
            StoryStale(canAct)
        }
        Box(Modifier.weight(1f).fillMaxWidth().scifiTrace(tab)) {
            if (p == null || d == null) {
                val scope = rememberCoroutineScope()
                Quiet("Try again", Modifier.padding(16.dp)) { scope.launch { story.openPerson(personId) } }
            } else {
                when (if (recording.active) 0 else tab) {
                    0 -> StoryTalkTab(story, d, p, family)
                    1 -> StoryBoardTab(story, d, p, family)
                    2 -> StoryListenTab(story, p, family)
                    3 -> StoryPagesTab(story, d, p)
                    else -> {
                        val close = { inside = "" }
                        if (inside.isNotEmpty()) BackHandler(onBack = close)
                        when (inside) {
                            "cover" -> StoryCoverScreen(story, d, p, family, close)
                            "finish" -> StoryFinishScreen(
                                story, d, p, family, close,
                                onBook = { inside = "book" }, onPrint = { inside = "print" },
                            )
                            "book" -> StoryBookScreen(story, d, p, family) { inside = "finish" }
                            "print" -> StoryPrintScreen(story, d, p, family, close)
                            "checkin" -> CheckInPage(story, d, p, family, close)
                            else -> StoryMoreTab(story, d, p, family, onFamily, onRenamed) { inside = it }
                        }
                    }
                }
            }
        }
        if (!recording.active) {
            Row(Modifier.fillMaxWidth().background(chrome.surface1)) {
                TABS.forEachIndexed { i, name ->
                    Box(
                        Modifier
                            .weight(1f)
                            .heightIn(min = 56.dp)
                            .pressable(role = Role.Tab) {
                                tab = i
                                inside = ""
                            }
                            .semantics { selected = tab == i },
                        contentAlignment = Alignment.Center,
                    ) {
                        Text(
                            name,
                            style = MaterialTheme.typography.labelMedium,
                            color = if (tab == i) LocalAccent.current else chrome.textMid,
                            textAlign = TextAlign.Center,
                        )
                    }
                }
            }
        }
    }
}

// ------------------------------------------------------------------ Talk ----

@Composable
private fun StoryTalkTab(story: StoryController, desk: StoryDesk.Desk, p: StoryDesk.Person, family: Boolean) {
    val recording by story.recording.collectAsState()
    val marking by story.marking.collectAsState()
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    val withMic = rememberStoryMic(story)
    var set by rememberSaveable(p.id) { mutableIntStateOf(0) }
    var at by rememberSaveable(p.id) { mutableIntStateOf(0) }
    var title by rememberSaveable(p.id) { mutableStateOf("") }
    var throwing by remember { mutableStateOf(false) }
    val questions = desk.prompts.getOrNull(set)?.lines.orEmpty()
    val question = questions.getOrNull(at.coerceIn(0, maxOf(0, questions.size - 1))).orEmpty()

    Column(Modifier.padding(horizontal = 16.dp)) {
        Column(
            Modifier.weight(1f).verticalScroll(rememberScrollState()),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            if (recording.active) {
                Text(
                    storyClock(recording.elapsedMs / 1000.0),
                    style = MaterialTheme.typography.displayLarge,
                    textAlign = TextAlign.Center,
                    modifier = Modifier.fillMaxWidth(),
                )
                Text(
                    if (recording.paused) "Paused. The microphone is off." else "Recording. The microphone is on.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = chrome.textMid,
                )
                Meter(recording.level)
            } else {
                if (!family) UnsureSection(story, desk, p)
                Plate { Text(p.next, style = MaterialTheme.typography.bodyMedium) }
                StoryBox(story, "rec-title", title, { title = it }, label = "What is this one about? (optional)")
                StoryChips(desk.prompts.mapIndexed { i, t -> StoryDesk.Choice(i.toString(), t.title) }, "$set") {
                    set = it.toInt()
                    at = 0
                }
            }
            if (question.isNotEmpty()) {
                Plate(
                    Modifier.pointerInput(set, questions.size) {
                        var moved = 0f
                        detectHorizontalDragGestures(
                            onDragStart = { moved = 0f },
                            onDragEnd = {
                                val last = questions.size - 1
                                if (moved < -60) at = minOf(at + 1, last)
                                if (moved > 60) at = maxOf(at - 1, 0)
                            },
                        ) { _, drag -> moved += drag }
                    },
                ) {
                    Text(question, style = MaterialTheme.typography.headlineSmall)
                    Text(
                        "Question ${at + 1} of ${questions.size}. Swipe for the next one." +
                            if (question in p.asked) " Asked." else "",
                        style = MaterialTheme.typography.labelSmall,
                        color = chrome.textLo,
                    )
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Quiet("Back", enabled = at > 0) { at-- }
                        Quiet("Next", enabled = at < questions.size - 1) { at++ }
                        Quiet(if (question in p.asked) "Not asked" else "We asked it") {
                            scope.launch { story.setPerson(p.id, asked = question) }
                        }
                    }
                }
            }
            if (!recording.active) WaitingRecordings(story, p)
            Gap()
        }
        // The bottom of the screen: the buttons the thumb reaches.
        if (recording.active) {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                Secondary("Mark this", Modifier.weight(1f).heightIn(min = 56.dp)) {
                    story.markWhileRecording(keepOut = false)
                }
                Secondary(
                    if (marking.keepingOut) "Back in" else "Keep out",
                    Modifier.weight(1f).heightIn(min = 56.dp),
                ) {
                    if (marking.keepingOut) {
                        story.endKeepOutWhileRecording()
                    } else {
                        story.markWhileRecording(keepOut = true)
                    }
                }
            }
            Text(
                if (marking.keepingOut) {
                    "Keeping this part out. Press Back in when they are done."
                } else {
                    "Marks so far: ${marking.count}"
                },
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textMid,
            )
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                Secondary(if (recording.paused) "Carry on" else "Pause", Modifier.weight(1f).heightIn(min = 64.dp)) {
                    if (recording.paused) story.resumeRecording() else story.pauseRecording()
                }
                Primary("Stop and save", Modifier.weight(1f).heightIn(min = 64.dp)) { story.stopRecording() }
            }
            Quiet("Throw this recording away", color = chrome.badInk) { throwing = true }
        } else if (p.consent != "yes") {
            Text(StoryDesk.NO_CONSENT, style = MaterialTheme.typography.bodyMedium)
            Primary("They said yes to being recorded", Modifier.fillMaxWidth()) {
                scope.launch { story.setPerson(p.id, consent = "yes") }
            }
            Quiet("They said no") { scope.launch { story.setPerson(p.id, consent = "no") } }
            Gap()
        } else {
            Box(Modifier.fillMaxWidth().padding(vertical = 10.dp), contentAlignment = Alignment.Center) {
                Box(
                    Modifier
                        .size(96.dp)
                        .clip(CircleShape)
                        .background(chrome.badMark)
                        .pressable { withMic { story.startRecording(p.id, title) } }
                        .semantics { contentDescription = "Record ${p.name}" },
                    contentAlignment = Alignment.Center,
                ) {
                    Text("Record", style = MaterialTheme.typography.labelLarge, color = chrome.surface0)
                }
            }
        }
    }
    if (throwing) {
        StoryConfirm("Throw this recording away? It cannot be brought back.", "Throw it away", {
            story.discardRecording()
        }) { throwing = false }
    }
}

/** Recordings still on this phone, not yet saved by the PC. */
@Composable
private fun WaitingRecordings(story: StoryController, p: StoryDesk.Person) {
    val waiting by story.waiting.collectAsState()
    val mine = waiting.filter { it.person == p.id }
    if (mine.isEmpty()) return
    val chrome = LocalChrome.current
    var deleting by remember { mutableStateOf<String?>(null) }
    Section("Waiting to be sent to your PC") {
        mine.forEach { w ->
            Plate {
                Text(w.title.ifEmpty { "A recording" }, style = MaterialTheme.typography.titleSmall)
                Text(
                    storyClock(w.seconds) + " - still on this phone only" +
                        if (w.unfinished) ". It was cut off, so it may not play." else "",
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textMid,
                )
                if (w.sending) {
                    Text("Sending…", style = MaterialTheme.typography.labelSmall)
                    Meter(if (w.bytes > 0) w.sentBytes.toFloat() / w.bytes else 0f)
                } else {
                    Row {
                        Quiet("Send now") { story.send(w.id) }
                        Quiet("Delete", color = chrome.badInk) { deleting = w.id }
                    }
                }
            }
        }
    }
    deleting?.let { id ->
        StoryConfirm("Delete this recording from the phone? The PC does not have it yet.", "Delete", {
            story.discardWaiting(id)
        }) { deleting = null }
    }
}

// -------------------------------------------------------------- check in ----

/**
 * How the story is coming along: the tree, the PC's own words, one question to answer by voice
 * into a note, and the next step. No streaks, no percent, no deadline.
 */
@Composable
private fun CheckInPage(
    story: StoryController,
    desk: StoryDesk.Desk,
    p: StoryDesk.Person,
    family: Boolean,
    onClose: () -> Unit,
) {
    val scope = rememberCoroutineScope()
    val chrome = LocalChrome.current
    var got by remember(p.id) { mutableStateOf<StoryDesk.CheckIn?>(null) }
    var busy by remember(p.id) { mutableStateOf(true) }
    var answer by rememberSaveable(p.id) { mutableStateOf("") }
    LaunchedEffect(p.id) {
        got = story.checkIn(p.id)
        busy = false
    }
    Column(
        Modifier.verticalScroll(rememberScrollState()).padding(horizontal = 16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Quiet("Back to More", onClick = onClose)
        Text("Check in", style = MaterialTheme.typography.titleLarge)
        val tree = got?.tree ?: p.tree
        // A square of its own: a full width with a set height made the tree draw over the words.
        Box(Modifier.fillMaxWidth(), contentAlignment = Alignment.Center) {
            StoryTree(tree, Modifier.size(200.dp), animate = true, who = p.name)
        }
        Text(tree.name, style = MaterialTheme.typography.titleMedium)
        Text(tree.say, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        if (busy) Text("Looking…", style = MaterialTheme.typography.bodyMedium)
        got?.let { c ->
            if (c.said.isNotEmpty()) Text(c.said, style = MaterialTheme.typography.bodyLarge)
            c.lines.forEach { Text(it, style = MaterialTheme.typography.bodyMedium) }
            if (c.step.isNotEmpty()) {
                Plate {
                    Text("Next step", style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                    Text(c.step, style = MaterialTheme.typography.bodyLarge)
                }
            }
            if (c.question.isNotEmpty()) {
                Text(c.question, style = MaterialTheme.typography.headlineSmall)
                StoryBox(story, "checkin", answer, { answer = it }, label = "Your answer", singleLine = false)
                Primary("Save it as a note", Modifier.fillMaxWidth(), enabled = answer.isNotBlank()) {
                    scope.launch {
                        val note = c.question + "\n" + answer.trim()
                        if (story.saveNote(p.id, note, mine = !family).ok) {
                            story.checkIn(p.id, done = true)?.let { got = it }
                            answer = ""
                        }
                    }
                }
            }
        }
        Text("How often may Atlas ask?", style = MaterialTheme.typography.labelLarge)
        val every = got?.checkin?.every ?: p.checkin.every
        StoryChips(desk.every, every) { pick ->
            scope.launch { story.checkIn(p.id, every = pick)?.let { got = it } }
        }
        Gap(24)
    }
}

// ------------------------------------------------------------------ More ----

@Composable
private fun StoryMoreTab(
    story: StoryController,
    desk: StoryDesk.Desk,
    p: StoryDesk.Person,
    family: Boolean,
    onFamily: (Boolean) -> Unit,
    onRenamed: (String) -> Unit,
    onOpen: (String) -> Unit,
) {
    var leaving by remember { mutableStateOf(false) }
    val chrome = LocalChrome.current
    Column(
        Modifier.verticalScroll(rememberScrollState()).padding(horizontal = 16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Plate {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("Family is here", style = MaterialTheme.typography.titleSmall)
                    Text(
                        "Hides your private notes, care notes and other people. A tidy view, not a lock.",
                        style = MaterialTheme.typography.bodySmall,
                        color = chrome.textMid,
                    )
                }
                Spacer(Modifier.width(8.dp))
                Toggle(
                    checked = family,
                    modifier = Modifier.semantics { contentDescription = "Family is here" },
                    onCheckedChange = { on ->
                        if (on) {
                            onFamily(true)
                        } else {
                            leaving = true
                        }
                    },
                )
            }
        }
        Primary("Check in", Modifier.fillMaxWidth()) { onOpen("checkin") }
        Secondary("Finish the story", Modifier.fillMaxWidth()) { onOpen("finish") }
        Secondary("Print family copies", Modifier.fillMaxWidth()) { onOpen("print") }
        Secondary("Book cover", Modifier.fillMaxWidth()) { onOpen("cover") }
        ProfileSection(story, desk, p, onRenamed)
        NoticedSection(story, desk, p, family)
        if (!family) CareSection(story, desk, p)
        StoryNotesSection(story, p, family)
        FilesSection(story, p)
        Section("How far you are") {
            val g = p.progress
            fun n(count: Int, one: String) = if (count == 1) "1 $one" else "$count ${one}s"
            Text(
                "${n(g.recordedMinutes, "minute")} recorded in ${n(g.recordings, "recording")}, ${g.transcripts} written out.\n" +
                    "${n(g.words, "word")} on ${n(g.pages, "page")}, ${g.agreed} of them agreed.",
                style = MaterialTheme.typography.bodyMedium,
            )
        }
        Gap(24)
    }
    if (leaving) {
        StoryConfirm("Show your private notes again? Check who is looking.", "Show them", { onFamily(false) }) {
            leaving = false
        }
    }
}

@Composable
private fun ProfileSection(
    story: StoryController,
    desk: StoryDesk.Desk,
    p: StoryDesk.Person,
    onRenamed: (String) -> Unit,
) {
    var editing by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    val chrome = LocalChrome.current
    val prof = p.profile
    Section("About them") {
        listOf(prof.relation, prof.born, prof.place, prof.about).filter { it.isNotEmpty() }.forEach {
            Text(it, style = MaterialTheme.typography.bodyMedium)
        }
        Quiet("Change") { editing = true }
        Text("Who may see it", style = MaterialTheme.typography.labelLarge)
        StoryChips(desk.shares, p.share) { scope.launch { story.setPerson(p.id, share = it) } }
        Text("Shape of the story", style = MaterialTheme.typography.labelLarge)
        StoryChips(desk.forms, p.form) { scope.launch { story.setPerson(p.id, form = it) } }
        desk.forms.firstOrNull { it.id == p.form }?.let {
            Text(it.about, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        }
        TreeChoice("Story tree", desk, p.tree.picked) { scope.launch { story.setPerson(p.id, treeKind = it) } }
    }
    if (editing) {
        var called by rememberSaveable { mutableStateOf(prof.called) }
        var relation by rememberSaveable { mutableStateOf(prof.relation) }
        var born by rememberSaveable { mutableStateOf(prof.born) }
        var place by rememberSaveable { mutableStateOf(prof.place) }
        var about by rememberSaveable { mutableStateOf(prof.about) }
        StorySheet("About ${p.name}", { editing = false }) {
            StoryMessage(story)
            StoryBox(story, "p-called", called, { called = it }, label = "What you call them")
            StoryBox(story, "p-relation", relation, { relation = it }, label = "Who they are to you")
            StoryBox(story, "p-born", born, { born = it }, label = "Born")
            StoryBox(story, "p-place", place, { place = it }, label = "Where they are from")
            StoryBox(story, "p-about", about, { about = it }, label = "Anything else", singleLine = false)
            var name by rememberSaveable { mutableStateOf(p.name) }
            StoryBox(story, "p-name", name, { name = it }, label = "Their name (also their folder's name)")
            Secondary("Change their name", Modifier.fillMaxWidth(), enabled = name.isNotBlank()) {
                scope.launch {
                    val a = story.renamePerson(p.id, name.trim())
                    val id = StoryDesk.madeId(a.body, "person")
                    if (a.ok && id.isNotEmpty()) {
                        editing = false
                        onRenamed(id)
                    }
                }
            }
            Primary("Save", Modifier.fillMaxWidth()) {
                scope.launch {
                    val a = story.setProfile(
                        p.id, called = called, relation = relation, born = born, place = place, about = about,
                    )
                    if (a.ok) editing = false
                }
            }
        }
    }
}

/** What Atlas asks instead of guessing. Each answer goes through the ordinary verb. */
@Composable
private fun UnsureSection(story: StoryController, desk: StoryDesk.Desk, p: StoryDesk.Person) {
    if (p.unsure.isEmpty()) return
    val scope = rememberCoroutineScope()
    val chrome = LocalChrome.current
    Section("Atlas needs to know") {
        p.unsure.take(4).forEach { q ->
            key(q.id) {
                var words by rememberSaveable(q.id) { mutableStateOf("") }
                fun named(name: String) {
                    scope.launch { story.make(p.id, "names", q.rec, "${q.speaker} = $name") }
                }
                Plate {
                    Text(q.question, style = MaterialTheme.typography.bodyMedium)
                    if (q.sample.isNotEmpty()) {
                        Text(
                            "At ${storyClock(q.at)} they said: \"${q.sample}\"",
                            style = MaterialTheme.typography.bodySmall,
                            color = chrome.textMid,
                        )
                        Quiet("Hear it") { story.play(p.id, q.rec, q.at) }
                    }
                    when (q.kind) {
                        "consent" -> Row {
                            Quiet("Yes") { scope.launch { story.setPerson(p.id, consent = "yes") } }
                            Quiet("No") { scope.launch { story.setPerson(p.id, consent = "no") } }
                        }
                        "transcribe" -> Quiet("Type them up") { scope.launch { story.make(p.id, "transcribe") } }
                        "goal" -> desk.goals.filter { it.id != "unsure" }.forEach { g ->
                            Quiet(g.name) { scope.launch { story.setProfile(p.id, goal = g.id) } }
                        }
                        "speaker" -> {
                            q.choices.forEach { c -> Quiet("It's $c") { named(c) } }
                            TextInput(value = words, onValueChange = { words = it.take(60) }, label = "Someone else")
                            Quiet("Save", enabled = words.isNotBlank()) { named(words.trim()) }
                        }
                        "relation", "born" -> {
                            TextInput(value = words, onValueChange = { words = it.take(60) }, label = "Your answer")
                            Quiet("Save", enabled = words.isNotBlank()) {
                                scope.launch {
                                    if (q.kind == "born") {
                                        story.setProfile(p.id, born = words.trim().take(40))
                                    } else {
                                        story.setProfile(p.id, relation = words.trim())
                                    }
                                }
                            }
                        }
                    }
                    Quiet("Not sure") { scope.launch { story.skipQuestion(p.id, q.id) } }
                }
            }
        }
    }
}

@Composable
private fun NoticedSection(story: StoryController, desk: StoryDesk.Desk, p: StoryDesk.Person, family: Boolean) {
    val scope = rememberCoroutineScope()
    val chrome = LocalChrome.current
    val rows = p.noticed.filter { !family || !it.wait }
    Section("Picked up along the way") {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(
                "Let Atlas pick things up from their recordings",
                style = MaterialTheme.typography.bodyMedium,
                modifier = Modifier.weight(1f),
            )
            Toggle(
                checked = p.notice,
                modifier = Modifier.semantics { contentDescription = "Pick things up" },
                onCheckedChange = { on -> scope.launch { story.setProfile(p.id, notice = on) } },
            )
        }
        if (rows.isEmpty()) {
            Text("Nothing yet.", style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
        }
        rows.forEach { n ->
            Plate {
                val kind = desk.noticedKinds.firstOrNull { it.id == n.kind }?.name.orEmpty()
                Text(kind, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                Text("\"${n.quote}\"", style = MaterialTheme.typography.bodyMedium)
                Row {
                    if (n.wait) Quiet("Keep") { scope.launch { story.keepNoticed(p.id, n.id) } }
                    Quiet("Remove") { scope.launch { story.removeNoticed(p.id, n.id) } }
                    if (n.rec.isNotEmpty()) Quiet("Hear it") { story.play(p.id, n.rec, n.at) }
                }
            }
        }
        val playing by story.playing.collectAsState()
        if (playing.playing) Quiet("Stop the sound") { story.stopPlaying() }
    }
}

@Composable
private fun CareSection(story: StoryController, desk: StoryDesk.Desk, p: StoryDesk.Person) {
    val scope = rememberCoroutineScope()
    val chrome = LocalChrome.current
    var kind by rememberSaveable { mutableStateOf("") }
    var words by rememberSaveable { mutableStateOf("") }
    Section("Go gently") {
        Text(desk.careSaid, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        p.care.forEach { c ->
            Plate {
                Text(
                    desk.careKinds.firstOrNull { it.id == c.kind }?.name.orEmpty(),
                    style = MaterialTheme.typography.labelSmall,
                    color = chrome.textLo,
                )
                Text(c.words, style = MaterialTheme.typography.bodyMedium)
                Quiet("Remove") { scope.launch { story.removeCare(p.id, c.id) } }
            }
        }
        StoryChips(desk.careKinds, kind) { kind = it }
        desk.careKinds.firstOrNull { it.id == kind }?.let {
            Text(it.about, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        }
        StoryBox(story, "care", words, { words = it }, label = "What it is about")
        Quiet("Add", enabled = kind.isNotEmpty() && words.isNotBlank()) {
            scope.launch { if (story.addCare(p.id, kind, words.trim()).ok) words = "" }
        }
    }
}

@Composable
private fun StoryNotesSection(story: StoryController, p: StoryDesk.Person, family: Boolean) {
    val scope = rememberCoroutineScope()
    val chrome = LocalChrome.current
    var words by rememberSaveable { mutableStateOf("") }
    var mine by rememberSaveable { mutableStateOf(false) }
    Section("Notes") {
        p.notes.filter { !family || !it.mine }.forEach { n ->
            Plate {
                Text(n.words, style = MaterialTheme.typography.bodyMedium)
                Text(
                    n.on + if (n.mine) " - only for you" else "",
                    style = MaterialTheme.typography.labelSmall,
                    color = chrome.textLo,
                )
                Quiet("Remove") { scope.launch { story.removeNote(p.id, n.id) } }
            }
        }
        StoryBox(story, "note", words, { words = it }, label = "A new note", singleLine = false)
        if (!family) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("Only for me", style = MaterialTheme.typography.bodyMedium, modifier = Modifier.weight(1f))
                Toggle(
                    checked = mine,
                    modifier = Modifier.semantics { contentDescription = "Only for me" },
                    onCheckedChange = { mine = it },
                )
            }
        }
        Quiet("Save the note", enabled = words.isNotBlank()) {
            scope.launch {
                if (story.saveNote(p.id, words.trim(), mine = mine && !family).ok) words = ""
            }
        }
    }
}

@Composable
private fun FilesSection(story: StoryController, p: StoryDesk.Person) {
    val scope = rememberCoroutineScope()
    val chrome = LocalChrome.current
    val pick = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) scope.launch { story.addFile(p.id, uri, intoFiles = true) }
    }
    val pickSound = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) scope.launch { story.addFile(p.id, uri, intoFiles = false) }
    }
    Section("Photos and papers") {
        p.files.forEach { f ->
            Plate {
                if (f.picture) StoryPhoto(story, p.id, f.id, f.name)
                Text(f.name, style = MaterialTheme.typography.bodyMedium)
                if (f.about.isNotEmpty()) {
                    Text(f.about, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                }
                if (f.picture) Quiet("Use as their picture") { scope.launch { story.setProfile(p.id, photo = f.id) } }
                if (f.picture) TypedWords(story, p.id, f)
                Quiet("Put aside") { scope.launch { story.putFileAside(p.id, f.id) } }
            }
        }
        Secondary("Add a photo or paper", Modifier.fillMaxWidth()) {
            pick.launch(arrayOf("image/*", "application/pdf", "text/*", "application/*"))
        }
        Secondary("Add a recording from this phone", Modifier.fillMaxWidth()) {
            pickSound.launch(arrayOf("audio/*", "video/*"))
        }
    }
}

/**
 * "Type out this page": the PC reads the writing on the photo and the words are corrected
 * here. The reading runs on the PC, so this asks again every few seconds until it is done.
 */
@Composable
private fun TypedWords(story: StoryController, person: String, f: StoryDesk.FileRow) {
    val scope = rememberCoroutineScope()
    val chrome = LocalChrome.current
    var open by rememberSaveable(f.id) { mutableStateOf(false) }
    if (!open) {
        Quiet(if (f.typed) "Typed words" else "Type out this page") { open = true }
        return
    }
    var got by remember(f.id) { mutableStateOf<StoryDesk.Typed?>(null) }
    var round by remember(f.id) { mutableIntStateOf(0) }
    var words by rememberSaveable(f.id) { mutableStateOf("") }
    var was by rememberSaveable(f.id) { mutableStateOf("") }
    LaunchedEffect(f.id, round) {
        while (true) {
            val now = story.typed(person, f.id) ?: break
            got = now
            // A new reading replaces the box; the same one never wipes what is being typed.
            if (now.sha.isNotEmpty() && now.sha != was) {
                words = now.text
                was = now.sha
            }
            if (now.state != "reading") break
            delay(3_000)
        }
    }
    val t = got
    if (t == null) {
        Text("Asking your PC…", style = MaterialTheme.typography.labelSmall)
    } else if (t.said.isNotEmpty()) {
        Text(t.said, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
    }
    if (words.isNotEmpty() && t?.state != "reading") {
        if (t != null) {
            Text(
                if (t.marks == 0) "No marks left." else "Places marked to check: ${t.marks}",
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textLo,
            )
        }
        BasicTextField(
            value = words,
            onValueChange = { words = it },
            textStyle = MaterialTheme.typography.bodyLarge.copy(color = chrome.textHi),
            cursorBrush = SolidColor(LocalAccent.current),
            modifier = Modifier
                .fillMaxWidth()
                .background(chrome.surface1)
                .padding(10.dp)
                .semantics { contentDescription = "The typed words" },
        )
        Secondary("Save corrections", Modifier.fillMaxWidth()) {
            scope.launch {
                val saved = story.saveTyped(person, f.id, words, was)
                if (saved.ok) {
                    was = saved.sha
                    round++
                }
            }
        }
    }
    if (t != null && t.state != "reading") {
        Quiet(if (words.isEmpty()) "Type it out" else "Read it again (your corrected copy is kept)") {
            scope.launch {
                if (story.typeOut(person, f.id).ok) round++
            }
        }
    }
    Quiet("Close") { open = false }
}

/** A photo, fetched only when asked for. */
@Composable
private fun StoryPhoto(story: StoryController, person: String, file: String, name: String) {
    var shown by remember(file) { mutableStateOf(false) }
    if (!shown) {
        Quiet("Show the picture") { shown = true }
        return
    }
    val image by produceState<ImageBitmap?>(null, file) {
        val bytes = story.picture(person, file) ?: return@produceState
        value = withContext(Dispatchers.Default) {
            val size = BitmapFactory.Options().apply { inJustDecodeBounds = true }
            BitmapFactory.decodeByteArray(bytes, 0, bytes.size, size)
            var sample = 1
            while (maxOf(size.outWidth, size.outHeight) / sample > 1600) sample *= 2
            val options = BitmapFactory.Options().apply { inSampleSize = sample }
            BitmapFactory.decodeByteArray(bytes, 0, bytes.size, options)?.asImageBitmap()
        }
    }
    val got = image
    if (got == null) {
        Text("Fetching the picture…", style = MaterialTheme.typography.labelSmall)
        Spacer(Modifier.height(48.dp))
    } else {
        Image(got, contentDescription = name, modifier = Modifier.fillMaxWidth())
    }
}
