package com.jarvis.client.ui.screens

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import com.jarvis.client.car.CarCopy
import com.jarvis.client.car.CarLink
import com.jarvis.client.car.CarReport
import com.jarvis.client.car.CarSettings
import com.jarvis.client.car.CarWords
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.Toggle
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/** The car reader add-on's settings: on or off, which plug, and a test read. */
@Composable
fun CarReaderPlate() {
    val chrome = LocalChrome.current
    val context = LocalContext.current
    val car = remember { CarSettings(context) }
    val scope = rememberCoroutineScope()
    var on by remember { mutableStateOf(car.on) }
    var plugName by remember { mutableStateOf(car.plugName) }
    var found by remember { mutableStateOf(emptyList<CarLink.Plug>()) }
    var said by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }

    fun find() {
        busy = true
        said = CarCopy.FINDING
        scope.launch {
            found = runCatching { CarLink.find(context) }.getOrDefault(emptyList())
            said = if (found.isEmpty()) CarCopy.NONE_FOUND else null
            busy = false
        }
    }
    val ask = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
        if (CarCopy.permitted(context)) find() else said = CarCopy.NEEDS_PERMISSION
    }

    Section("Car reader") {
        Plate {
            Text(CarCopy.INTRO, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            Gap(6)
            Text(CarCopy.DRIVER_ASSIST, style = MaterialTheme.typography.bodySmall, color = chrome.warnInk)
            Gap(8)
            Row(
                Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Text(CarCopy.SWITCH, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                Toggle(checked = on, onCheckedChange = { on = it; car.on = it; said = null })
            }
            if (on) {
                Gap(6)
                Text(CarCopy.HOW_TO_ASK, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                plugName?.let {
                    Gap(8)
                    Text(CarCopy.chosen(it), style = MaterialTheme.typography.bodySmall, color = chrome.textHi)
                }
                Gap(8)
                Secondary(
                    text = CarCopy.FIND,
                    enabled = !busy,
                    modifier = Modifier.fillMaxWidth(),
                    onClick = { if (CarCopy.permitted(context)) find() else ask.launch(CarCopy.PERMISSIONS) },
                )
                found.forEach { plug ->
                    Gap(4)
                    Secondary(
                        text = plug.name,
                        modifier = Modifier.fillMaxWidth(),
                        onClick = {
                            car.plug = plug.address
                            car.plugName = plug.name
                            plugName = plug.name
                            found = emptyList()
                        },
                    )
                }
                if (plugName != null) {
                    Gap(8)
                    Primary(
                        text = CarCopy.TEST,
                        enabled = !busy,
                        busy = busy,
                        modifier = Modifier.fillMaxWidth(),
                        onClick = {
                            val address = car.plug
                            if (!CarCopy.permitted(context)) {
                                ask.launch(CarCopy.PERMISSIONS)
                            } else if (address != null) {
                                busy = true
                                said = CarCopy.READING
                                scope.launch {
                                    val everything = CarWords.parse("check my car") as CarWords.Ask.Read
                                    said = runCatching {
                                        CarLink.visit(context, address, stillOn = { car.on }) { send ->
                                            CarReport.run(everything, send)
                                        }
                                    }.getOrNull() ?: CarCopy.NOT_REACHED
                                    busy = false
                                }
                            }
                        },
                    )
                }
                said?.let {
                    Gap(6)
                    Text(
                        it,
                        style = MaterialTheme.typography.bodySmall,
                        color = chrome.textMid,
                        modifier = Modifier.liveStatus(),
                    )
                }
            }
        }
    }
}
