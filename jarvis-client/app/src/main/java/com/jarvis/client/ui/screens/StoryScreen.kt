package com.jarvis.client.ui.screens

import android.Manifest
import android.net.Uri
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.StoryDesk
import com.jarvis.client.story.StoryController
import com.jarvis.client.ui.BackButton
import com.jarvis.client.ui.parts.DictateWords
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Notice
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.TextInput
import com.jarvis.client.ui.parts.pressable
import com.jarvis.client.ui.theme.LocalAccent
import com.jarvis.client.ui.theme.LocalChrome
import com.jarvis.client.ui.theme.LocalRadii
import kotlinx.coroutines.launch

/**
 * The Story desk on the phone (backend `jarvis_story_desk.py`): the owner records a family
 * member's stories, listens back, brainstorms and writes them. Atlas never writes a story, and
 * nothing here puts the model's words into a page.
 *
 * One screen in the app's back stack; the garden of people, a person and a page are steps
 * inside it, so Back walks out of them one at a time. With "Hide memory lists and chat history"
 * on, nothing about anyone is shown until the owner presses Show. "Family is here" hides care
 * notes, private notes, waiting finds and other people: a tidy view, not a lock.
 */
@Composable
internal fun StoryScreen(
    canAct: Boolean,
    privateHidden: Boolean,
    showPrivateBusy: Boolean,
    onShowPrivate: () -> Unit,
    onBack: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val story = JarvisRuntime.story
    val desk by story.desk.collectAsState()
    val recording by story.recording.collectAsState()
    var personId by rememberSaveable { mutableStateOf<String?>(null) }
    var family by rememberSaveable { mutableStateOf(false) }

    DisposableEffect(Unit) { onDispose { story.leave() } }
    LaunchedEffect(privateHidden) {
        if (privateHidden) story.forget() else story.loadDesk()
    }
    // A chat answer asked for one person's book: open them (StoryPersonScreen turns to the book).
    val asked by story.askedBook.collectAsState()
    LaunchedEffect(asked) {
        // While family is here, another person's page stays shut.
        asked?.let { if (!family || it == personId) personId = it else story.askedBook.value = null }
    }
    // A recording in progress is always what is on screen when the desk is opened.
    LaunchedEffect(recording.active) { if (recording.active) personId = recording.person }

    if (privateHidden) {
        Column(modifier.padding(horizontal = 16.dp)) {
            BackButton(onBack)
            Plate {
                Text(
                    "Your family's stories are hidden with your memory lists and chat history.",
                    style = MaterialTheme.typography.bodyMedium,
                )
                Gap()
                Primary("Show", busy = showPrivateBusy, modifier = Modifier.fillMaxWidth(), onClick = onShowPrivate)
            }
        }
        return
    }

    val open = personId
    if (open != null) {
        // While family is here, Back does not go to the list of other people.
        BackHandler { if (!family) personId = null }
        StoryPersonScreen(
            personId = open,
            canAct = canAct,
            family = family,
            onFamily = { family = it },
            onBack = { if (!family) personId = null },
            modifier = modifier,
            onRenamed = { personId = it },
        )
        return
    }

    Column(
        modifier.verticalScroll(rememberScrollState()).padding(horizontal = 16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        BackButton(onBack)
        Text(StoryDesk.TITLE, style = MaterialTheme.typography.headlineSmall)
        StoryMessage(story)
        StoryStale(canAct)
        PresetOfferPlate(story, canAct)
        DeskBody(story, desk, onOpen = { personId = it })
        Gap(24)
    }
}

/** "This is story work": one tap, and it never switches by itself. */
@Composable
private fun PresetOfferPlate(story: StoryController, canAct: Boolean) {
    val offer = story.presetOffer.collectAsState().value ?: return
    val scope = rememberCoroutineScope()
    Plate {
        Text(offer.line, style = MaterialTheme.typography.bodyMedium)
        Text(offer.why, style = MaterialTheme.typography.bodySmall, color = LocalChrome.current.textMid)
        offer.choices.forEach { c ->
            Secondary(c.name, enabled = canAct, modifier = Modifier.fillMaxWidth()) {
                scope.launch { story.answerPresetOffer(c.id) }
            }
        }
    }
}

@Composable
private fun DeskBody(story: StoryController, desk: StoryDesk.Desk?, onOpen: (String) -> Unit) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var adding by remember { mutableStateOf(false) }
    var starting by remember { mutableStateOf(false) }
    when {
        desk == null -> {
            Text("Reading…", style = MaterialTheme.typography.bodyMedium, color = chrome.textMid)
            Quiet("Try again") { scope.launch { story.loadDesk() } }
        }
        !desk.available -> Text(StoryDesk.MISSING, style = MaterialTheme.typography.bodyMedium)
        desk.state != "ready" -> {
            Text(desk.said.ifEmpty { desk.intro }, style = MaterialTheme.typography.bodyMedium)
            desk.choices.forEachIndexed { i, name ->
                Secondary("Use $name", modifier = Modifier.fillMaxWidth()) { scope.launch { story.setup(i) } }
            }
            Quiet("Look again") { scope.launch { story.loadDesk() } }
        }
        else -> {
            Text(desk.intro, style = MaterialTheme.typography.bodyMedium, color = chrome.textMid)
            desk.people.forEach { p -> GardenRow(p, onOpen) }
            Primary("Add a person", modifier = Modifier.fillMaxWidth()) { adding = true }
            Secondary("Start from recordings", modifier = Modifier.fillMaxWidth()) { starting = true }
        }
    }
    if (starting && desk != null) {
        StartFromRecordingsSheet(story, desk, onClose = { starting = false }, onStarted = {
            starting = false
            onOpen(it)
        })
    }
    if (adding && desk != null) {
        AddPersonSheet(story, desk, onClose = { adding = false }, onAdded = {
            adding = false
            onOpen(it)
        })
    }
}

/** One person in the garden: their small tree, name, stage and next step. */
@Composable
private fun GardenRow(p: StoryDesk.PersonRow, onOpen: (String) -> Unit) {
    val chrome = LocalChrome.current
    Plate(Modifier.pressable(enabled = !p.broken) { onOpen(p.id) }) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            StoryTree(p.tree, Modifier.size(72.dp), animate = false, small = true, who = p.name)
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f)) {
                Text(p.called.ifEmpty { p.name }, style = MaterialTheme.typography.titleMedium)
                if (p.relation.isNotEmpty()) {
                    Text(p.relation, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                }
                Text(p.tree.name, style = MaterialTheme.typography.labelMedium, color = LocalAccent.current)
                Text(p.next, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                if (p.checkin.due) {
                    Text("Time to check in.", style = MaterialTheme.typography.labelSmall, color = chrome.textHi)
                }
            }
        }
    }
}

@Composable
private fun AddPersonSheet(
    story: StoryController,
    desk: StoryDesk.Desk,
    onClose: () -> Unit,
    onAdded: (String) -> Unit,
) {
    val scope = rememberCoroutineScope()
    var name by rememberSaveable { mutableStateOf("") }
    var form by rememberSaveable { mutableStateOf("other") }
    var consent by rememberSaveable { mutableStateOf("unasked") }
    var treeKind by rememberSaveable { mutableStateOf("atlas") }
    StorySheet("Add a person", onClose) {
        StoryMessage(story)
        StoryBox(story, "new-person", name, { name = it }, label = "Their name")
        Text("How might the story be told?", style = MaterialTheme.typography.labelLarge)
        StoryChips(desk.forms, form) { form = it }
        desk.forms.firstOrNull { it.id == form }?.let {
            Text(it.about, style = MaterialTheme.typography.bodySmall, color = LocalChrome.current.textMid)
        }
        Text("Are they happy to be recorded?", style = MaterialTheme.typography.labelLarge)
        StoryChips(desk.consents, consent) { consent = it }
        TreeChoice("Their story tree", desk, treeKind) { treeKind = it }
        Primary("Add", modifier = Modifier.fillMaxWidth(), enabled = name.isNotBlank()) {
            scope.launch {
                val a = story.addPerson(name.trim(), form, consent = consent, treeKind = treeKind)
                val id = StoryDesk.madeId(a.body, "person")
                if (a.ok && id.isNotEmpty()) onAdded(id)
            }
        }
    }
}

/**
 * Name, consent and the sound files. Nothing about the person is guessed from them: what
 * Atlas cannot know it asks afterwards, under "Atlas needs to know".
 */
@Composable
private fun StartFromRecordingsSheet(
    story: StoryController,
    desk: StoryDesk.Desk,
    onClose: () -> Unit,
    onStarted: (String) -> Unit,
) {
    val scope = rememberCoroutineScope()
    var name by rememberSaveable { mutableStateOf("") }
    var consent by rememberSaveable { mutableStateOf("unasked") }
    var chosen by remember { mutableStateOf<List<Uri>>(emptyList()) }
    var busy by remember { mutableStateOf(false) }
    val pick = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { uris ->
        chosen = uris
    }
    StorySheet("Start from recordings", onClose) {
        StoryMessage(story)
        StoryBox(story, "start-person", name, { name = it }, label = "Whose story is it?")
        Text("Are they happy to be recorded?", style = MaterialTheme.typography.labelLarge)
        StoryChips(desk.consents, consent) { consent = it }
        Secondary("Choose recordings", modifier = Modifier.fillMaxWidth()) {
            pick.launch(arrayOf("audio/*", "video/*"))
        }
        if (chosen.isNotEmpty()) {
            Text(
                if (chosen.size == 1) "1 recording chosen" else "${chosen.size} recordings chosen",
                style = MaterialTheme.typography.bodySmall,
                color = LocalChrome.current.textMid,
            )
        }
        Primary(
            if (busy) "Sending…" else "Start",
            modifier = Modifier.fillMaxWidth(),
            enabled = !busy && name.isNotBlank() && chosen.isNotEmpty(),
        ) {
            busy = true
            scope.launch {
                val id = story.startFromRecordings(name.trim(), consent, chosen)
                busy = false
                if (id.isNotEmpty()) onStarted(id)
            }
        }
    }
}

// ----------------------------------------------------------- shared parts ----

/** Which story tree: a group first, then one of its trees. Nothing is shown for an older PC. */
@Composable
internal fun TreeChoice(title: String, desk: StoryDesk.Desk, picked: String, onPick: (String) -> Unit) {
    if (desk.treeKinds.isEmpty()) return
    val trees = listOf(desk.fruitTrees, desk.leafyTrees).firstOrNull { list -> list.any { it.id == picked } }
    Text(title, style = MaterialTheme.typography.labelLarge)
    // a group's own id ("fruit") means "any of these", and is the first chip of its row
    StoryChips(desk.treeKinds, trees?.firstOrNull()?.id ?: picked, onPick)
    if (trees != null) StoryChips(trees, picked, onPick)
}

/** The PC's last sentence, as it came. */
@Composable
internal fun StoryMessage(story: StoryController) {
    val said by story.message.collectAsState()
    if (said.isNotEmpty()) Notice(said, onDismiss = story::clearMessage, calm = true)
}

@Composable
internal fun StoryStale(canAct: Boolean) {
    if (!canAct) {
        Text(
            "The link to your PC is down or out of date, so changes wait until it is back.",
            style = MaterialTheme.typography.bodySmall,
            color = LocalChrome.current.warnInk,
        )
    }
}

/** Opens the microphone question first when it is needed, then runs the block on a yes. */
@Composable
internal fun rememberStoryMic(story: StoryController): (() -> Unit) -> Unit {
    var waiting by remember { mutableStateOf<(() -> Unit)?>(null) }
    val ask = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { yes ->
        if (yes) waiting?.invoke()
        waiting = null
    }
    return { then ->
        if (story.hasMicPermission()) {
            then()
        } else {
            waiting = then
            ask.launch(Manifest.permission.RECORD_AUDIO)
        }
    }
}

/**
 * The talk button for one box. The sound goes to the PC, which sends back the words; they are
 * added to the box and nothing else happens. [box] is this box's own name.
 */
@Composable
internal fun StoryTalk(
    story: StoryController,
    box: String,
    onWords: (String) -> Unit,
    modifier: Modifier = Modifier,
    idle: String = "Speak instead",
    big: Boolean = false,
) {
    val dictating by story.dictating.collectAsState()
    val scope = rememberCoroutineScope()
    val withMic = rememberStoryMic(story)
    val latest = rememberUpdatedState(onWords)
    val mine = dictating.box == box
    val text = when {
        mine && dictating.listening -> "Done talking"
        mine -> "Writing it down…"
        else -> idle
    }
    val enabled = dictating.box.isEmpty() || (mine && dictating.listening)
    val press: () -> Unit = {
        if (mine) {
            story.endDictation()
        } else {
            withMic {
                scope.launch {
                    val words = story.dictate(box)
                    if (words.isNotEmpty()) latest.value(words)
                }
            }
        }
    }
    if (big) {
        Primary(text, modifier = modifier.fillMaxWidth().heightIn(min = 64.dp), enabled = enabled, onClick = press)
    } else {
        Quiet(text, modifier = modifier, enabled = enabled, onClick = press)
    }
}

/** A text box that can be typed in or talked into. */
@Composable
internal fun StoryBox(
    story: StoryController,
    box: String,
    value: String,
    onChange: (String) -> Unit,
    label: String,
    modifier: Modifier = Modifier,
    singleLine: Boolean = true,
) {
    Column(modifier.fillMaxWidth()) {
        TextInput(value = value, onValueChange = onChange, label = label, singleLine = singleLine)
        StoryTalk(story, box, onWords = { onChange(DictateWords.join(value, it)) })
    }
}

/** One choice out of a few, as wrapping chips. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun StoryChips(choices: List<StoryDesk.Choice>, picked: String, onPick: (String) -> Unit) {
    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        choices.forEach { c -> StoryChip(c.name, c.id == picked) { onPick(c.id) } }
    }
}

@Composable
internal fun StoryChip(text: String, on: Boolean, modifier: Modifier = Modifier, onClick: () -> Unit) {
    val chrome = LocalChrome.current
    val accent = LocalAccent.current
    Box(
        modifier
            .heightIn(min = 48.dp)
            .clip(LocalRadii.current.chipShape)
            .background(if (on) accent.copy(alpha = 0.2f) else chrome.surface2)
            .pressable(role = Role.RadioButton, onClick = onClick)
            .semantics { selected = on }
            .padding(horizontal = 14.dp, vertical = 8.dp),
        contentAlignment = Alignment.Center,
    ) {
        // The tick is what says "picked" when colour cannot.
        Text(if (on) "✓ $text" else text, style = MaterialTheme.typography.labelLarge, color = chrome.textHi)
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
internal fun StorySheet(title: String, onClose: () -> Unit, content: @Composable ColumnScope.() -> Unit) {
    ModalBottomSheet(
        onDismissRequest = onClose,
        sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
        containerColor = LocalChrome.current.surface1,
        contentColor = LocalChrome.current.textHi,
    ) {
        Column(
            Modifier.fillMaxWidth().verticalScroll(rememberScrollState())
                .padding(start = 16.dp, end = 16.dp, bottom = 28.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Text(title, style = MaterialTheme.typography.titleMedium)
            content()
        }
    }
}

@Composable
internal fun StoryConfirm(text: String, yes: String, onYes: () -> Unit, onClose: () -> Unit) {
    AlertDialog(
        onDismissRequest = onClose,
        text = { Text(text) },
        confirmButton = {
            TextButton(onClick = {
                onClose()
                onYes()
            }) { Text(yes) }
        },
        dismissButton = { TextButton(onClick = onClose) { Text("Cancel") } },
    )
}

/** Minutes and seconds, or hours too for a long sitting. */
internal fun storyClock(seconds: Double): String {
    val s = seconds.toLong().coerceAtLeast(0)
    val h = s / 3600
    val rest = "%02d:%02d".format((s % 3600) / 60, s % 60)
    return if (h > 0) "$h:$rest" else rest
}
