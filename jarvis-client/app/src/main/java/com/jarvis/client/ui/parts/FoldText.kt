package com.jarvis.client.ui.parts

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.graphics.Color

/**
 * One short line, with the rest of the same explanation behind "More".
 * The owner found the screens wordy; nothing is removed, only folded - the
 * phone's version of Settings' "More" on the desktop. A warning or anything a
 * person needs before pressing a button belongs in [short], not [rest].
 */
@Composable
fun FoldText(short: String, rest: String, color: Color) {
    var open by rememberSaveable { mutableStateOf(false) }
    Text(short, style = MaterialTheme.typography.bodySmall, color = color)
    if (open) {
        Text(rest, style = MaterialTheme.typography.bodySmall, color = color)
    }
    Quiet(if (open) "Less" else "More", onClick = { open = !open })
}
