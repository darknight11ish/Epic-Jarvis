package com.jarvis.client.ui.parts

import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import com.jarvis.client.net.ScreenText
import com.jarvis.client.ui.theme.LocalChrome

/** The card's fixed words, here so the tests can read them. */
object ScreenOutlineWords {
    const val SHOW = "Show what Atlas sees"
    const val HIDE = "Hide what Atlas sees"
    const val PRESS = "You can press"
    const val SWITCHES = "Switches"
    const val BOXES = "You can type in"
    const val TEXT = "Words on the screen"
    const val NOTHING_PRESSED =
        "This only shows the screen. Atlas presses things through App control in Settings, " +
            "one approved step at a time."

    fun unnamed(n: Int): String =
        if (n == 1) "1 more thing has no name Atlas can read." else "$n more things have no name Atlas can read."

    fun passwordBoxes(n: Int): String =
        if (n == 1) "1 password or card box was left out." else "$n password or card boxes were left out."

    /** One row: "3  Wi-Fi: on". */
    fun row(i: ScreenText.Item): String {
        val state = if (i.state.isEmpty()) "" else ": ${i.state}"
        val greyed = if (i.greyed) " (greyed out)" else ""
        return "${i.n}  ${i.label}$state$greyed"
    }
}

/**
 * "Show what Atlas sees" under the "Looked at" chip (the owner's pick of
 * 2026-12-26, "make any screen clear"): the held look sorted into what can be
 * pressed, switched and typed in, and the words. Closed until tapped, so
 * another app's words are never on Home unasked. Nothing here presses
 * anything, and nothing is stored: it goes when the look goes.
 */
@Composable
fun ScreenOutlineCard(outline: ScreenText.Outline, modifier: Modifier = Modifier) {
    val chrome = LocalChrome.current
    var open by remember(outline) { mutableStateOf(false) }
    Quiet(if (open) ScreenOutlineWords.HIDE else ScreenOutlineWords.SHOW) { open = !open }
    if (!open) return
    Column(
        modifier
            .fillMaxWidth()
            .border(1.dp, chrome.hairline, RoundedCornerShape(8.dp))
            .heightIn(max = 280.dp)
            .verticalScroll(rememberScrollState())
            .padding(12.dp),
    ) {
        Section(ScreenOutlineWords.PRESS, outline.of(ScreenText.Kind.PRESS).map(ScreenOutlineWords::row))
        Section(ScreenOutlineWords.SWITCHES, outline.of(ScreenText.Kind.SWITCH).map(ScreenOutlineWords::row))
        Section(ScreenOutlineWords.BOXES, outline.of(ScreenText.Kind.BOX).map(ScreenOutlineWords::row))
        Section(ScreenOutlineWords.TEXT, outline.lines)
        if (outline.unnamed > 0) Note(ScreenOutlineWords.unnamed(outline.unnamed))
        if (outline.skippedPasswordBoxes > 0) Note(ScreenOutlineWords.passwordBoxes(outline.skippedPasswordBoxes))
        if (outline.items.isNotEmpty()) Note(ScreenOutlineWords.NOTHING_PRESSED)
    }
    Spacer(Modifier.height(8.dp))
}

@Composable
private fun Section(title: String, rows: List<String>) {
    if (rows.isEmpty()) return
    val chrome = LocalChrome.current
    Text(
        title,
        style = MaterialTheme.typography.labelLarge,
        color = chrome.textHi,
        modifier = Modifier.semantics { heading() },
    )
    // A screen can hold thousands of lines; the card shows the first ones.
    for (row in rows.take(MAX_ROWS)) {
        Text(row, style = MaterialTheme.typography.bodyMedium, color = chrome.textMid)
    }
    if (rows.size > MAX_ROWS) Note("${rows.size - MAX_ROWS} more lines are not shown.")
    Spacer(Modifier.height(8.dp))
}

@Composable
private fun Note(words: String) {
    Text(words, style = MaterialTheme.typography.bodySmall, color = LocalChrome.current.textMid)
}

private const val MAX_ROWS = 60
