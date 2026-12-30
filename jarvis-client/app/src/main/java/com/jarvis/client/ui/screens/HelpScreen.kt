package com.jarvis.client.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.jarvis.client.net.Features
import com.jarvis.client.ui.HelpPage
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Kicker
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.TextInput
import com.jarvis.client.ui.parts.pressable
import com.jarvis.client.ui.theme.LocalChrome

/**
 * The Help screen (the owner's screen rework of 2026-12-30): four tabs - see
 * [HelpPage]. It only reads; a row only opens where a thing already is. The FAQ,
 * the feature list and the tutorials keep their own screens.
 */
@Composable
fun HelpScreen(
    onBack: () -> Unit,
    /** "Connected", "Reconnecting" or "Not connected", for "Is the PC connected?". */
    linkWord: String,
    /** A PC is paired: rows that need one are offered. */
    paired: Boolean,
    onOpen: (HelpPage.Row) -> Unit,
    onOpenFeatures: () -> Unit,
    onOpenFaq: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val chrome = LocalChrome.current
    val context = LocalContext.current
    var tab by rememberSaveable { mutableStateOf(HelpPage.Tab.START) }
    var query by rememberSaveable { mutableStateOf("") }
    val features = remember {
        runCatching {
            Features.readOf(context.assets.open(Features.ASSET).bufferedReader().use { it.readText() })
        }.getOrDefault(emptyList())
    }
    val rules = remember {
        runCatching {
            HelpPage.readRules(
                context.assets.open(HelpPage.RULES_ASSET).bufferedReader().use { it.readText() },
            )
        }.getOrDefault(emptyList())
    }
    Column(modifier.fillMaxSize().background(chrome.surface0)) {
        TopBar(HelpPage.TITLE, onBack, subtitle = HelpPage.SUBTITLE)
        Row(
            Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(horizontal = 18.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            HelpPage.Tab.entries.forEach { each ->
                if (each == tab) {
                    Primary(each.label) { tab = each }
                } else {
                    Secondary(each.label) { tab = each }
                }
            }
        }
        Gap(8)
        LazyColumn(
            verticalArrangement = Arrangement.spacedBy(10.dp),
            modifier = Modifier.weight(1f).fillMaxWidth().padding(horizontal = 18.dp),
        ) {
            when (tab) {
                HelpPage.Tab.START -> {
                    item(key = "find") {
                        Plate {
                            Kicker("Find something", color = chrome.textHi)
                            Gap(8)
                            TextInput(query, { query = it }, placeholder = HelpPage.SEARCH_HINT)
                            Gap(6)
                            Text(HelpPage.ASK_LINE, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                        }
                    }
                    if (query.isNotBlank()) {
                        val found = HelpPage.matching(features, query)
                        item(key = "found") {
                            Text(
                                when {
                                    found.isEmpty() -> "Nothing matches. Try another word."
                                    found.size > HelpPage.SEARCH_LIMIT ->
                                        "${found.size} features match. The first ${HelpPage.SEARCH_LIMIT} are shown."
                                    else -> "Matches: ${found.size}."
                                },
                                style = MaterialTheme.typography.labelSmall,
                                color = chrome.textLo,
                            )
                        }
                        items(found.take(HelpPage.SEARCH_LIMIT), key = { "f-${it.id}" }) { entry ->
                            OpenableText(entry.title, listOf(entry.what, entry.where))
                        }
                    }
                    items(HelpPage.cards(paired), key = { it.title }) { card ->
                        PageCard(
                            card.title,
                            card.rows.map { row ->
                                when {
                                    row.id == HelpPage.CONNECTED_ID -> PageLine(row.label, linkWord, null)
                                    row.tab != null -> PageLine(row.label, "Open") { tab = row.tab }
                                    else -> PageLine(row.label, "Open") { onOpen(row) }
                                }
                            },
                        )
                    }
                }
                HelpPage.Tab.EVERYTHING -> {
                    if (paired) {
                        item(key = "all") { Secondary(Features.OPEN, onClick = onOpenFeatures) }
                    }
                    item(key = "all-box") {
                        TextInput(query, { query = it }, placeholder = "Search every feature")
                    }
                    items(HelpPage.matching(features, query), key = { "a-${it.id}" }) { entry ->
                        OpenableText(entry.title, listOf(entry.what, entry.where))
                    }
                }
                HelpPage.Tab.TUTORIALS -> item(key = "doors") {
                    PageCard(
                        HelpPage.Tab.TUTORIALS.label,
                        listOfNotNull(
                            // The tutorials live on the Brain, which needs a PC.
                            PageLine("Tutorials", "Open") {
                                onOpen(HelpPage.Row("tutorials", "Tutorials", com.jarvis.client.ui.Screen.BRAIN, "tutorials"))
                            }.takeIf { paired },
                            PageLine("Questions and answers", "Open", onOpenFaq),
                        ),
                    )
                }
                HelpPage.Tab.RULES -> {
                    item(key = "rules-note") {
                        Text(HelpPage.RULES_NOTE, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                    }
                    rules.forEach { group ->
                        item(key = "g-${group.title}") { Kicker(group.title, color = chrome.textHi) }
                        items(group.rules, key = { "r-${group.title}-${it.title}" }) { rule ->
                            OpenableText(rule.title, listOf(rule.what))
                        }
                    }
                }
            }
            item(key = "bottom-space") { Gap(4) }
        }
    }
}

/** A title that opens to its sentences on a tap. */
@Composable
private fun OpenableText(title: String, lines: List<String>) {
    val chrome = LocalChrome.current
    var open by rememberSaveable(title) { mutableStateOf(false) }
    Plate(Modifier.pressable { open = !open }) {
        Text(title, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
        if (open) {
            lines.forEach {
                Gap(6)
                Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            }
        }
    }
}
