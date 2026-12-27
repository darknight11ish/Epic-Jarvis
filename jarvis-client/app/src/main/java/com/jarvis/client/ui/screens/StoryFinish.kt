package com.jarvis.client.ui.screens

import androidx.compose.ui.platform.LocalContext
import com.jarvis.client.platform.PrivateClipboard
import com.jarvis.client.ui.parts.Toggle
import com.jarvis.client.ui.parts.Section
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import kotlinx.serialization.json.put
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

/** The goal, the last check before a story counts as finished, and the finished copy. */
@Composable
internal fun StoryFinishScreen(
    story: StoryController,
    desk: StoryDesk.Desk,
    p: StoryDesk.Person,
    family: Boolean,
    onClose: () -> Unit,
    onBook: () -> Unit,
    onPrint: () -> Unit,
) {
    val scope = rememberCoroutineScope()
    val chrome = LocalChrome.current
    var check by remember { mutableStateOf<StoryDesk.FinalCheck?>(null) }
    var title by rememberSaveable(p.id) { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    Column(
        Modifier.verticalScroll(rememberScrollState()).padding(horizontal = 16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Quiet("Back to More", onClick = onClose)
        Text("Finish the story", style = MaterialTheme.typography.titleLarge)
        Secondary("See it as a book", Modifier.fillMaxWidth(), onClick = onBook)
        Text("What is it for?", style = MaterialTheme.typography.labelLarge)
        StoryChips(desk.goals, p.goal) { scope.launch { story.setProfile(p.id, goal = it) } }
        desk.goals.firstOrNull { it.id == p.goal }?.let {
            Text(it.about, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        }
        if (family) {
            // The check's rows can name what you noted to go gently with.
            Text(
                "Turn off Family is here to run the last check.",
                style = MaterialTheme.typography.bodyMedium,
                color = chrome.textMid,
            )
            return@Column
        }
        Primary("Run the last check", Modifier.fillMaxWidth(), busy = busy) {
            busy = true
            scope.launch {
                check = story.finalCheck(p.id)
                busy = false
            }
        }
        check?.let { c ->
            c.rows.forEach { r ->
                Plate {
                    Text(
                        (if (r.ok) "Done: " else if (r.must) "Still to do: " else "Worth a look: ") + r.say,
                        style = MaterialTheme.typography.bodyMedium,
                    )
                    if (!r.ok && r.todo.isNotEmpty()) Text(r.todo, style = MaterialTheme.typography.bodySmall)
                }
            }
            if (c.said.isNotEmpty()) Text(c.said, style = MaterialTheme.typography.bodyMedium)
        }
        StoryBox(story, "book-title", title, { title = it }, label = "Title for the finished copy (optional)")
        Primary("Finish", Modifier.fillMaxWidth(), enabled = check?.ready == true) {
            scope.launch { story.finish(p.id, title.trim().ifEmpty { null }) }
        }
        Secondary("Make a draft Word file", Modifier.fillMaxWidth()) {
            scope.launch { story.exportDraft(p.id, title.trim().ifEmpty { null }) }
        }
        Secondary("Print family copies", Modifier.fillMaxWidth(), onClick = onPrint)
        Gap(24)
    }
}

/** What a family book still needs before printing. Atlas orders and pays for nothing. */
@Composable
internal fun StoryPrintScreen(
    story: StoryController,
    desk: StoryDesk.Desk,
    p: StoryDesk.Person,
    family: Boolean,
    onClose: () -> Unit,
) {
    val scope = rememberCoroutineScope()
    val context = LocalContext.current
    val chrome = LocalChrome.current
    var got by remember { mutableStateOf<StoryDesk.Publish?>(null) }
    LaunchedEffect(p.id) { if (!family) got = story.publishCheck(p.id) }
    Column(
        Modifier.verticalScroll(rememberScrollState()).padding(horizontal = 16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Quiet("Back to More", onClick = onClose)
        Text("Print family copies", style = MaterialTheme.typography.titleLarge)
        if (family) {
            // The list names everyone in the book and what they said about it.
            Text("Turn off Family is here to see this.", style = MaterialTheme.typography.bodyMedium)
            return@Column
        }
        val g = got
        if (g == null) {
            Quiet("Look again") { scope.launch { got = story.publishCheck(p.id) } }
            return@Column
        }
        fun save(key: String, value: String) {
            scope.launch { story.publishSet(p.id) { put(key, value) }?.let { got = it } }
        }
        g.rows.forEach { r ->
            Plate {
                Text(
                    (if (r.ok) "Done: " else "Still to do: ") + r.say,
                    style = MaterialTheme.typography.bodyMedium,
                )
                if (!r.ok && r.todo.isNotEmpty()) Text(r.todo, style = MaterialTheme.typography.bodySmall)
            }
        }
        Text("Page size", style = MaterialTheme.typography.labelLarge)
        StoryChips(desk.printSizes, g.size) { save("size", it) }
        Text("How it is held together", style = MaterialTheme.typography.labelLarge)
        StoryChips(desk.bindings, g.binding) { save("binding", it) }
        Text("The cover picture", style = MaterialTheme.typography.labelLarge)
        StoryChips(desk.coverArtFrom, g.art) { save("art", it) }
        Text("Copies: ${g.copies}", style = MaterialTheme.typography.labelLarge)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Secondary("One fewer", enabled = g.copies > 1) {
                scope.launch { story.publishSet(p.id) { put("copies", g.copies - 1) }?.let { got = it } }
            }
            Secondary("One more") {
                scope.launch { story.publishSet(p.id) { put("copies", g.copies + 1) }?.let { got = it } }
            }
        }
        if (g.people.isNotEmpty()) {
            Section("People in it") {
                g.people.forEach { who ->
                    Text(who.name, style = MaterialTheme.typography.titleSmall)
                    StoryChips(desk.peopleAnswers, who.answer) { answer ->
                        scope.launch {
                            story.publishSet(p.id) {
                                put("name", who.name)
                                put("answer", answer)
                            }?.let { got = it }
                        }
                    }
                }
            }
        }
        g.photos.forEach { photo ->
            TickRow("Fine to print: ${photo.name}", photo.ok) { on ->
                scope.launch {
                    story.publishSet(p.id) {
                        put("photo", photo.id)
                        put("ok", on)
                    }?.let { got = it }
                }
            }
        }
        TickRow("The words are our own", g.ownWords) { on ->
            scope.launch { story.publishSet(p.id) { put("own_words", on) }?.let { got = it } }
        }
        if (g.quote.isNotEmpty()) {
            Plate {
                Text("To ask a print shop", style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                Text(g.quote, style = MaterialTheme.typography.bodyMedium)
                Quiet("Copy") { PrivateClipboard.copy(context, g.quote) }
            }
        }
        g.notices.forEach { Text(it, style = MaterialTheme.typography.bodyMedium, color = chrome.warnInk) }
        g.tips.forEach { Text(it, style = MaterialTheme.typography.bodySmall) }
        if (g.said.isNotEmpty()) Text(g.said, style = MaterialTheme.typography.bodyMedium)
        Gap(24)
    }
}

@Composable
private fun TickRow(label: String, on: Boolean, onChange: (Boolean) -> Unit) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text(label, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.weight(1f))
        Toggle(checked = on, modifier = Modifier.semantics { contentDescription = label }, onCheckedChange = onChange)
    }
}
