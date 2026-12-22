package com.jarvis.client.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.AnswerButtons
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.NeedsInput
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/**
 * The QUESTION CARD (2026-12-21, the owner's "question cards like Claude's";
 * the desktop draws the same in answer-buttons.js). The question as a heading,
 * each choice with its description under it, a "Type your answer" line, then
 * Skip and a tick that sends. Picking only SELECTS: nothing is sent until the
 * tick, and what is sent is only words the owner could have typed - it never
 * approves anything, and anything it leads to still raises its own card.
 */
@Composable
internal fun QuestionCard(
    buttons: AnswerButtons.Buttons,
    onWords: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    val chrome = LocalChrome.current
    // [label, description, words]
    val options: List<Triple<String, String, String>> = when (buttons) {
        is AnswerButtons.Buttons.Choices -> buttons.options.mapIndexed { i, o ->
            Triple(
                if (i == buttons.pick) AnswerButtons.PICK_MARK + o else o,
                buttons.descriptions.getOrElse(i) { "" },
                o,
            )
        }
        is AnswerButtons.Buttons.Confirm -> listOf(
            Triple(buttons.yes, "Anything it starts still asks first.", buttons.sendYes),
            Triple(buttons.no, "", buttons.sendNo),
        )
        is AnswerButtons.Buttons.Number -> emptyList()
    }
    val multi = (buttons as? AnswerButtons.Buttons.Choices)?.multi == true
    val typable = (buttons as? AnswerButtons.Buttons.Choices)?.other
    var picked by remember(buttons) { mutableStateOf(setOf<Int>()) }
    var typed by remember(buttons) { mutableStateOf("") }
    var position by remember(buttons) {
        mutableFloatStateOf(((buttons as? AnswerButtons.Buttons.Number)?.value ?: 0).toFloat())
    }
    val words: String = when (buttons) {
        is AnswerButtons.Buttons.Number -> AnswerButtons.snap(buttons, position).toString()
        else -> {
            val chosen = options.filterIndexed { i, _ -> i in picked }.map { it.third }
            val own = typed.trim()
            if (multi) (chosen + listOfNotNull(own.ifEmpty { null })).joinToString(", ")
            else own.ifEmpty { chosen.firstOrNull().orEmpty() }
        }
    }

    Column(modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        buttons.question?.let {
            Text(it, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
        }
        options.forEachIndexed { i, (label, desc, _) ->
            val on = i in picked
            Column(
                Modifier
                    .fillMaxWidth()
                    .border(
                        BorderStroke(if (on) 2.dp else 1.dp, if (on) chrome.textHi else chrome.textLo),
                        RoundedCornerShape(10.dp),
                    )
                    .clickable(role = if (multi) Role.Checkbox else Role.RadioButton) {
                        picked = when {
                            on -> picked - i
                            multi -> picked + i
                            else -> setOf(i).also { typed = "" }
                        }
                    }
                    .padding(horizontal = 12.dp, vertical = 10.dp),
            ) {
                Text(
                    (if (on) "\u2713 " else "") + label,
                    style = MaterialTheme.typography.bodyMedium,
                    color = chrome.textHi,
                )
                if (desc.isNotEmpty()) {
                    Text(desc, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                }
            }
        }
        if (buttons is AnswerButtons.Buttons.Number) {
            Slider(
                value = position,
                onValueChange = { position = it },
                valueRange = buttons.min.toFloat()..buttons.max.toFloat(),
                steps = buttons.stops,
                modifier = Modifier.semantics {
                    contentDescription = "Pick a number from ${buttons.min} to ${buttons.max}"
                },
            )
            Text(words, style = MaterialTheme.typography.titleMedium, color = chrome.textHi)
        }
        if (typable != null) {
            OutlinedTextField(
                value = typed,
                onValueChange = {
                    typed = it.take(300)
                    if (!multi && it.isNotBlank()) picked = emptySet()
                },
                placeholder = { Text(typable) },
                singleLine = true,
                modifier = Modifier.fillMaxWidth().semantics { contentDescription = typable },
            )
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End, verticalAlignment = Alignment.CenterVertically) {
            Quiet("Skip", color = chrome.textMid, onClick = { onWords(AnswerButtons.SKIP_WORDS) })
            Quiet(
                "\u2713 Send",
                enabled = words.isNotEmpty(),
                onClick = { if (words.isNotEmpty()) onWords(words) },
            )
        }
    }
}

/**
 * "Needs input" ([NeedsInput], `GET /api/needs-input`): the chats where Atlas
 * asked something and is waiting, each with its question card. Answering one
 * carries that chat on and sends the words ([onAnswer] returns why not, or null).
 */
@Composable
internal fun NeedsInputSection(onAnswer: suspend (String, String) -> String?) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var reads by remember { mutableStateOf(0) }
    var view by remember { mutableStateOf<NeedsInput.View?>(null) }
    var said by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(reads) {
        when (val r = JarvisRuntime.needsInput()) {
            is ApiResult.Ok -> view = NeedsInput.view(r.value)
            // An older PC, or no link: nothing is shown rather than an error on every visit.
            is ApiResult.Failed -> view = null
        }
    }
    val v = view ?: return
    if (v.items.isEmpty()) return
    Section(NeedsInput.TITLE, trailing = { Quiet("Refresh", onClick = { reads += 1 }) }) {
        Text(NeedsInput.NOTE, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        v.items.forEach { item ->
            Gap(8)
            Plate {
                Text(item.title, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
                Gap(4)
                QuestionCard(item.buttons, onWords = { words ->
                    scope.launch {
                        said = onAnswer(item.id, words)
                        if (said == null) reads += 1
                    }
                })
            }
        }
        said?.let {
            Gap(4)
            Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.warnInk)
        }
    }
}
