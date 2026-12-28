package com.jarvis.client.ui.screens

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.SearchEverywhere
import com.jarvis.client.net.UnifiedSearch
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/**
 * "Search everywhere" on the phone's Settings (2026-12-13; [SearchEverywhere],
 * backend jarvis_search_everywhere.py). One switch per place the PC sent - old
 * chats, saved facts, files, notes - with the PC's own label. The desktop's
 * half is `settings.html#search-everywhere` + `search-everywhere-settings.js`,
 * and "leave my files out of search everywhere" in chat or Atlas Live changes
 * the same switch.
 *
 * No direction raises a card, so the switches are held only by the link
 * ([canAct]), the prompt coach's shape.
 */
@Composable
internal fun SearchEverywhereSection(canAct: Boolean) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var reads by remember { mutableIntStateOf(0) }
    var places by remember { mutableStateOf<List<SearchEverywhere.Place>?>(null) }
    var missing by remember { mutableStateOf(false) }
    var readError by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }
    var meaning by remember { mutableStateOf<Boolean?>(null) }

    LaunchedEffect(reads) {
        meaning = (JarvisRuntime.findSettings() as? ApiResult.Ok)?.let { UnifiedSearch.chatsByMeaning(it.value) }
        when (val r = JarvisRuntime.searchEverywhere()) {
            is ApiResult.Ok -> {
                val v = SearchEverywhere.parse(r.value)
                if (v == null) missing = true else {
                    places = v
                    missing = false
                }
                readError = null
            }
            is ApiResult.Failed -> if (SearchEverywhere.missing(r.error)) {
                missing = true
                readError = null
            } else {
                readError = JarvisRuntime.noticeFor(r.error)
            }
        }
    }

    Section(SearchEverywhere.HEADING, trailing = { Quiet("Refresh", onClick = { reads += 1 }) }) {
        Plate {
            Text(SearchEverywhere.NOTE, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
            Gap(8)
            val v = places
            val err = readError
            when {
                missing -> Text(SearchEverywhere.MISSING, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
                v == null -> Text(
                    if (err != null) "Couldn't read search everywhere: $err" else "Reading…",
                    style = MaterialTheme.typography.bodySmall,
                    color = if (err != null) chrome.warnInk else chrome.textLo,
                )
                else -> for (place in v) {
                    SwitchRow(
                        title = place.label,
                        detail = null,
                        checked = place.on,
                        enabled = canAct && !busy,
                        onChange = { want ->
                            if (!busy) {
                                busy = true
                                said = null
                                scope.launch {
                                    try {
                                        said = JarvisRuntime.setSearchEverywhere(place.id, place.label, want)
                                    } finally {
                                        busy = false
                                        reads += 1
                                    }
                                }
                            }
                        },
                    )
                }
            }
            // "Search my stuff" in Find anything has one switch of its own.
            meaning?.let { on ->
                SwitchRow(
                    title = UnifiedSearch.SWITCH_TITLE,
                    detail = UnifiedSearch.SWITCH_DETAIL,
                    checked = on,
                    enabled = canAct && !busy,
                    onChange = { want ->
                        if (!busy) {
                            busy = true
                            said = null
                            scope.launch {
                                try {
                                    said = JarvisRuntime.setChatsByMeaning(want)
                                } finally {
                                    busy = false
                                    reads += 1
                                }
                            }
                        }
                    },
                )
            }
            said?.let {
                Gap(4)
                Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textMid, modifier = Modifier.liveStatus())
            }
        }
    }
}
