package com.jarvis.client.phonemodel

import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import com.jarvis.client.localai.LocalAiModel
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.theme.LocalAccent
import com.jarvis.client.ui.theme.LocalChrome

/**
 * "Which model for what" on the Local AI screen: the same choice the chat
 * sentences ("use the small model for quick answers") make.
 */
@Composable
fun PhoneModelChoicesPlate(models: List<LocalAiModel>) {
    val context = LocalContext.current
    val chrome = LocalChrome.current
    val accent = LocalAccent.current
    val changes by PhoneModelChoices.changes.collectAsState()
    val choices = remember(context) { PhoneModelChoices(context) }
    val fitting = models.filter { it.verdict.fits }

    Plate {
        Column {
            Text(PhoneModelPlateWords.TITLE, style = MaterialTheme.typography.bodyLarge, color = chrome.textHi)
            Gap(4)
            Text(PhoneModelPlateWords.HELP, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            Purpose.entries.forEach { purpose ->
                val chosen = remember(changes, models) {
                    choices.get(purpose)?.takeIf { name -> fitting.any { it.name == name } }
                }
                Gap(10)
                Text(PhoneModelPlateWords.label(purpose), style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                Row(Modifier.horizontalScroll(rememberScrollState())) {
                    Quiet(PhoneModelPlateWords.AUTO, color = if (chosen == null) accent else chrome.textLo) {
                        choices.set(purpose, null)
                    }
                    fitting.forEach { model ->
                        Quiet(model.name, color = if (chosen == model.name) accent else chrome.textLo) {
                            choices.set(purpose, model.name)
                        }
                    }
                }
            }
        }
    }
}

object PhoneModelPlateWords {
    const val TITLE = "Which model for what"
    const val HELP =
        "With more than one model, pick which answers when your PC is off and which gives quick " +
            "answers while your PC is slow. \"Atlas picks\" uses the biggest that fits when your PC " +
            "is off and the smallest for quick answers."
    const val AUTO = "Atlas picks"

    fun label(purpose: Purpose): String = when (purpose) {
        Purpose.EVERYDAY -> "When your PC is off"
        Purpose.QUICK -> "Quick answers"
    }
}
