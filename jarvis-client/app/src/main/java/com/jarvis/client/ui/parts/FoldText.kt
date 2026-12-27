package com.jarvis.client.ui.parts

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.jarvis.client.ui.theme.LocalChrome

/**
 * A long explanation: three lines and "Show more" (the owner: a long
 * continuous paragraph is messy). Short words, and words about losing or
 * paying, are drawn whole ([FoldRules]). Never for an approval card.
 */
@Composable
fun FoldText(
    text: String,
    style: TextStyle,
    color: Color,
    modifier: Modifier = Modifier,
) {
    if (!FoldRules.shouldFold(text)) {
        Text(text, modifier = modifier, style = style, color = color)
        return
    }
    var open by rememberSaveable(text) { mutableStateOf(false) }
    var cut by remember(text) { mutableStateOf(false) }
    Column(modifier) {
        Text(
            text,
            style = style,
            color = color,
            maxLines = if (open) Int.MAX_VALUE else 3,
            overflow = TextOverflow.Ellipsis,
            onTextLayout = { if (!open) cut = it.hasVisualOverflow },
        )
        if (open || cut) {
            Text(
                if (open) "Show less" else "Show more",
                style = MaterialTheme.typography.labelMedium,
                color = LocalChrome.current.textMid,
                modifier = Modifier
                    .clickable(role = Role.Button) { open = !open }
                    .padding(top = 6.dp, bottom = 10.dp, end = 24.dp),
            )
        }
    }
}
