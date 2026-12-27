package com.jarvis.client.ui.screens

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.data.ActivityPanelMode
import com.jarvis.client.ui.parts.FoldText
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.theme.LocalChrome

/**
 * "Live activity panel" (the owner's request of 2026-12-14; the panel is
 * `ui/ActivityPanelView.kt`, its words `net/ActivityPanel.kt`): when the panel
 * that shows what Atlas is doing on the PC and phone opens by itself, and
 * whether it carries Stop and Pause.
 *
 * Drawn inside the Floating Jarvis section, under the floating face, because the
 * face is how the panel shows over other apps: a tap on it while Atlas works
 * opens the panel there instead of the app.
 *
 * Saved on this phone only; nothing here reaches the PC, so it never checks
 * `canAct`.
 */
@Composable
internal fun ActivityPanelPlate() {
    val chrome = LocalChrome.current
    val settings = JarvisRuntime.settings
    val mode by settings.activityPanel.collectAsState()
    val controls by settings.activityPanelControls.collectAsState()
    Plate {
        Text(
            "Live activity panel",
            style = MaterialTheme.typography.titleSmall,
            color = chrome.textHi,
            modifier = Modifier.semantics { heading() },
        )
        Gap(6)
        FoldText(
            "A small panel that shows what Atlas is doing on your PC and this phone: the " +
                "step it is on, the tools it used and whether each worked, and how long it " +
                "has been going. It shows step numbers and tool names only, never what is on " +
                "a screen or what is typed.",
            style = MaterialTheme.typography.bodySmall,
            color = chrome.textMid,
        )
        Gap(10)
        Text("Opens by itself", style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
        Gap(6)
        Choices(
            options = ActivityPanelMode.entries,
            isSelected = { it == mode },
            label = { it.label },
            onPick = settings::setActivityPanel,
        )
        Gap(8)
        Text(mode.about, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
        if (mode != ActivityPanelMode.OFF) {
            Gap(10)
            SwitchRow(
                title = "Stop and Pause on the panel",
                detail = "Stop is the same as Stop everything on Home. Both only ever make Atlas do less.",
                checked = controls,
                onChange = settings::setActivityPanelControls,
            )
            Gap(8)
            FoldText(
                "Over other apps: with the floating face above set to Overlay, tap the face " +
                    "while Atlas works to see the panel there. When nothing is running, a tap " +
                    "opens the app as before. A card waiting for your OK is only opened from " +
                    "the panel, never answered there.",
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textLo,
            )
        }
    }
}
