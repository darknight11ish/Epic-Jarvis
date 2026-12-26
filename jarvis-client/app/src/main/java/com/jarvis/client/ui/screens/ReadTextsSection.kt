package com.jarvis.client.ui.screens

import android.Manifest
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.platform.LocalContext
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.data.PhoneTextsStore
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.PhoneTexts
import com.jarvis.client.platform.PhoneTextsReader
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.theme.LocalChrome

/**
 * "Reading texts" (the owner's decision of 2026-12-26). The switch lives on
 * this phone, off by default; turning it on asks Android for the text and
 * contacts permissions. Off is instant. The skip list and schedule are on the
 * PC and changed by asking.
 */
@Composable
internal fun ReadTextsSection() {
    val chrome = LocalChrome.current
    val context = LocalContext.current
    val store = remember { PhoneTextsStore(context) }
    var on by remember { mutableStateOf(store.on()) }
    var allowed by remember { mutableStateOf(PhoneTextsReader.hasPermission(context)) }
    var refused by remember { mutableStateOf(false) }
    var pc by remember { mutableStateOf<PhoneTexts.State?>(null) }

    val ask = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions(),
    ) {
        allowed = PhoneTextsReader.hasPermission(context)
        refused = !allowed
        if (allowed) {
            store.set(true)
            on = true
        }
    }

    fun set(value: Boolean) {
        if (!value) {
            store.set(false)
            on = false
            refused = false
        } else if (PhoneTextsReader.hasPermission(context)) {
            store.set(true)
            on = true
            allowed = true
        } else {
            ask.launch(arrayOf(Manifest.permission.READ_SMS, Manifest.permission.READ_CONTACTS))
        }
    }

    LaunchedEffect(Unit) {
        val got = JarvisRuntime.api.textsState()
        if (got is ApiResult.Ok) pc = PhoneTexts.stateOf(got.value)
    }

    Section(PhoneTexts.SECTION) {
        Plate {
            Text(PhoneTexts.ABOUT, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            Gap(4)
            Text(PhoneTexts.LIMITS, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            Gap(8)
            SwitchRow(
                title = PhoneTexts.SWITCH_TITLE,
                big = true,
                detail = when {
                    on && !allowed -> PhoneTexts.NO_PERMISSION
                    on -> PhoneTexts.ON_LINE
                    else -> PhoneTexts.OFF_LINE
                },
                checked = on,
                enabled = true,
                onChange = { set(it) },
            )
            if (refused) {
                Gap(4)
                Text(
                    PhoneTexts.RESTRICTED,
                    style = MaterialTheme.typography.labelSmall,
                    color = chrome.warnInk,
                )
            }
            pc?.let { state ->
                Gap(4)
                PhoneTexts.pcLines(state).forEach { line ->
                    Text(line, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
                }
            }
        }
    }
}
