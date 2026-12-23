package com.jarvis.client.ui.parts

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.ui.theme.LocalChrome
import com.jarvis.client.voice.Dictated
import com.jarvis.client.voice.TapWords
import kotlinx.coroutines.launch

/**
 * The words of the last dictation, each one a button: tap a wrong one and pick
 * or type the right word. The box changes at once and the PC is told about that
 * one word. Nothing is sent to Atlas: Send is still the owner's tap.
 *
 * Gone when an older PC sends no words, after "Done", and once the dictated
 * words are no longer in [box].
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun HeardWordsStrip(heard: Dictated.Words?, box: String, onBox: (String) -> Unit) {
    if (heard == null || heard.words.isEmpty()) return
    var rows by remember(heard) { mutableStateOf(heard.words) }
    var open by remember(heard) { mutableStateOf(-1) }
    var typed by remember(heard) { mutableStateOf("") }
    var note by remember(heard) { mutableStateOf<String?>(null) }
    var done by remember(heard) { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    val chrome = LocalChrome.current
    val shown = TapWords.rebuild(heard.lead, rows).trim()
    // Not yet in the box on the first frame after dictating, so only hidden.
    if (done || !box.contains(shown)) return

    fun pick(index: Int, choice: String, always: Boolean) {
        val row = rows[index]
        val change = TapWords.change(row, choice, always)
        open = -1
        note = null
        if (choice.isNotEmpty() && choice != row.w) {
            val next = rows.toMutableList().also { it[index] = TapWords.picked(row, choice) }
            val changed = TapWords.swap(box, shown, TapWords.rebuild(heard.lead, next).trim()) ?: return
            rows = next
            onBox(changed)
        }
        if (change != null) {
            scope.launch {
                JarvisRuntime.voiceFix(change.body())?.let { note = TapWords.UNSAVED + it }
            }
        }
    }

    Column(Modifier.fillMaxWidth()) {
        Text(TapWords.HINT, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
        FlowRow {
            rows.forEachIndexed { i, row ->
                Quiet(
                    if (row.was.isEmpty()) row.w else "${row.w} *",
                    color = if (row.was.isEmpty()) chrome.textHi else null,
                    modifier = Modifier.semantics {
                        contentDescription = if (row.was.isEmpty()) {
                            "Fix the word ${row.w}"
                        } else {
                            "Fix the word ${row.w}, changed from ${row.was}"
                        }
                    },
                    onClick = {
                        open = if (open == i) -1 else i
                        typed = row.w
                    },
                )
            }
            Quiet("Done", color = chrome.textLo, onClick = { done = true })
        }
        if (open in rows.indices) {
            val index = open
            val row = rows[index]
            FlowRow {
                (listOf(row.was) + row.suggest).distinct()
                    .filter { it.isNotEmpty() && it != row.w }
                    .forEach { choice ->
                        Quiet(if (choice == row.was) "Undo: $choice" else choice,
                            onClick = { pick(index, choice, false) })
                    }
            }
            OutlinedTextField(
                value = typed,
                onValueChange = { typed = it.take(60) },
                singleLine = true,
                label = { Text("Instead of ${row.w}") },
                modifier = Modifier.fillMaxWidth(),
            )
            Row {
                Quiet("Use it", onClick = { pick(index, typed.trim(), false) })
                Quiet("Always write it this way", onClick = { pick(index, typed.trim(), true) })
            }
        }
        note?.let {
            Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.warnInk)
        }
    }
}
