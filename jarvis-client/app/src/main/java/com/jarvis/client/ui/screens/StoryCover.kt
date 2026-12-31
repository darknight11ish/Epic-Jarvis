package com.jarvis.client.ui.screens

import android.content.Intent
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.jarvis.client.net.StoryDesk
import com.jarvis.client.platform.PrivateClipboard
import com.jarvis.client.story.StoryController
import com.jarvis.client.ui.parts.Gap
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

/** The colours each palette name stands for, to show them. The words come from the PC. */
private val SWATCHES = mapOf(
    "earth" to listOf(0xFFC68E3F, 0xFFA8553B, 0xFF77803F, 0xFFF1E6CF),
    "sea" to listOf(0xFF17606B, 0xFF52697F, 0xFFEFF5F4, 0xFFD6C29A),
    "sun" to listOf(0xFFE5A52D, 0xFFE18D7A, 0xFF8A5A3B),
    "night" to listOf(0xFF1B2450, 0xFF35373D, 0xFFF2A950),
    "garden" to listOf(0xFF4E8A45, 0xFFD9758A, 0xFFF6DF79),
    "faded" to listOf(0xFF8A6A45, 0xFFEADFC3, 0xFF8FA6BC),
    "bold" to listOf(0xFFD7322B, 0xFF1B3F8F, 0xFFF7F2E7),
)

/** The typed answer that goes with a row of choices, if the person wants their own words. */
private val OWN = mapOf("feeling" to "own_feeling", "look" to "own_look", "colours" to "own_colours")

/**
 * A book cover the story's own teller would choose: one plain question at a time, then the
 * prompt they can change and copy. Atlas sends it nowhere; copying or sharing is their tap.
 */
@Composable
internal fun StoryCoverScreen(
    story: StoryController,
    desk: StoryDesk.Desk,
    p: StoryDesk.Person,
    family: Boolean,
    onClose: () -> Unit,
) {
    val chrome = LocalChrome.current
    // The PC's questions, then the shape and layout, then the words on the cover.
    val pages = desk.coverQuestions.map { it.id } + listOf("shape", "place", "words", "prompt")
    var step by rememberSaveable(p.id) { mutableIntStateOf(0) }
    val here = pages[step.coerceIn(0, pages.size - 1)]
    val question = desk.coverQuestions.firstOrNull { it.id == here }
    if (step > 0) BackHandler { step-- }

    Column(
        Modifier.verticalScroll(rememberScrollState()).padding(horizontal = 16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Quiet("Back to More", onClick = onClose)
        Text("Book cover", style = MaterialTheme.typography.titleLarge)
        Text(
            "Step ${step + 1} of ${pages.size}. Skip anything you like.",
            style = MaterialTheme.typography.labelSmall,
            color = chrome.textLo,
        )
        when (here) {
            "words" -> {
                Text("What words go on the cover?", style = MaterialTheme.typography.headlineSmall)
                CoverText(story, p, "title", "Title")
                CoverText(story, p, "subtitle", "Subtitle")
                CoverText(story, p, "author", "Name at the bottom")
            }
            "prompt" -> CoverResult(story, p, family)
            "shape", "place" -> {
                Text(
                    if (here == "shape") "What shape is it for?" else "Where should the picture sit?",
                    style = MaterialTheme.typography.headlineSmall,
                )
                CoverChoices(story, desk, p, here)
            }
            else -> {
                Text(question?.ask.orEmpty(), style = MaterialTheme.typography.headlineSmall)
                Text(question?.why.orEmpty(), style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                if (desk.coverChoices.containsKey(here)) {
                    CoverChoices(story, desk, p, here)
                    OWN[here]?.let { CoverText(story, p, it, "Or in your own words") }
                } else {
                    if (here == "picture") StoryPictures(story, p)
                    var typed by rememberSaveable(p.id, here) { mutableStateOf("") }
                    CoverText(story, p, here, "Your answer") { typed = it }
                    if (here == "picture") CoverIdeasBlock(story, p, typed)
                }
            }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Secondary("Before", enabled = step > 0) { step-- }
            if (step < pages.size - 1) Primary("Next") { step++ }
        }
        Gap(24)
    }
}

/** One typed answer: saved when the person presses Save under it. */
@Composable
private fun CoverText(
    story: StoryController,
    p: StoryDesk.Person,
    key: String,
    label: String,
    onTyped: (String) -> Unit = {},
) {
    val scope = rememberCoroutineScope()
    val kept = p.cover[key].orEmpty()
    var value by rememberSaveable(p.id, key, kept) { mutableStateOf(kept) }
    LaunchedEffect(value) { onTyped(value) }
    StoryBox(story, "cover-$key", value, { value = it }, label = label, singleLine = false)
    if (value != kept) {
        Primary("Save this", Modifier.fillMaxWidth()) {
            scope.launch { story.saveCover(p.id, mapOf(key to value.trim())) }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun CoverChoices(story: StoryController, desk: StoryDesk.Desk, p: StoryDesk.Person, key: String) {
    val scope = rememberCoroutineScope()
    val chrome = LocalChrome.current
    val picked = p.cover[key].orEmpty()
    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        desk.coverChoices[key].orEmpty().forEach { c ->
            val on = c.id == picked
            Column(
                Modifier
                    .border(
                        if (on) 2.dp else 1.dp,
                        if (on) LocalAccent.current else chrome.hairline,
                        LocalRadii.current.cardShape,
                    )
                    .pressable { scope.launch { story.saveCover(p.id, mapOf(key to if (on) "" else c.id)) } }
                    .padding(10.dp),
            ) {
                val colours = if (key == "colours") SWATCHES[c.id] else null
                if (colours != null) {
                    Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                        colours.forEach { Box(Modifier.size(22.dp).background(Color(it))) }
                    }
                }
                Text(if (on) "✓ ${c.name}" else c.name, style = MaterialTheme.typography.labelLarge)
            }
        }
    }
}

/** Things that keep coming back in their own story, to tap into the picture answer. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun StoryPictures(story: StoryController, p: StoryDesk.Person) {
    if (p.pictures.isEmpty()) return
    val scope = rememberCoroutineScope()
    Text("From their own stories", style = MaterialTheme.typography.labelLarge)
    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        p.pictures.forEach { pic ->
            StoryChip("${pic.words} (${pic.from})", p.cover["picture"] == pic.words) {
                scope.launch { story.saveCover(p.id, mapOf("picture" to pic.words)) }
            }
        }
    }
}

@Composable
private fun CoverIdeasBlock(story: StoryController, p: StoryDesk.Person, typed: String) {
    val scope = rememberCoroutineScope()
    var got by remember { mutableStateOf<StoryDesk.CoverIdeas?>(null) }
    var busy by remember { mutableStateOf(false) }
    Secondary("Give me three ideas", Modifier.fillMaxWidth(), busy = busy) {
        busy = true
        scope.launch {
            // The ideas are made from the saved answer, so what is typed is saved first.
            val words = typed.trim()
            if (words.isNotEmpty() && words != p.cover["picture"].orEmpty()) {
                story.saveCover(p.id, mapOf("picture" to words))
            }
            got = story.coverIdeas(p.id)
            busy = false
        }
    }
    got?.let { g ->
        g.scenes.forEach { s ->
            Plate {
                Text(s.name, style = MaterialTheme.typography.titleSmall)
                Text(s.scene, style = MaterialTheme.typography.bodyMedium)
                Text(s.why, style = MaterialTheme.typography.bodySmall, color = LocalChrome.current.textMid)
                Quiet(if (p.cover["scene"] == s.scene) "✓ Picked" else "Use this one") {
                    scope.launch { story.saveCover(p.id, mapOf("scene" to s.scene)) }
                }
            }
        }
        if (g.said.isNotEmpty()) Text(g.said, style = MaterialTheme.typography.bodySmall)
    }
    if (!p.cover["scene"].isNullOrEmpty()) CoverText(story, p, "scene", "The picture, in words you can change")
}

@Composable
private fun CoverResult(story: StoryController, p: StoryDesk.Person, family: Boolean) {
    val scope = rememberCoroutineScope()
    val context = LocalContext.current
    val chrome = LocalChrome.current
    var got by remember { mutableStateOf<StoryDesk.CoverPrompt?>(null) }
    // The person's edits stay here and nowhere else.
    var text by rememberSaveable(p.id) { mutableStateOf("") }
    var plain by rememberSaveable(p.id) { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    val add = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) scope.launch { story.addFile(p.id, uri, intoFiles = true) }
    }
    Primary(
        if (text.isEmpty()) "Put the prompt together" else "Make it again from my answers",
        Modifier.fillMaxWidth(),
        busy = busy,
    ) {
        busy = true
        scope.launch {
            story.coverPrompt(p.id)?.let {
                got = it
                text = it.prompt
                plain = it.plain
            }
            busy = false
        }
    }
    if (text.isEmpty()) return
    TextInput(
        value = text,
        onValueChange = { text = it },
        label = "Your prompt. Change any word.",
        singleLine = false,
        maxLines = 24,
    )
    // What to look at, and who will read it, both before the Copy button.
    got?.let { g ->
        StoryDesk.looks(g, family).forEach {
            Text(it, style = MaterialTheme.typography.bodyMedium, color = chrome.warnInk)
        }
    }
    Text(
        got?.sent ?: "Atlas does not send this anywhere. Whoever you paste it to can read it.",
        style = MaterialTheme.typography.bodyMedium,
    )
    Primary("Copy", Modifier.fillMaxWidth()) { PrivateClipboard.copy(context, text) }
    Secondary("Share", Modifier.fillMaxWidth()) {
        val intent = Intent(Intent.ACTION_SEND).apply {
            type = "text/plain"
            putExtra(Intent.EXTRA_TEXT, text)
        }
        context.startActivity(Intent.createChooser(intent, null))
    }
    Secondary("Copy without any lettering", Modifier.fillMaxWidth()) { PrivateClipboard.copy(context, plain) }
    got?.let { g ->
        if (g.said.isNotEmpty()) Text(g.said, style = MaterialTheme.typography.bodySmall)
        if (g.next.isNotEmpty()) Text("Then, one change at a time", style = MaterialTheme.typography.titleSmall)
        g.next.forEach { line ->
            Plate {
                Text(line, style = MaterialTheme.typography.bodyMedium)
                Quiet("Copy") { PrivateClipboard.copy(context, line) }
            }
        }
        g.how.forEach { Text(it, style = MaterialTheme.typography.bodyMedium) }
    }
    Secondary("Add a finished picture to their files", Modifier.fillMaxWidth()) { add.launch(arrayOf("image/*")) }
}
