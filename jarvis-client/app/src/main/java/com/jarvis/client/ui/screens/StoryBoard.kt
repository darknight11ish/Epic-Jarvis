package com.jarvis.client.ui.screens

import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.horizontalScroll
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.semantics.CustomAccessibilityAction
import androidx.compose.ui.semantics.customActions
import androidx.compose.ui.semantics.semantics
import com.jarvis.client.ui.parts.DictateWords
import com.jarvis.client.ui.parts.TextInput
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

/** The brainstorming board, one column at a time. */
@Composable
internal fun StoryBoardTab(story: StoryController, desk: StoryDesk.Desk, p: StoryDesk.Person, family: Boolean) {
    val scope = rememberCoroutineScope()
    val chrome = LocalChrome.current
    val columns = desk.columns
    var col by rememberSaveable(p.id) { mutableStateOf("idea") }
    var words by rememberSaveable(p.id) { mutableStateOf("") }
    var tag by rememberSaveable(p.id) { mutableStateOf("moment") }
    var whose by rememberSaveable(p.id) { mutableStateOf("me") }
    var open by remember { mutableStateOf<StoryDesk.Card?>(null) }
    var sheet by rememberSaveable { mutableStateOf("") }
    val cards = p.board.filter { it.col == col }

    fun move(card: StoryDesk.Card, step: Int) {
        val i = columns.indexOfFirst { it.id == card.col } + step
        val to = columns.getOrNull(i) ?: return
        scope.launch { story.saveCard(p.id, card.id, col = to.id) }
    }

    Column(Modifier.padding(horizontal = 16.dp)) {
        Row(
            Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            columns.forEach { c ->
                StoryChip("${c.name} ${p.board.count { it.col == c.id }}", c.id == col) { col = c.id }
            }
        }
        Column(
            Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(top = 8.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            if (cards.isEmpty()) {
                Text("Nothing here yet.", style = MaterialTheme.typography.bodyMedium, color = chrome.textLo)
            }
            cards.forEach { card ->
                val latest by rememberUpdatedState(card)
                Plate(
                    Modifier
                        .pointerInput(card.id) {
                            var moved = 0f
                            detectHorizontalDragGestures(
                                onDragStart = { moved = 0f },
                                onDragEnd = {
                                    if (moved > 120) move(latest, 1)
                                    if (moved < -120) move(latest, -1)
                                },
                            ) { _, drag -> moved += drag }
                        }
                        .semantics {
                            customActions = listOf(
                                CustomAccessibilityAction("Move to the next column") { move(card, 1); true },
                                CustomAccessibilityAction("Move to the column before") { move(card, -1); true },
                            )
                        },
                ) {
                    Text(card.text, style = MaterialTheme.typography.bodyLarge)
                    val kind = desk.tags.firstOrNull { it.id == card.tag }?.name.orEmpty()
                    Text(
                        "$kind - " + if (card.by == "them") "their idea" else "your idea",
                        style = MaterialTheme.typography.labelSmall,
                        color = chrome.textLo,
                    )
                    Quiet("Move or change") { open = card }
                }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Secondary("Think with me") { sheet = "spark" }
                Secondary("Plan a sitting") { sheet = "plan" }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                if (!family) Secondary("How do I bring this up?") { sheet = "prepare" }
                Secondary("The guide") { sheet = "guide" }
            }
            Gap()
        }
        // Adding is by voice first, typing second.
        StoryTalk(story, "card", { words = DictateWords.join(words, it) }, idle = "Say an idea", big = true)
        TextInput(
            value = words,
            onValueChange = { words = it },
            placeholder = "or type it",
            singleLine = false,
            maxLines = 3,
        )
        if (words.isNotBlank()) {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                StoryChip("My idea", whose == "me") { whose = "me" }
                StoryChip("Their idea", whose == "them") { whose = "them" }
            }
            Row(
                Modifier.horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                desk.tags.forEach { t -> StoryChip(t.name, t.id == tag) { tag = t.id } }
            }
            Primary("Put it on the board", Modifier.fillMaxWidth()) {
                scope.launch {
                    if (story.saveCard(p.id, text = words.trim(), col = col, tag = tag, by = whose).ok) words = ""
                }
            }
        }
        Gap(6)
    }

    open?.let { card -> CardSheet(story, desk, p, card) { open = null } }
    when (sheet) {
        "spark" -> SparkSheet(story, p, col) { sheet = "" }
        "plan" -> PlanSheet(story, desk, p) { sheet = "" }
        "prepare" -> PrepareSheet(story, p) { sheet = "" }
        "guide" -> StorySheet("The guide", { sheet = "" }) {
            desk.guide.forEach { part ->
                Text(part.title, style = MaterialTheme.typography.titleSmall)
                part.lines.forEach { Text(it, style = MaterialTheme.typography.bodyMedium) }
            }
        }
    }
}

@Composable
private fun CardSheet(
    story: StoryController,
    desk: StoryDesk.Desk,
    p: StoryDesk.Person,
    card: StoryDesk.Card,
    onClose: () -> Unit,
) {
    val scope = rememberCoroutineScope()
    var text by rememberSaveable(card.id) { mutableStateOf(card.text) }
    StorySheet("This card", onClose) {
        StoryMessage(story)
        StoryBox(story, "card-edit", text, { text = it }, label = "Words", singleLine = false)
        Text("Move it to", style = MaterialTheme.typography.labelLarge)
        StoryChips(desk.columns, card.col) { to ->
            scope.launch { if (story.saveCard(p.id, card.id, col = to).ok) onClose() }
        }
        Primary("Save", Modifier.fillMaxWidth(), enabled = text.isNotBlank()) {
            scope.launch { if (story.saveCard(p.id, card.id, text = text.trim()).ok) onClose() }
        }
        Quiet("Remove this card", color = LocalChrome.current.badInk) {
            scope.launch { if (story.removeCard(p.id, card.id).ok) onClose() }
        }
    }
}

/** A help-line message is shown calmly and first, above everything else. */
@Composable
private fun HelpText(help: String) {
    if (help.isEmpty()) return
    Plate(outline = LocalChrome.current.textHi) {
        Text(help, style = MaterialTheme.typography.titleMedium)
    }
}

@Composable
private fun SparkSheet(story: StoryController, p: StoryDesk.Person, col: String, onClose: () -> Unit) {
    val scope = rememberCoroutineScope()
    var got by remember { mutableStateOf<StoryDesk.Sparked?>(null) }
    var busy by remember { mutableStateOf(false) }
    fun go(cards: List<String>) {
        busy = true
        scope.launch {
            got = story.spark(p.id, cards)
            busy = false
        }
    }
    StorySheet("Think with me", onClose) {
        StoryMessage(story)
        Primary("About the whole board", Modifier.fillMaxWidth(), busy = busy) { go(emptyList()) }
        val here = p.board.filter { it.col == col }.map { it.id }
        Secondary("About this column", Modifier.fillMaxWidth(), enabled = here.isNotEmpty() && !busy) { go(here) }
        got?.let { s ->
            HelpText(s.help)
            s.questions.forEach { Plate { Text(it, style = MaterialTheme.typography.bodyLarge) } }
            s.together.forEach { t ->
                val names = t.cards.map { id -> p.board.firstOrNull { it.id == id }?.text ?: id }
                Text(
                    "These might belong together: ${names.joinToString(" + ")}. ${t.why}",
                    style = MaterialTheme.typography.bodyMedium,
                )
            }
            s.angle?.let {
                Text("A way in: ${it.name}. ${it.about} ${it.why}", style = MaterialTheme.typography.bodyMedium)
            }
            if (s.said.isNotEmpty()) Text(s.said, style = MaterialTheme.typography.bodySmall)
        }
    }
}

@Composable
private fun PlanSheet(story: StoryController, desk: StoryDesk.Desk, p: StoryDesk.Person, onClose: () -> Unit) {
    val scope = rememberCoroutineScope()
    var got by remember { mutableStateOf<StoryDesk.Plan?>(null) }
    var went by rememberSaveable { mutableStateOf("") }
    val busy by story.busy.collectAsState()
    StorySheet("Plan a sitting", onClose) {
        StoryMessage(story)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Secondary("20 minutes", enabled = !busy) { scope.launch { got = story.plan(p.id, 20) } }
            Secondary("45 minutes", enabled = !busy) { scope.launch { got = story.plan(p.id, 45) } }
        }
        got?.let { plan ->
            plan.steps.forEach { s ->
                Text(s.title, style = MaterialTheme.typography.titleSmall)
                s.lines.forEach { Text(it, style = MaterialTheme.typography.bodyLarge) }
            }
            if (plan.said.isNotEmpty()) Text(plan.said, style = MaterialTheme.typography.bodySmall)
        }
        Text("Afterwards: how did it go?", style = MaterialTheme.typography.labelLarge)
        StoryChips(desk.went, went) {
            went = it
            scope.launch { story.addSitting(p.id, it) }
        }
    }
}

@Composable
private fun PrepareSheet(story: StoryController, p: StoryDesk.Person, onClose: () -> Unit) {
    val scope = rememberCoroutineScope()
    var topic by rememberSaveable { mutableStateOf("") }
    var tender by rememberSaveable { mutableStateOf(false) }
    var got by remember { mutableStateOf<StoryDesk.Prepared?>(null) }
    var busy by remember { mutableStateOf(false) }
    StorySheet("How do I bring this up?", onClose) {
        StoryMessage(story)
        StoryBox(story, "topic", topic, { topic = it }, label = "What would you like to ask about?")
        StoryChip("It is a tender subject", tender) { tender = !tender }
        Primary("Help me ask", Modifier.fillMaxWidth(), busy = busy, enabled = topic.isNotBlank()) {
            busy = true
            scope.launch {
                got = story.prepare(p.id, topic.trim(), tender)
                busy = false
            }
        }
        got?.let { r ->
            HelpText(r.help)
            if (r.first.isNotEmpty()) {
                Text("First", style = MaterialTheme.typography.titleSmall)
                Text(r.first, style = MaterialTheme.typography.bodyLarge)
            }
            listOf("Easy questions" to r.easy, "If they want to go on" to r.deeper).forEach { (title, lines) ->
                if (lines.isNotEmpty()) {
                    Text(title, style = MaterialTheme.typography.titleSmall)
                    lines.forEach { Text(it, style = MaterialTheme.typography.bodyLarge) }
                }
            }
            if (r.wayOut.isNotEmpty()) {
                Text("A way out", style = MaterialTheme.typography.titleSmall)
                Text(r.wayOut, style = MaterialTheme.typography.bodyLarge)
            }
            if (r.said.isNotEmpty()) Text(r.said, style = MaterialTheme.typography.bodySmall)
        }
    }
}
