package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.jarvis.client.ui.parts.Kicker
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Rule
import com.jarvis.client.ui.parts.pressable
import com.jarvis.client.ui.theme.LocalChrome

/** One line of a Privacy or Help card: [word] is its state, or "Open". */
internal data class PageLine(val label: String, val word: String, val onClick: (() -> Unit)?)

/** A card of rows, the shape the Privacy and Help screens share. */
@Composable
internal fun PageCard(title: String, lines: List<PageLine>) {
    val chrome = LocalChrome.current
    Plate {
        Kicker(title, color = chrome.textHi)
        lines.forEach { line ->
            Rule(Modifier.padding(top = 6.dp))
            val press = line.onClick
            Row(
                Modifier
                    .fillMaxWidth()
                    .heightIn(min = 48.dp)
                    .then(if (press != null) Modifier.pressable(onClick = press) else Modifier),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    line.label,
                    style = MaterialTheme.typography.bodyMedium,
                    color = chrome.textHi,
                    modifier = Modifier.weight(1f).padding(end = 12.dp),
                )
                Text(line.word, style = MaterialTheme.typography.labelMedium, color = chrome.textMid)
            }
        }
    }
}
