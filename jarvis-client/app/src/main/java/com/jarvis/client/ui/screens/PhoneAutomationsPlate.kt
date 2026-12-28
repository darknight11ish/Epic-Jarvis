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
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.jarvis.client.data.PhoneAutomation
import com.jarvis.client.data.PhoneAutomationStore
import com.jarvis.client.data.PhoneAutomationWords
import com.jarvis.client.data.PhoneAutomations
import com.jarvis.client.data.PlaceReminder
import com.jarvis.client.data.PlaceReminderStore
import com.jarvis.client.data.PlaceReminders
import com.jarvis.client.service.PhoneAutomationAlerts
import com.jarvis.client.service.PlaceAlerts
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.Toggle
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome

/**
 * The automations on this phone (2026-12-27; data/PhoneAutomations.kt), on the
 * Local AI screen because that is the screen that works with no PC.
 *
 * A draft becomes live only from a button here - never by chat or voice. The
 * phone's location is asked for only from that tap.
 */
@Composable
internal fun PhoneAutomationsPlate() {
    val chrome = LocalChrome.current
    val context = LocalContext.current
    val changes by PhoneAutomationStore.changes.collectAsState()
    val store = remember { PhoneAutomationStore(context) }
    val list = remember(changes) { store.all() }
    val on = remember(changes) { store.enabled }
    var said by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf<String?>(null) }
    val places = remember { PlaceReminderStore(context) }
    var reminders by remember { mutableStateOf(places.all()) }
    var allTheTime by remember { mutableStateOf(PlaceAlerts.canWatchAllTheTime(context)) }
    // The draft a permission dialog was opened for.
    var waitingFor by remember { mutableStateOf<String?>(null) }

    fun finish(a: PhoneAutomation, lat: Double, lon: Double, standingThere: Boolean) {
        val approved = PhoneAutomations.approve(a, lat, lon, standingThere)
        if (approved.kind == PhoneAutomation.Kind.REMIND) {
            // A reminder is an ordinary place reminder, not a second list.
            val r = PlaceReminder(
                id = approved.id,
                what = approved.text,
                place = approved.place,
                lat = approved.lat,
                lon = approved.lon,
                radiusM = approved.radiusM,
                onArrive = approved.onArrive,
                repeat = approved.everyTime,
            )
            val bad = PlaceReminders.problem(r.what, r.place, r.lat, r.lon, r.radiusM)
            val next = if (bad == null) PlaceReminders.add(places.all(), r) else null
            said = when {
                bad != null -> bad
                next == null -> PlaceReminders.FULL
                else -> {
                    places.save(next)
                    reminders = next
                    PlaceAlerts.register(context, r)
                    store.save(PhoneAutomations.remove(store.all(), a.id))
                    PhoneAutomationWords.APPROVED_REMINDER
                }
            }
        } else {
            store.save(store.all().map { if (it.id == a.id) approved else it })
            PhoneAutomationAlerts.registerAll(context)
            said = PhoneAutomationWords.APPROVED
        }
    }

    /** [spot]: an already saved place, or null to use where the phone is now. */
    fun approve(a: PhoneAutomation, spot: Pair<Double, Double>?) {
        busy = a.id
        said = PhoneAutomationWords.FINDING
        PlaceAlerts.currentSpot(context) { here ->
            busy = null
            val lat = spot?.first ?: here?.latitude
            val lon = spot?.second ?: here?.longitude
            if (lat == null || lon == null) {
                said = PlaceReminders.NO_SPOT
                return@currentSpot
            }
            val standing = spot == null ||
                (here != null && PlaceReminders.distanceM(here.latitude, here.longitude, lat, lon) <= a.radiusM)
            finish(a, lat, lon, standing)
        }
    }

    val askLocation = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions(),
    ) { granted ->
        val a = store.all().firstOrNull { it.id == waitingFor }
        waitingFor = null
        if (granted[Manifest.permission.ACCESS_FINE_LOCATION] != true) {
            said = PlaceReminders.NEEDS_LOCATION
        } else if (a != null) {
            approve(a, PhoneAutomations.savedSpot(a.place, store.all(), places.all()))
        }
    }
    val askAllTheTime = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission(),
    ) { ok ->
        allTheTime = ok || PlaceAlerts.canWatchAllTheTime(context)
        if (allTheTime) {
            PhoneAutomationAlerts.registerAll(context)
            PlaceAlerts.registerAll(context)
        }
    }

    fun tapApprove(a: PhoneAutomation, spot: Pair<Double, Double>?) {
        if (PlaceAlerts.canFindPlaces(context)) {
            approve(a, spot)
        } else {
            waitingFor = a.id
            askLocation.launch(
                arrayOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION),
            )
        }
    }

    Section(PhoneAutomationWords.HEADING) {
        Plate {
            Text(PhoneAutomationWords.INTRO, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            Gap(6)
            Row(
                Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Text(PhoneAutomationWords.SWITCH, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                Toggle(
                    checked = on,
                    onCheckedChange = {
                        store.enabled = it
                        PhoneAutomationAlerts.registerAll(context)
                        said = PhoneAutomationWords.stateLine(it)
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
            Gap(8)
            if (list.isEmpty()) {
                Text(PhoneAutomationWords.EMPTY, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
            }
            list.forEach { a ->
                Text(
                    PhoneAutomations.summary(a),
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textMid,
                )
                if (!a.approved) {
                    Text(
                        PhoneAutomationWords.WAITING,
                        style = MaterialTheme.typography.labelSmall,
                        color = chrome.warnInk,
                    )
                    Gap(4)
                    Primary(
                        text = PhoneAutomationWords.APPROVE_HERE,
                        enabled = busy == null,
                        busy = busy == a.id,
                        modifier = Modifier.fillMaxWidth(),
                        onClick = { tapApprove(a, null) },
                    )
                    val saved = PhoneAutomations.savedSpot(a.place, list, reminders)
                    if (saved != null) {
                        Gap(4)
                        Secondary(
                            text = PhoneAutomationWords.APPROVE_SAVED,
                            modifier = Modifier.fillMaxWidth(),
                            onClick = { if (busy == null) tapApprove(a, saved) },
                        )
                    }
                }
                Quiet(PhoneAutomationWords.DELETE) {
                    PhoneAutomationAlerts.unregister(context, a.id)
                    store.save(PhoneAutomations.remove(store.all(), a.id))
                    said = null
                }
                Gap(6)
            }
            if (reminders.isNotEmpty()) {
                Gap(6)
                Text(
                    PhoneAutomationWords.REMINDERS_HEADING,
                    style = MaterialTheme.typography.labelSmall,
                    color = chrome.textLo,
                )
                reminders.forEach { r ->
                    Text(PlaceReminders.summary(r), style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                    Quiet(PhoneAutomationWords.DELETE) {
                        PlaceAlerts.unregister(context, r.id)
                        val next = PlaceReminders.remove(places.all(), r.id)
                        places.save(next)
                        reminders = next
                        said = null
                    }
                }
            }
            if ((list.any { it.approved } || reminders.isNotEmpty()) && !allTheTime) {
                Gap(8)
                Text(PlaceReminders.BACKGROUND_NOTE, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                Gap(4)
                Secondary(
                    text = PlaceReminders.ALLOW_ALWAYS,
                    modifier = Modifier.fillMaxWidth(),
                    onClick = { askAllTheTime.launch(Manifest.permission.ACCESS_BACKGROUND_LOCATION) },
                )
            }
        }
    }
}
