package com.jarvis.client.ui.approval

import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.unit.dp
import com.jarvis.client.net.CardRisk
import com.jarvis.client.ui.parts.Pill
import com.jarvis.client.ui.theme.LocalChrome

/**
 * The PC's risk rating on an approval card: a word with a shape (never colour
 * alone), the short reasons, the AI note, and every reason behind a tap.
 */
@Composable
internal fun RiskBlock(
    rating: CardRisk.Rating,
    cardId: String,
    /** Card setting "Risk reasons": false shows only the ones that must stay. */
    reasonsOnCard: Boolean,
    /** The gate's own sentence about the action, shown with the reasons. */
    why: String,
) {
    val chrome = LocalChrome.current
    var open by rememberSaveable(cardId) { mutableStateOf(false) }
    val ink = when (rating.level) {
        CardRisk.HIGH -> chrome.badInk
        CardRisk.MEDIUM -> chrome.warnInk
        else -> chrome.okInk
    }
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .border(1.dp, ink.copy(alpha = 0.45f), MaterialTheme.shapes.small)
            .clickable(
                role = Role.Button,
                onClickLabel = if (open) "Hide the reasons" else "Show every reason",
            ) { open = !open }
            .heightIn(min = 48.dp)
            .padding(8.dp),
    ) {
        Pill("${rating.shape} ${rating.label}", color = ink)
        val short = CardRisk.shortReasons(rating, reasonsOnCard)
        if (short.isNotEmpty()) {
            Spacer(Modifier.height(4.dp))
            Text(
                short.joinToString(" \u00B7 "),
                style = MaterialTheme.typography.labelMedium,
                color = chrome.textHi,
            )
        }
        val note = CardRisk.noteLine(rating)
        if (note.isNotEmpty()) {
            Spacer(Modifier.height(2.dp))
            Text(note, style = MaterialTheme.typography.labelMedium, color = chrome.textMid)
        }
        if (open) {
            for (reason in rating.reasons + rating.found) {
                Spacer(Modifier.height(4.dp))
                val tag = if (reason.fromAi) " (AI note)" else ""
                Text(
                    "${reason.words}$tag: ${reason.more}",
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textMid,
                )
            }
            if (why.isNotBlank()) {
                Spacer(Modifier.height(4.dp))
                Text(
                    "What this does: $why",
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textMid,
                )
            }
            if (rating.noteState == "unavailable") {
                Spacer(Modifier.height(4.dp))
                Text(
                    "AI note: the local model was not available, so the content was not checked.",
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textMid,
                )
            }
        }
    }
}
