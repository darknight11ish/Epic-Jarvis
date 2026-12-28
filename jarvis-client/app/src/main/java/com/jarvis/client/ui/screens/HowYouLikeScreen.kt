package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.jarvis.client.offline.HowYouLike
import com.jarvis.client.offline.HowYouLikeAndroid
import com.jarvis.client.offline.MyDay
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.TextInput
import com.jarvis.client.ui.theme.LocalChrome
import java.time.LocalDate

/**
 * "How you like your phone" (offline/HowYouLike.kt): everything kept, each
 * line changeable and deletable. The switches live where they always did, and
 * this screen only links to them.
 */
@Composable
fun HowYouLikeScreen(
    onBack: () -> Unit,
    onOpenLocalAi: () -> Unit,
    onOpenHomeScreen: () -> Unit,
    onOpenSecurity: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val context = LocalContext.current
    val chrome = LocalChrome.current
    val changes by HowYouLikeAndroid.changes.collectAsState()
    val book = remember(context) { HowYouLikeAndroid.book(context) }
    val data = remember(changes) { book.data() }
    var name by rememberSaveable(data.name) { mutableStateOf(data.name) }
    var added by rememberSaveable { mutableStateOf("") }
    var note by rememberSaveable { mutableStateOf("") }
    // Forgetting asks first, as it does for what Atlas remembers on a PC.
    var confirm by remember { mutableStateOf<Pair<String, () -> Unit>?>(null) }
    confirm?.let { (question, yes) -> StoryConfirm(question, "Delete", yes) { confirm = null } }

    Column(modifier.fillMaxSize().imePadding()) {
        TopBar("How you like your phone", onBack, subtitle = "Kept on this phone. Used by the phone's own model.")
        Column(Modifier.verticalScroll(rememberScrollState()).padding(16.dp)) {
            Text("How long should answers be?", style = MaterialTheme.typography.titleMedium, color = chrome.textHi)
            Gap(6)
            for (length in HowYouLike.Length.entries) {
                val pick = { book.update { it.copy(length = length) } }
                if (data.length == length) Primary(length.label, modifier = Modifier.fillMaxWidth(), onClick = pick)
                else Secondary(length.label, modifier = Modifier.fillMaxWidth(), onClick = pick)
                Gap(4)
            }
            Gap(12)
            Text("How should Atlas sound?", style = MaterialTheme.typography.titleMedium, color = chrome.textHi)
            Gap(6)
            for (tone in HowYouLike.Tone.entries) {
                val pick = { book.update { it.copy(tone = tone) } }
                if (data.tone == tone) Primary(tone.label, modifier = Modifier.fillMaxWidth(), onClick = pick)
                else Secondary(tone.label, modifier = Modifier.fillMaxWidth(), onClick = pick)
                Gap(4)
            }
            Gap(12)
            TextInput(
                value = name,
                onValueChange = { name = it.take(HowYouLike.MAX_NAME) },
                label = "What should Atlas call you?",
            )
            if (name.trim() != data.name) {
                Gap(6)
                Secondary("Save name", modifier = Modifier.fillMaxWidth()) {
                    book.update { it.copy(name = name.trim()) }
                }
            }
            Gap(20)
            Text("In your own words", style = MaterialTheme.typography.titleMedium, color = chrome.textHi)
            Gap(4)
            Text(
                "Saying \"I prefer short answers\" or \"from now on...\" in chat adds a line here.",
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textMid,
            )
            Gap(8)
            for (line in data.lines) {
                Plate {
                    Text(line.text, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                    Text("Added ${line.date}", style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                    Quiet("Delete") {
                        confirm = "Forget \"${line.text}\"? This cannot be undone." to {
                            book.update { d -> d.copy(lines = d.lines.filterNot { it.id == line.id }) }
                        }
                    }
                }
                Gap(6)
            }
            TextInput(value = added, onValueChange = { added = it.take(HowYouLike.MAX_CHARS) }, label = "Add your own")
            Gap(6)
            Secondary("Add", modifier = Modifier.fillMaxWidth(), enabled = added.isNotBlank()) {
                // The same check as a chat sentence: nothing about health, money or passwords.
                val said = HowYouLike.read("remember that i prefer " + added.trim())
                if (said == HowYouLike.Said.Sensitive) {
                    note = HowYouLike.SENSITIVE_LINE
                } else if (data.lines.size >= HowYouLike.MAX_LINES) {
                    note = HowYouLike.FULL_LINE
                } else {
                    val line = HowYouLike.Line(MyDay.newId(), added.trim(), LocalDate.now().toString())
                    book.update { it.copy(lines = it.lines + line) }
                    added = ""
                    note = ""
                }
            }
            if (note.isNotEmpty()) {
                Gap(6)
                Text(note, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            }
            if (data != HowYouLike.Data()) {
                Gap(6)
                Quiet("Delete everything on this screen") {
                    confirm = "Forget everything on this screen? This cannot be undone." to {
                        book.update { HowYouLike.Data() }
                    }
                }
            }
            Gap(20)
            Text("Switches", style = MaterialTheme.typography.titleMedium, color = chrome.textHi)
            Gap(6)
            Secondary("Phone model, speech and Offline", modifier = Modifier.fillMaxWidth(), onClick = onOpenLocalAi)
            Gap(4)
            Secondary("Home screen", modifier = Modifier.fillMaxWidth(), onClick = onOpenHomeScreen)
            Gap(4)
            Secondary("App lock and lock screen", modifier = Modifier.fillMaxWidth(), onClick = onOpenSecurity)
            Gap(24)
        }
    }
}
