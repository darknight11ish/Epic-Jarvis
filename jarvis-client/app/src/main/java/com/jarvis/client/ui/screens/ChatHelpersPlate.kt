package com.jarvis.client.ui.screens

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.platform.LocalContext
import com.jarvis.client.data.UiPrefTable
import com.jarvis.client.data.UiPrefs
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.theme.LocalChrome

/** The card's title, the same words as the desktop's Settings card. */
internal const val CHAT_HELPERS_TITLE = "Chat helpers"

/** The line under the title, the same words as the desktop's. */
internal const val CHAT_HELPERS_DETAIL =
    "Small helpers in the chat. Saved on this phone only, and each one changes " +
        "at once. You can also say \"turn off the plan preview\" in the chat or in Atlas Live."

/**
 * Settings -> "Chat helpers" (2026-12-12): one switch per [UiPrefTable.ROWS]
 * entry - the buttons under an answer and the plan preview so far.
 *
 * A CLIENT-SIDE choice, like "A new conversation starts after": each helper is
 * drawn by this app, so its switch is saved on this phone ([UiPrefs]) and the
 * PC serves no route for it. One tap is one change, with no approval card and
 * no stale-link hold, because nothing is asked of the PC. The desktop keeps its
 * own switches with the same keys and words (`src/ui-prefs.js`).
 */
@Composable
internal fun ChatHelpersSection() {
    val chrome = LocalChrome.current
    val context = LocalContext.current
    val prefs by UiPrefs.state.collectAsState()
    Section(CHAT_HELPERS_TITLE) {
        Plate {
            Text(
                CHAT_HELPERS_DETAIL,
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textMid,
            )
            UiPrefTable.ROWS.forEach { row ->
                Gap(8)
                SwitchRow(
                    title = row.title,
                    detail = row.detail,
                    checked = prefs[row.key] ?: row.default,
                    onChange = { on -> UiPrefs.set(context, row.key, on) },
                )
            }
        }
    }
}
