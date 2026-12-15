package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import com.jarvis.client.data.NavTabsStore
import com.jarvis.client.ui.NavTabs
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.theme.LocalChrome

/**
 * "Buttons on the tabs row" in Appearance -> Home (2026-12-14): which buttons sit on
 * Home's tabs row, and in what order. See [NavTabs] for the rules.
 *
 * Its own file so the Appearance screen gains one line, not a block, while
 * other work is changing that screen. Every change is saved at once and drawn
 * on Home at once; there is nothing to confirm because nothing leaves the
 * phone and every change is undone the same way it was made, or with "Use the
 * usual six".
 */
@Composable
internal fun NavTabsSetting() {
    val chrome = LocalChrome.current
    val context = LocalContext.current
    LaunchedEffect(Unit) { NavTabsStore.load(context) }
    val tabs by NavTabsStore.tabs.collectAsState()
    fun save(next: List<String>) = NavTabsStore.save(context, next)

    Setting(
        title = NavTabs.TITLE,
        caption = NavTabs.CAPTION,
    ) {
        Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
            tabs.forEachIndexed { i, id ->
                val name = NavTabs.label(id)
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Text(
                        name,
                        style = MaterialTheme.typography.bodyMedium,
                        color = chrome.textHi,
                        modifier = Modifier.weight(1f),
                    )
                    Quiet(
                        NavTabs.LEFT,
                        enabled = i > 0,
                        modifier = Modifier.semantics { contentDescription = NavTabs.leftWords(id) },
                        onClick = { save(NavTabs.move(tabs, id, earlier = true)) },
                    )
                    Quiet(
                        NavTabs.RIGHT,
                        enabled = i < tabs.lastIndex,
                        modifier = Modifier.semantics { contentDescription = NavTabs.rightWords(id) },
                        onClick = { save(NavTabs.move(tabs, id, earlier = false)) },
                    )
                    if (id == NavTabs.ALWAYS) {
                        // Not a button: Settings stays on the row (NavTabs.ALWAYS).
                        Text(
                            NavTabs.ALWAYS_WORDS,
                            style = MaterialTheme.typography.labelSmall,
                            color = chrome.textLo,
                        )
                    } else {
                        Quiet(
                            NavTabs.HIDE,
                            modifier = Modifier.semantics { contentDescription = NavTabs.hideWords(id) },
                            onClick = { save(NavTabs.toggle(tabs, id)) },
                        )
                    }
                }
            }
            NavTabs.hidden(tabs).forEach { id ->
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Text(
                        "${NavTabs.label(id)} (${NavTabs.HIDDEN_WORDS})",
                        style = MaterialTheme.typography.bodyMedium,
                        color = chrome.textLo,
                        modifier = Modifier.weight(1f),
                    )
                    Quiet(
                        NavTabs.SHOW,
                        modifier = Modifier.semantics { contentDescription = NavTabs.showWords(id) },
                        onClick = { save(NavTabs.toggle(tabs, id)) },
                    )
                }
            }
            if (tabs != NavTabs.DEFAULT) {
                Quiet(NavTabs.RESET, onClick = { save(NavTabs.DEFAULT) })
            }
        }
    }
}
