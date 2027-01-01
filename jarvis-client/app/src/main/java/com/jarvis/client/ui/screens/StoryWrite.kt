package com.jarvis.client.ui.screens

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextRange
import androidx.compose.ui.text.input.TextFieldValue
import com.jarvis.client.net.ShareCopy
import com.jarvis.client.ui.parts.DictateWords
import com.jarvis.client.ui.theme.LocalAccent
import com.jarvis.client.ui.voiceTypable
import kotlinx.coroutines.delay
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

/** The list of this person's pages. */
@Composable
internal fun StoryPagesTab(story: StoryController, desk: StoryDesk.Desk, p: StoryDesk.Person) {
    val scope = rememberCoroutineScope()
    val chrome = LocalChrome.current
    var title by rememberSaveable(p.id) { mutableStateOf("") }
    var setting by remember(p.id) { mutableStateOf("") }
    Column(
        Modifier.verticalScroll(rememberScrollState()).padding(horizontal = 16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        p.pages.forEachIndexed { i, page ->
            Plate {
                Text(page.title, style = MaterialTheme.typography.titleSmall)
                val state = desk.pageStates.firstOrNull { it.id == page.state }?.name.orEmpty()
                Text(
                    "${page.words} words - $state" + if (page.changedSince) " - changed since" else "",
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textMid,
                )
                Row {
                    Quiet("Write") { scope.launch { story.openPage(p.id, page.id) } }
                    if (setting == page.id) {
                        Quiet("Yes, set it aside (not deleted)") {
                            setting = ""
                            scope.launch { story.setPageAside(p.id, page.id) }
                        }
                    } else {
                        Quiet("Set aside") { setting = page.id }
                    }
                    if (i > 0) {
                        Quiet("Move up") {
                            val ids = p.pages.map { it.id }.toMutableList()
                            ids.add(i - 1, ids.removeAt(i))
                            scope.launch { story.orderPages(p.id, ids) }
                        }
                    }
                }
            }
        }
        p.pagesAside.forEach { g ->
            Quiet("Put back: ${g.title}") { scope.launch { story.setPageAside(p.id, g.id, back = true) } }
        }
        StoryBox(story, "page-title", title, { title = it }, label = "A new page: its title")
        Primary("Start the page", Modifier.fillMaxWidth(), enabled = title.isNotBlank()) {
            scope.launch {
                val a = story.newPage(p.id, title.trim())
                val id = StoryDesk.madeId(a.body, "page")
                if (a.ok && id.isNotEmpty()) {
                    title = ""
                    story.openPage(p.id, id)
                }
            }
        }
        Gap(24)
    }
}

/**
 * The full-screen page. Only the owner's own typing and talking ever goes into it: nothing the
 * model says can be inserted. It saves itself; if the file changed somewhere else the words
 * stay on screen and it says so.
 */
@Composable
internal fun StoryWritePage(
    story: StoryController,
    desk: StoryDesk.Desk,
    p: StoryDesk.Person,
    canAct: Boolean,
    family: Boolean,
    modifier: Modifier = Modifier,
) {
    val doc = story.page.collectAsState().value ?: return
    val reading by story.reading.collectAsState()
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var field by rememberSaveable(doc.id, stateSaver = TextFieldValue.Saver) {
        mutableStateOf(TextFieldValue(doc.text))
    }
    // The version this text started from, and the words last known to be saved.
    var was by rememberSaveable(doc.id) { mutableStateOf(doc.sha) }
    var saved by rememberSaveable(doc.id) { mutableStateOf(doc.text) }
    var trouble by rememberSaveable(doc.id) { mutableStateOf("") }
    var sheet by rememberSaveable(doc.id) { mutableStateOf(false) }
    var leaving by remember { mutableStateOf(false) }
    // One save at a time, so a second one never starts from a version that is already old.
    val saving = remember(doc.id) { kotlinx.coroutines.sync.Mutex() }

    suspend fun save() {
        saving.lock()
        try {
            val text = field.text
            if (text == saved || trouble.isNotEmpty()) return
            val got = story.savePage(p.id, doc.id, text, was)
            if (got.ok) {
                saved = text
                was = got.sha
            } else if (got.conflict) {
                trouble = got.said
            }
        } finally {
            saving.unlock()
        }
    }
    LaunchedEffect(field.text, canAct) {
        delay(AUTOSAVE_MS)
        // On its own job, so typing on does not cancel a save half way and lose its version.
        if (canAct) scope.launch { save() }
    }
    fun close() {
        scope.launch {
            save()
            if (field.text == saved) {
                story.closePage()
                story.openPerson(p.id)
            } else {
                leaving = true
            }
        }
    }
    BackHandler { close() }

    Column(modifier.fillMaxSize().imePadding().padding(horizontal = 16.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Quiet("Back") { close() }
            Text(doc.title, style = MaterialTheme.typography.titleSmall, modifier = Modifier.weight(1f))
            Quiet("Editor") { sheet = true }
        }
        Text(
            when {
                trouble.isNotEmpty() -> trouble
                field.text == saved -> "Saved"
                !canAct -> "Not saved yet. It will save when your PC is back."
                else -> "Saving shortly…"
            },
            style = MaterialTheme.typography.labelSmall,
            color = if (trouble.isNotEmpty()) chrome.warnInk else chrome.textLo,
        )
        StoryMessage(story)
        BasicTextField(
            value = field,
            onValueChange = { field = it },
            textStyle = MaterialTheme.typography.bodyLarge.copy(color = chrome.textHi),
            cursorBrush = SolidColor(LocalAccent.current),
            modifier = Modifier
                .weight(1f)
                .fillMaxWidth()
                .background(chrome.surface1)
                .padding(10.dp)
                .voiceTypable()
                .semantics { contentDescription = "The page. Only your words go here." },
        )
        if (reading.active) {
            Plate {
                Text(
                    if (reading.preparing) "Getting ready to read…" else reading.current?.text.orEmpty(),
                    style = MaterialTheme.typography.bodyMedium,
                    maxLines = 3,
                )
                if (reading.theirVoice) {
                    Text("This is their own recording.", style = MaterialTheme.typography.labelSmall)
                }
                Row {
                    Quiet(if (reading.playing) "Pause" else "Carry on") {
                        if (reading.playing) story.pauseReading() else story.resumeReading()
                    }
                    Quiet("Stop") { story.stopReading() }
                }
            }
        } else {
            Secondary("Read it to me") { scope.launch { story.readAloud(p.id, doc.id, field.text) } }
        }
        // Saved first, so the copy holds what is on the screen. No "Ask Atlas"
        // here, as on the PC's Story desk: it would leave the page.
        var sharing by remember(doc.id) { mutableStateOf(false) }
        Quiet(ShareCopy.BUTTON) {
            scope.launch {
                save()
                sharing = true
            }
        }
        if (sharing) {
            ShareCopySheet(ShareCopy.Kind.PAGE, "${p.id}/${doc.id}", canAsk = false) { sharing = false }
        }
        StoryTalk(
            story,
            "page",
            onWords = { words ->
                // Where the cursor is, not only at the end.
                val at = field.selection.end.coerceIn(0, field.text.length)
                val head = DictateWords.join(field.text.substring(0, at), words)
                field = TextFieldValue(head + field.text.substring(at), TextRange(head.length))
            },
            idle = "Talk it in",
            big = true,
        )
        // Spelling and grammar only, with Undo (the desktop's page has its own
        // checker). It never rewrites the writer's words.
        com.jarvis.client.ui.parts.TidyBar(
            field.text,
            { field = TextFieldValue(it, TextRange(it.length)) },
        )
        Gap(6)
    }

    if (sheet) EditorSheet(story, desk, p, doc, field.text, family) { sheet = false }
    if (leaving) {
        StoryConfirm(
            "These words are not saved yet. Leave anyway and lose them?",
            "Leave and lose them",
            { story.closePage() },
        ) { leaving = false }
    }
}

private const val AUTOSAVE_MS = 2000L

private val FEEDBACK = listOf(
    "check" to "Small slips",
    "read" to "How it reads",
    "outline" to "What each paragraph does",
    "questions" to "Questions for me",
    "sources" to "Names and years",
    "people" to "Who is in this",
)

@Composable
private fun EditorSheet(
    story: StoryController,
    desk: StoryDesk.Desk,
    p: StoryDesk.Person,
    doc: StoryDesk.PageDoc,
    text: String,
    family: Boolean,
    onClose: () -> Unit,
) {
    val scope = rememberCoroutineScope()
    var got by remember { mutableStateOf<StoryDesk.Feedback?>(null) }
    var kind by remember { mutableStateOf("") }
    var who by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    fun go(k: String, part: Int = 0) {
        kind = k
        busy = true
        scope.launch {
            got = story.feedback(p.id, doc.id, k, text, part, who.takeIf { k == "eyes" })
            busy = false
        }
    }
    StorySheet("The editor", onClose) {
        StoryMessage(story)
        Text(doc.stageSay, style = MaterialTheme.typography.bodyMedium)
        Text("Where is this page?", style = MaterialTheme.typography.labelLarge)
        StoryChips(desk.pageStates, doc.state) { scope.launch { story.setPageState(p.id, doc.id, it) } }
        // "Names and years" and "Who is in this" can show what was marked to keep quiet.
        FEEDBACK.sortedBy { if (it.first in doc.tryKinds) 0 else 1 }
            .filter { !family || (it.first != "sources" && it.first != "people") }
            .forEach { (k, name) ->
                Secondary(name, Modifier.fillMaxWidth(), busy = busy && kind == k, enabled = !busy) { go(k) }
            }
        if (desk.eyes.isNotEmpty()) {
            Text("Through other eyes", style = MaterialTheme.typography.labelLarge)
            StoryChips(desk.eyes, who) {
                who = it
                if (!busy) go("eyes")
            }
        }
        got?.let { f ->
            if (f.said.isNotEmpty()) Text(f.said, style = MaterialTheme.typography.bodySmall)
            if (f.viewpoint.isNotEmpty()) Text(f.viewpoint, style = MaterialTheme.typography.titleSmall)
            f.eyes.forEach { n ->
                Plate {
                    Text("\"${n.quote}\"", style = MaterialTheme.typography.bodyMedium)
                    Text(n.might, style = MaterialTheme.typography.bodySmall)
                    if (n.ask.isNotEmpty()) Text(n.ask, style = MaterialTheme.typography.bodyLarge)
                }
            }
            f.people.forEach { person ->
                Plate {
                    Text("${person.name} (${person.times})", style = MaterialTheme.typography.titleSmall)
                    person.lines.forEach { Text(it, style = MaterialTheme.typography.bodySmall) }
                }
            }
            f.differ.forEach {
                Text(
                    "Remembered differently: ${it.words} / ${it.other}",
                    style = MaterialTheme.typography.bodyMedium,
                )
            }
            f.good?.let {
                Plate {
                    Text("Keep this", style = MaterialTheme.typography.labelSmall)
                    Text("\"${it.quote}\"", style = MaterialTheme.typography.bodyMedium)
                    Text(it.why, style = MaterialTheme.typography.bodySmall)
                }
            }
            if (f.viewpoint.isEmpty()) {
                f.notes.forEach { n ->
                    Plate {
                        if (n.quote.isNotEmpty()) {
                            Text("\"${n.quote}\"", style = MaterialTheme.typography.bodyMedium)
                        }
                        if (n.say.isNotEmpty()) Text(n.say, style = MaterialTheme.typography.bodySmall)
                        if (n.why.isNotEmpty()) Text(n.why, style = MaterialTheme.typography.bodySmall)
                    }
                }
            }
            f.paragraphs.forEach {
                Text("${it.n}. ${it.kind}: ${it.does}", style = MaterialTheme.typography.bodyMedium)
            }
            f.questions.forEach { Text(it, style = MaterialTheme.typography.bodyLarge) }
            if (f.part < f.parts - 1) Quiet("Next part") { go(kind, f.part + 1) }
        }
    }
}
