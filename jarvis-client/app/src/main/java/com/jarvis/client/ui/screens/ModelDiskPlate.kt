package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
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
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.ModelDisk
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Rule
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/**
 * "Disk space" on the phone (net/ModelDisk.kt): each installed model's size and
 * a Remove that asks "are you sure?" and then raises ONE approval card. A model
 * that is loaded or in use has no button, and the row says why.
 */
@Composable
internal fun ModelDiskSection(canAct: Boolean) {
    val chrome = LocalChrome.current
    var view by remember { mutableStateOf<ModelDisk.View?>(null) }
    var trouble by remember { mutableStateOf("") }
    var reload by remember { mutableIntStateOf(0) }
    var asking by remember { mutableStateOf<ModelDisk.Model?>(null) }
    val scope = rememberCoroutineScope()

    LaunchedEffect(reload) {
        when (val got = JarvisRuntime.modelDisk()) {
            is ApiResult.Ok -> {
                view = ModelDisk.view(got.value)
                trouble = if (view == null) ModelDisk.OLD_PC else ""
            }
            is ApiResult.Failed -> {
                view = null
                trouble = ModelDisk.OLD_PC
            }
        }
    }

    Plate {
        Text("Disk space", style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
        Gap(4)
        Text(ModelDisk.SCOPE, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
        Gap(8)
        val now = view
        if (now == null) {
            Text(
                trouble.ifEmpty { "Reading…" },
                style = MaterialTheme.typography.bodyMedium,
                color = chrome.textMid,
            )
        } else {
            Text(ModelDisk.totalLine(now), style = MaterialTheme.typography.bodyMedium, color = chrome.textMid)
            val status = if (now.pending.isEmpty()) now.lastSaid else
                "Waiting for your approval to remove ${now.pending.joinToString(", ")}."
            if (status.isNotEmpty()) {
                Gap(4)
                Text(status, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            }
            now.models.forEachIndexed { i, model ->
                if (i > 0) Rule()
                Row(
                    Modifier.fillMaxWidth().padding(vertical = 6.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(Modifier.weight(1f)) {
                        Text(
                            "${model.name} - ${model.size}",
                            style = com.jarvis.client.ui.theme.JarvisType.machine,
                            color = chrome.textHi,
                        )
                        Gap(2)
                        Text(
                            listOf(ModelDisk.usedBy(model), model.whyNot)
                                .filter { it.isNotEmpty() }.joinToString(" "),
                            style = MaterialTheme.typography.labelSmall,
                            color = chrome.textLo,
                        )
                    }
                    if (model.removable) {
                        Spacer(Modifier.width(8.dp))
                        Quiet(
                            "Remove",
                            enabled = canAct && now.pending.isEmpty(),
                            onClick = { asking = model },
                        )
                    }
                }
            }
        }
        Gap(8)
        Quiet("Refresh", enabled = true, onClick = { reload++ })
    }

    asking?.let { model ->
        AlertDialog(
            onDismissRequest = { asking = null },
            title = { Text("Remove this model?") },
            text = { Text(ModelDisk.question(model)) },
            confirmButton = {
                TextButton(onClick = {
                    asking = null
                    scope.launch {
                        JarvisRuntime.removeModel(model.name)
                        reload++
                    }
                }) { Text("Remove") }
            },
            dismissButton = {
                TextButton(onClick = { asking = null }) { Text("Cancel") }
            },
        )
    }
}
