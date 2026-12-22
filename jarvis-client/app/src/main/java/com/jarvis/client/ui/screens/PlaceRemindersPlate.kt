package com.jarvis.client.ui.screens

import android.Manifest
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
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import com.jarvis.client.data.PlaceReminder
import com.jarvis.client.data.PlaceReminderStore
import com.jarvis.client.data.PlaceReminders
import com.jarvis.client.service.PlaceAlerts
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.TextInput
import com.jarvis.client.ui.parts.Toggle
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import java.util.UUID

/**
 * Place reminders on the phone's Reminders screen (2026-12-12; the rules are
 * in [PlaceReminders], the Android half in [PlaceAlerts]). Phone only, on
 * purpose: the PC does not move.
 *
 * The phone's location is asked for only from the owner's tap on Save, and
 * "Allow all the time" only from its own button with the reason beside it.
 * The spot is read once, for the reminder being saved, and kept on this phone.
 */
@Composable
internal fun PlaceRemindersSection() {
    val chrome = LocalChrome.current
    val context = LocalContext.current
    val store = remember { PlaceReminderStore(context) }
    var list by remember { mutableStateOf(store.all()) }
    var what by remember { mutableStateOf("") }
    var place by remember { mutableStateOf("") }
    var onArrive by remember { mutableStateOf(true) }
    var radius by remember { mutableStateOf(PlaceReminders.DEFAULT_RADIUS) }
    var repeat by remember { mutableStateOf(false) }
    var finding by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }
    var allTheTime by remember { mutableStateOf(PlaceAlerts.canWatchAllTheTime(context)) }

    fun saveHere() {
        val early = PlaceReminders.problem(what.trim(), place.trim(), 0.0, 0.0, radius)
        if (early != null) {
            said = early
            return
        }
        finding = true
        said = PlaceReminders.FINDING
        PlaceAlerts.currentSpot(context) { spot ->
            finding = false
            if (spot == null) {
                said = PlaceReminders.NO_SPOT
                return@currentSpot
            }
            val r = PlaceReminder(
                id = UUID.randomUUID().toString(),
                what = what.trim(),
                place = place.trim(),
                lat = spot.latitude,
                lon = spot.longitude,
                radiusM = radius,
                onArrive = onArrive,
                repeat = repeat,
            )
            val bad = PlaceReminders.problem(r.what, r.place, r.lat, r.lon, r.radiusM)
            val next = if (bad == null) PlaceReminders.add(list, r) else null
            when {
                bad != null -> said = bad
                next == null -> said = PlaceReminders.FULL
                else -> {
                    store.save(next)
                    list = next
                    PlaceAlerts.register(context, r)
                    what = ""
                    place = ""
                    said = PlaceReminders.SAVED
                }
            }
        }
    }

    val askLocation = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions(),
    ) { granted ->
        if (granted[Manifest.permission.ACCESS_FINE_LOCATION] == true) saveHere()
        else said = PlaceReminders.NEEDS_LOCATION
    }
    val askAllTheTime = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission(),
    ) { ok ->
        allTheTime = ok || PlaceAlerts.canWatchAllTheTime(context)
        if (allTheTime) PlaceAlerts.registerAll(context)
    }

    Section(PlaceReminders.HEADING) {
        Plate {
            Text(PlaceReminders.INTRO, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            Gap(8)
            TextInput(
                value = what,
                onValueChange = { what = it; said = null },
                label = PlaceReminders.WHAT_LABEL,
                modifier = Modifier.fillMaxWidth(),
            )
            Gap(6)
            TextInput(
                value = place,
                onValueChange = { place = it; said = null },
                label = PlaceReminders.PLACE_LABEL,
                placeholder = PlaceReminders.PLACE_HINT,
                modifier = Modifier.fillMaxWidth(),
            )
            Gap(8)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Choice(PlaceReminders.ARRIVE, onArrive) { onArrive = true }
                Choice(PlaceReminders.LEAVE, !onArrive) { onArrive = false }
            }
            Gap(6)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                PlaceReminders.RADII.forEach { m ->
                    Choice(PlaceReminders.radiusLabel(m), radius == m) { radius = m }
                }
            }
            Gap(6)
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween) {
                Text(PlaceReminders.REPEAT, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                Toggle(checked = repeat, onCheckedChange = { repeat = it })
            }
            if (!repeat) {
                Text(PlaceReminders.ONCE_NOTE, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            }
            Gap(8)
            Primary(
                text = PlaceReminders.SAVE,
                enabled = !finding && what.isNotBlank() && place.isNotBlank(),
                busy = finding,
                modifier = Modifier.fillMaxWidth(),
                onClick = {
                    if (PlaceAlerts.canFindPlaces(context)) {
                        saveHere()
                    } else {
                        askLocation.launch(
                            arrayOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION),
                        )
                    }
                },
            )
            said?.let {
                Gap(6)
                Text(
                    it,
                    style = MaterialTheme.typography.bodySmall,
                    color = if (it == PlaceReminders.SAVED || it == PlaceReminders.FINDING) chrome.textMid else chrome.warnInk,
                    modifier = Modifier.liveStatus(),
                )
            }
            if (list.isNotEmpty() && !allTheTime) {
                Gap(8)
                Text(PlaceReminders.BACKGROUND_NOTE, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                Gap(4)
                Secondary(
                    text = PlaceReminders.ALLOW_ALWAYS,
                    modifier = Modifier.fillMaxWidth(),
                    onClick = { askAllTheTime.launch(Manifest.permission.ACCESS_BACKGROUND_LOCATION) },
                )
            }
            Gap(10)
            if (list.isEmpty()) {
                Text(PlaceReminders.EMPTY, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
            }
            list.forEach { r ->
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween) {
                    Text(
                        PlaceReminders.summary(r),
                        style = MaterialTheme.typography.bodySmall,
                        color = chrome.textMid,
                        modifier = Modifier.weight(1f),
                    )
                    Quiet(PlaceReminders.DELETE) {
                        PlaceAlerts.unregister(context, r.id)
                        val next = PlaceReminders.remove(list, r.id)
                        store.save(next)
                        list = next
                    }
                }
                Gap(4)
            }
        }
    }
}

/** One of a small set of choices: the chosen one is drawn as the stronger button. */
@Composable
private fun Choice(text: String, chosen: Boolean, onClick: () -> Unit) {
    val marked = Modifier.semantics { selected = chosen }
    if (chosen) Primary(text = text, modifier = marked, onClick = onClick)
    else Secondary(text = text, modifier = marked, onClick = onClick)
}
