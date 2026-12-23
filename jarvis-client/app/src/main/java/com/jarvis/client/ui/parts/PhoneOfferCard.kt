package com.jarvis.client.ui.parts

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.jarvis.client.offline.PhoneSuggest
import com.jarvis.client.ui.theme.LocalChrome

/**
 * The phone model named a tool ([PhoneSuggest]): the owner's own words, and one
 * button that does it. Nothing happens without the tap.
 */
@Composable
fun PhoneOfferCard(offer: PhoneSuggest.Offer, onConfirm: () -> Unit, onDecline: () -> Unit) {
    val chrome = LocalChrome.current
    Column(Modifier.fillMaxWidth().padding(bottom = 6.dp)) {
        Text(PhoneSuggest.CARD_TITLE, style = MaterialTheme.typography.labelMedium, color = chrome.textMid)
        Text(
            "\"${offer.question}\"",
            style = MaterialTheme.typography.bodySmall,
            color = chrome.textHi,
            maxLines = 3,
            overflow = TextOverflow.Ellipsis,
        )
        Row(Modifier.fillMaxWidth()) {
            Quiet(offer.button, color = chrome.textMid, onClick = onConfirm)
            Quiet(PhoneSuggest.DECLINE, color = chrome.textLo, onClick = onDecline)
        }
    }
}
