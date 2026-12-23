package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.width
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.jarvis.client.net.AnswerChoices
import com.jarvis.client.net.CloudCheck
import com.jarvis.client.net.CloudOffer
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.delay

/*
 * The buttons under an answer that the chat (Home) and Atlas Live both draw, so
 * the two cannot drift apart. Neither approves anything: a choice types a
 * number, and the cloud second look only sends after its own card showing the
 * exact text.
 */

/** "Which one?": the choices the answer listed in words. Gone when the PC forgets them. */
@Composable
internal fun ChoiceButtons(
    choices: List<AnswerChoices.Choice>,
    onPick: (String) -> Unit,
    onExpired: () -> Unit,
) {
    if (choices.isEmpty()) return
    LaunchedEffect(choices) {
        delay(AnswerChoices.TTL_MS)
        onExpired()
    }
    Gap(6)
    for (choice in choices) {
        Quiet("${choice.id}. ${choice.label}", onClick = { onPick(choice.id) })
    }
}

/**
 * The cloud model's second look. The words come first: "Try the cloud model"
 * only OPENS the card that shows the exact text; "Send it" is the yes. The
 * caller decides whether the offer is worth showing.
 */
@Composable
internal fun CloudSecondLook(
    offer: String,
    card: CloudOffer.Card?,
    answer: String,
    onSend: () -> Unit,
    onSendForSession: (String) -> Unit,
    onNotNow: () -> Unit,
) {
    val chrome = LocalChrome.current
    var confirming by remember(offer, answer) { mutableStateOf(false) }
    Gap(6)
    if (!confirming) {
        Text(
            CloudOffer.LABEL,
            style = MaterialTheme.typography.labelSmall,
            color = chrome.textLo,
        )
        Gap(2)
        Row(verticalAlignment = Alignment.CenterVertically) {
            Quiet(CloudOffer.BUTTON, onClick = { confirming = true })
            Spacer(Modifier.width(4.dp))
            Quiet("Not now", color = chrome.textLo, onClick = onNotNow)
        }
        Text(
            CloudOffer.MICRO,
            style = MaterialTheme.typography.labelSmall,
            color = chrome.textLo,
        )
    } else {
        Text(
            CloudCheck.CARD_LABEL,
            style = MaterialTheme.typography.labelSmall,
            color = chrome.textLo,
        )
        Gap(2)
        Text(
            card?.words.orEmpty(),
            style = MaterialTheme.typography.bodySmall,
            color = chrome.textMid,
        )
        Gap(2)
        Text(
            CloudCheck.notSentLine(),
            style = MaterialTheme.typography.labelSmall,
            color = chrome.textLo,
        )
        Gap(2)
        Row(verticalAlignment = Alignment.CenterVertically) {
            Quiet(CloudCheck.SEND, onClick = onSend)
            Spacer(Modifier.width(4.dp))
            Quiet(CloudCheck.CANCEL, color = chrome.textLo, onClick = { confirming = false })
        }
        // "Yes for this session": only when the PC said this offer may take it
        // (`session_ok`, 2026-12-19).
        val sessionKind = card?.sessionKind
        if (sessionKind != null) {
            Quiet(CloudOffer.SESSION_BUTTON, onClick = { onSendForSession(sessionKind) })
        }
    }
}

/** An offer that only LOOKED earned is shown when the local answer failed its
 *  quick check, or when the PC held the send so it could be shown. */
internal fun cloudWorthShowing(card: CloudOffer.Card?, answerAtMs: Long?, answer: String): Boolean =
    card != null && (card.held || (answerAtMs != null && !CloudCheck.verdict(answer).ok))
