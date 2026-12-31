package com.jarvis.client.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.data.AppControlStore
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.AutoLearn
import com.jarvis.client.net.WebSearch
import com.jarvis.client.ui.PrivacyPage
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull

/**
 * The Privacy screen (the owner's screen rework of 2026-12-30): one place to
 * see the main privacy controls: what may leave the PC, what Atlas remembers
 * and what it may do. It only reads, and a row only opens where that thing is
 * already changed - see [PrivacyPage].
 */
@Composable
fun PrivacyScreen(
    onBack: () -> Unit,
    onOpen: (PrivacyPage.Row) -> Unit,
    modifier: Modifier = Modifier,
) {
    val chrome = LocalChrome.current
    val context = LocalContext.current
    var words by remember { mutableStateOf<Map<String, String>>(emptyMap()) }
    LaunchedEffect(Unit) {
        val learning = JarvisRuntime.memoryLearning()
        val sensitive = (JarvisRuntime.autoLearnSettings() as? ApiResult.Ok)
            ?.let { AutoLearn.status(it.value).autoSensitive }
        val history = (JarvisRuntime.history() as? ApiResult.Ok)?.value
        val web = (JarvisRuntime.webSearch() as? ApiResult.Ok)?.let { WebSearch.parse(it.value) }
        words = mapOf(
            "learning" to PrivacyPage.switchWord(learning),
            "sensitive" to PrivacyPage.switchWord(sensitive),
            "history" to PrivacyPage.historyWord(history?.flag("enabled"), history?.flag("encrypted")),
            "web-search" to PrivacyPage.switchWord(web?.enabled),
            "app-control" to PrivacyPage.switchWord(AppControlStore(context).optionOn()),
        )
    }
    Column(modifier.fillMaxSize().background(chrome.surface0)) {
        TopBar(PrivacyPage.TITLE, onBack, subtitle = PrivacyPage.SUBTITLE)
        LazyColumn(
            verticalArrangement = Arrangement.spacedBy(10.dp),
            modifier = Modifier.weight(1f).fillMaxWidth().padding(horizontal = 18.dp),
        ) {
            item(key = "top-space") { Spacer(Modifier.height(6.dp)) }
            items(PrivacyPage.CARDS, key = { it.title }) { card ->
                PageCard(
                    card.title,
                    card.rows.map { row ->
                        PageLine(row.label, words[row.id] ?: PrivacyPage.OPEN) { onOpen(row) }
                    },
                )
            }
            item(key = "note") {
                Text(PrivacyPage.NOTE, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            }
            item(key = "bottom-space") { Spacer(Modifier.height(4.dp)) }
        }
    }
}

private fun JsonObject.flag(key: String): Boolean? =
    (this[key] as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull
