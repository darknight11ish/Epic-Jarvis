package com.jarvis.client.ui.approval

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.unit.dp
import com.jarvis.client.R
import com.jarvis.client.net.CardWords
import com.jarvis.client.ui.theme.LocalChrome

/**
 * "Needs your yes": a filled amber label with a hand, for a waiting approval
 * card and nothing else, so it cannot be mistaken for a caution (2026-12-22).
 */
@Composable
fun NeedsYesLabel(modifier: Modifier = Modifier) {
    val chrome = LocalChrome.current
    Row(
        modifier
            .background(chrome.warnInk, CircleShape)
            .padding(horizontal = 10.dp, vertical = 3.dp),
        horizontalArrangement = Arrangement.spacedBy(5.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(
            painterResource(R.drawable.ic_needs_yes),
            contentDescription = null,
            tint = chrome.surface1,
            modifier = Modifier.size(14.dp),
        )
        Text(CardWords.KICKER, style = MaterialTheme.typography.labelMedium, color = chrome.surface1)
    }
}
