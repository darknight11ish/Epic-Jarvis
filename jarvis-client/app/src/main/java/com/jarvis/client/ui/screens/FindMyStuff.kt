package com.jarvis.client.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.jarvis.client.net.UnifiedSearch
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.pressable
import com.jarvis.client.ui.theme.LocalChrome
import com.jarvis.client.ui.theme.LocalRadii

/** One thing the PC found (Find anything, "Search my stuff"). Words only. */
@Composable
internal fun FindHitRow(hit: UnifiedSearch.Hit, onOpen: (() -> Unit)?) {
    val chrome = LocalChrome.current
    Column(
        Modifier
            .fillMaxWidth()
            .clip(LocalRadii.current.cardShape)
            .background(chrome.surface1)
            .then(if (onOpen != null) Modifier.pressable(onClick = onOpen) else Modifier)
            .padding(14.dp),
    ) {
        Text(
            hit.title,
            style = MaterialTheme.typography.titleSmall,
            color = chrome.textHi,
            maxLines = 2,
            overflow = TextOverflow.Ellipsis,
        )
        if (hit.detail.isNotEmpty()) {
            Gap(2)
            Text(
                hit.detail,
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textMid,
                maxLines = 4,
                overflow = TextOverflow.Ellipsis,
            )
        }
        Gap(2)
        Row { Text(UnifiedSearch.metaLine(hit), style = MaterialTheme.typography.labelSmall, color = chrome.textLo) }
    }
}
