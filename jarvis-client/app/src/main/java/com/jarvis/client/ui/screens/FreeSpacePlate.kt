package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.Checkbox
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
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.FreeSpace
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/**
 * "Free up space" (the owner approved the mock-up on 2026-12-29): this phone's
 * own temporary files, and the same list as the PC's with the same approval
 * card ([FreeSpace]). Nothing is read from the PC until that list is opened.
 */
@Composable
internal fun FreeSpaceSection(canAct: Boolean) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var phoneBytes by remember { mutableStateOf(0L) }
    var tickPhone by remember { mutableStateOf(true) }
    var phoneSaid by remember { mutableStateOf<String?>(null) }
    var reads by remember { mutableIntStateOf(0) }
    var open by remember { mutableStateOf(false) }
    var sizes by remember { mutableStateOf<Map<String, FreeSpace.Size>?>(null) }
    var readError by remember { mutableStateOf<String?>(null) }
    var ticked by remember { mutableStateOf(FreeSpace.ROWS.filter { it.ticked }.map { it.key }.toSet()) }
    var busy by remember { mutableStateOf(false) }
    var pcSaid by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(reads) { phoneBytes = JarvisRuntime.phoneTempBytes() }
    LaunchedEffect(open, reads) {
        if (!open) return@LaunchedEffect
        sizes = null
        readError = null
        when (val r = JarvisRuntime.storagePlan()) {
            is ApiResult.Ok -> {
                sizes = FreeSpace.sizes(r.value)
                if (sizes == null) readError = FreeSpace.FAILED
            }
            is ApiResult.Failed -> readError =
                if (r.error == com.jarvis.client.net.ApiError.NotFound) FreeSpace.MISSING
                else FreeSpace.FAILED
        }
    }

    Section(FreeSpace.TITLE) {
        Plate {
            Text(FreeSpace.DETAIL, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            Gap(8)
            Text(FreeSpace.PHONE_HEADING, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
            TickRow(
                FreeSpace.PHONE_ROW,
                "${FreeSpace.PHONE_DETAIL} ${FreeSpace.sizeWords(phoneBytes)} now.",
                tickPhone,
                onChange = { tickPhone = it },
            )
            Primary(
                FreeSpace.PHONE_BUTTON,
                modifier = Modifier.fillMaxWidth(),
                enabled = tickPhone,
                onClick = {
                    scope.launch {
                        phoneSaid = JarvisRuntime.clearPhoneTemp()
                        reads++
                    }
                },
            )
            phoneSaid?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textHi) }
            Gap(12)
            Text(FreeSpace.PC_HEADING, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
            Text(FreeSpace.PC_DETAIL, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            Gap(6)
            if (!open) {
                Secondary(FreeSpace.PC_ROW, modifier = Modifier.fillMaxWidth(), onClick = { open = true })
            } else {
                readError?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textHi) }
                if (sizes == null && readError == null) {
                    Text(FreeSpace.LOOKING, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                }
                listOf(true to FreeSpace.SAFE_HEADING, false to FreeSpace.OTHER_HEADING).forEach { (safe, heading) ->
                    Gap(8)
                    Text(heading, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
                    FreeSpace.ROWS.filter { it.safe == safe }.forEach { row ->
                        TickRow(
                            row.title,
                            "${row.detail} ${FreeSpace.rowSize(sizes, row.key)}".trim(),
                            row.key in ticked,
                            onChange = { on -> ticked = if (on) ticked + row.key else ticked - row.key },
                        )
                    }
                }
                Gap(6)
                Text(FreeSpace.NEVER, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                Gap(8)
                Primary(
                    FreeSpace.BUTTON,
                    modifier = Modifier.fillMaxWidth(),
                    enabled = canAct && sizes != null && ticked.isNotEmpty(),
                    busy = busy,
                    onClick = {
                        scope.launch {
                            busy = true
                            pcSaid = JarvisRuntime.storageClear(ticked)
                            busy = false
                        }
                    },
                )
                Text(FreeSpace.AFTER, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
                pcSaid?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textHi) }
                Quiet(FreeSpace.PC_HIDE, onClick = { open = false })
            }
        }
    }
}

@Composable
private fun TickRow(title: String, detail: String, checked: Boolean, onChange: (Boolean) -> Unit) {
    val chrome = LocalChrome.current
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Checkbox(checked = checked, onCheckedChange = onChange)
        Column(Modifier.weight(1f)) {
            Text(title, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
            Text(detail, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        }
    }
}
