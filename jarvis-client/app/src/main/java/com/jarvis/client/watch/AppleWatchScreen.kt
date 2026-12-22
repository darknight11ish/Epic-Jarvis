// APPLE-WATCH-BRIDGE (docs/APPLE-WATCH-BRIDGE.md). Delete this folder to remove it.
package com.jarvis.client.watch

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.compose.ui.window.SecureFlagPolicy
import androidx.health.connect.client.PermissionController
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.Toggle
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.net.Inet4Address
import java.net.NetworkInterface
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import kotlin.math.roundToLong

/** The one card under Settings, Devices, that opens the Apple Watch screen. */
@Composable
fun AppleWatchEntry() {
    var open by rememberSaveable { mutableStateOf(false) }
    Section("Apple Watch") {
        Plate {
            Text(
                "Bring your Apple Watch's health readings to this phone, through your iPhone. Off until you turn it on.",
                style = MaterialTheme.typography.bodySmall,
                color = LocalChrome.current.textMid,
            )
            Gap(10)
            Primary(text = "Open Apple Watch", modifier = Modifier.fillMaxWidth()) { open = true }
        }
    }
    if (open) AppleWatchDialog { open = false }
}

/** `http://address:8484/telemetry` for each private address this phone holds. */
private fun addresses(): List<Pair<String, String>> = runCatching {
    NetworkInterface.getNetworkInterfaces().toList()
        .filter { it.isUp && !it.isLoopback && !it.name.startsWith("rmnet") && !it.name.startsWith("ccmni") }
        .flatMap { card -> card.inetAddresses.toList().map { card.name to it } }
        .filter { (_, a) -> a is Inet4Address && !a.isLinkLocalAddress && Receiver.allowedPeer(a) }
        .map { (name, a) ->
            val label = when {
                Receiver.isMesh(a) -> "Meshnet or Tailscale (works away from home too)"
                name.startsWith("wlan") -> "Home Wi-Fi"
                else -> "Other network ($name)"
            }
            label to "http://${a.hostAddress}:${Receiver.PORT}${Receiver.PATH}"
        }
}.getOrDefault(emptyList())

private val DAY = DateTimeFormatter.ofPattern("EEE d MMM")
private val CLOCK = DateTimeFormatter.ofPattern("EEE d MMM, HH:mm")

private fun howLong(seconds: Long): String = when {
    seconds < 90 -> "${seconds} seconds"
    seconds < 90 * 60 -> "${seconds / 60} minutes"
    seconds < 48 * 3600 -> "${seconds / 3600} hours"
    else -> "${seconds / 86_400} days"
}

@Composable
private fun AppleWatchDialog(onClose: () -> Unit) {
    val context = LocalContext.current
    val chrome = LocalChrome.current
    val store = remember { WatchStore(context) }
    val writer = remember { HealthWriter(context) }
    val scope = rememberCoroutineScope()

    var on by remember { mutableStateOf(store.enabled) }
    var password by remember { mutableStateOf(store.password()) }
    var showPassword by rememberSaveable { mutableStateOf(false) }
    var note by rememberSaveable { mutableStateOf("") }
    var confirmRemove by rememberSaveable { mutableStateOf(false) }
    val running by WatchReceiverService.running.collectAsState()
    val problem by WatchReceiverService.problem.collectAsState()
    val changed by WatchStore.historyChanges.collectAsState()
    val history = remember(changed) { store.history() }

    fun turnOn() {
        store.enabled = true
        on = true
        WatchReceiverService.startIfOn(context)
    }

    fun turnOff() {
        store.enabled = false
        on = false
        WatchReceiverService.stop(context)
    }

    val askHealth = rememberLauncherForActivityResult(PermissionController.createRequestPermissionResultContract()) { got ->
        if (got.isEmpty()) {
            note = "Nothing was allowed, so it stays off. You can allow it in Health Connect's own settings."
        } else {
            note = if (got.containsAll(HealthWriter.permissions)) "" else "Only the kinds you allowed will be saved."
            turnOn()
        }
    }

    // A switch left on, but the receiver not running (Android stopped it): start it again.
    LaunchedEffect(Unit) { if (store.enabled) WatchReceiverService.startIfOn(context) }

    Dialog(
        onDismissRequest = onClose,
        properties = DialogProperties(
            usePlatformDefaultWidth = false,
            // The password is not for screenshots while it is on the screen.
            securePolicy = if (showPassword) SecureFlagPolicy.SecureOn else SecureFlagPolicy.Inherit,
        ),
    ) {
        Column(
            Modifier.fillMaxSize().background(chrome.surface0).systemBarsPadding()
                .verticalScroll(rememberScrollState()).padding(16.dp),
        ) {
            val body = MaterialTheme.typography.bodySmall

            Secondary(text = "Close", modifier = Modifier.fillMaxWidth(), onClick = onClose)
            Gap(12)
            Section("Apple Watch") {
                Plate {
                    if (!writer.available()) {
                        Text("This phone has no Health Connect (it needs Android 14 or newer), so this cannot be used.",
                            style = body, color = chrome.textHi)
                    } else {
                        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                            Text("Receive readings from my iPhone", style = body, color = chrome.textHi,
                                modifier = Modifier.weight(1f))
                            Toggle(
                                checked = on,
                                enabled = on || password.isNotEmpty(),
                                onCheckedChange = { wanted ->
                                    if (wanted) askHealth.launch(HealthWriter.permissions) else turnOff()
                                },
                            )
                        }
                        Gap(8)
                        Text(
                            when {
                                password.isEmpty() -> "Make a password first (below)."
                                on && running -> "On. This phone is waiting for uploads."
                                on -> "On, but not waiting yet."
                                else -> "Off. Nothing is open and nothing is received."
                            },
                            style = body, color = chrome.textMid,
                        )
                        problem?.let { Gap(6); Text(it, style = body, color = chrome.textHi) }
                        if (note.isNotEmpty()) { Gap(6); Text(note, style = body, color = chrome.textHi) }
                    }
                }
            }
            Gap(12)
            Section("Password") {
                Plate {
                    if (password.isEmpty()) {
                        Primary(text = "Make a password", modifier = Modifier.fillMaxWidth()) {
                            if (!store.newPassword()) note = "A password could not be saved on this phone."
                            password = store.password()
                        }
                    } else {
                        SelectionContainer {
                            Text(if (showPassword) password else "Hidden",
                                style = MaterialTheme.typography.titleMedium, color = chrome.textHi)
                        }
                        Gap(8)
                        Secondary(text = if (showPassword) "Hide password" else "Show password",
                            modifier = Modifier.fillMaxWidth()) { showPassword = !showPassword }
                        Gap(8)
                        Secondary(text = "Make a new password", modifier = Modifier.fillMaxWidth()) {
                            store.newPassword()
                            password = store.password()
                            note = "New password made. Type it into the iPhone app again; the old one no longer works."
                        }
                    }
                }
            }
            Gap(12)
            Section("Set up your iPhone") {
                Plate {
                    val found = remember(on) { addresses() }
                    Text("Address to type in:", style = body, color = chrome.textMid)
                    if (found.isEmpty()) {
                        Text("No home Wi-Fi or Meshnet address right now. Connect this phone, then open this again.",
                            style = body, color = chrome.textHi)
                    }
                    for ((label, url) in found) {
                        Gap(6)
                        Text(label, style = body, color = chrome.textLo)
                        SelectionContainer { Text(url, style = MaterialTheme.typography.titleSmall, color = chrome.textHi) }
                    }
                    Gap(10)
                    listOf(
                        "1. On the iPhone, install the app \"Health Auto Export\" and let it read your health data. " +
                            "Its automatic uploads need its paid plan or free trial.",
                        "2. In it, make a new Automation and choose \"REST API\".",
                        "3. URL: the address above.",
                        "4. Add a header. Key: Authorization. Value: Bearer, a space, then the password above.",
                        "5. Format: JSON. Turn on \"Summarize Data\" and group by minutes. Keep these the same " +
                            "once chosen, or readings can be counted twice. Turn on \"Batch Requests\".",
                        "6. Choose: heart rate, resting heart rate, steps, walking and running distance, active " +
                            "energy, flights climbed, blood oxygen, respiratory rate, sleep analysis.",
                        "7. Turn this switch on, then run the automation once by hand.",
                    ).forEach { Text(it, style = body, color = chrome.textHi); Gap(4) }
                    Text(
                        "The names in the iPhone app may be a little different. iPhones often send only while " +
                            "unlocked or charging. Use home Wi-Fi or Meshnet only: on a shared Wi-Fi the upload " +
                            "is not scrambled.",
                        style = body, color = chrome.textLo,
                    )
                }
            }
            Gap(12)
            val zone = ZoneId.systemDefault()
            val today = LocalDate.now(zone)
            Section("Last reading received") {
                Plate {
                    val at = history.lastReceived
                    Text(at?.let { CLOCK.format(it.atZone(zone)) } ?: "Nothing has arrived yet.",
                        style = body, color = chrome.textHi)
                    if (history.lastLine.isNotEmpty()) {
                        Gap(4); Text(history.lastLine, style = body, color = chrome.textMid)
                    }
                }
            }
            Gap(12)
            Section("Recent readings") {
                Plate {
                    val s = history.summary(today)
                    Text("Today: ${s.stepsToday} steps, ${(s.distanceTodayMeters / 10).roundToLong() / 100.0} km, " +
                        "${s.activeKcalToday.roundToLong()} active kcal.", style = body, color = chrome.textHi)
                    for ((kind, pair) in s.latest) {
                        val (at, value) = pair
                        val words = when (kind) {
                            Kind.SLEEP -> "${value.roundToLong() / 60} h ${value.roundToLong() % 60} min asleep"
                            Kind.SPO2 -> "${value.roundToLong()} percent"
                            Kind.RESPIRATORY_RATE -> "${value.roundToLong()} breaths a minute"
                            else -> "${value.roundToLong()} beats a minute"
                        }
                        Gap(4)
                        Text("${kind.label}: $words (${CLOCK.format(Instant.ofEpochSecond(at.epochSecond).atZone(zone))})",
                            style = body, color = chrome.textHi)
                    }
                }
            }
            Gap(12)
            Section("Test for one week") {
                Plate {
                    Text("Leave it on for seven days, then look here. \"Late\" is how long after a reading was " +
                        "taken it arrived. The first upload of older days looks very late; that is expected.",
                        style = body, color = chrome.textMid)
                    for (day in history.week(today)) {
                        Gap(8)
                        Text(if (day.date == today) "Today" else DAY.format(day.date),
                            style = MaterialTheme.typography.labelLarge, color = chrome.textHi)
                        if (day.counts.isEmpty()) {
                            Text("Nothing arrived.", style = body, color = chrome.textLo)
                        } else {
                            Text(day.counts.entries.joinToString(", ") { "${it.key.label}: ${it.value}" },
                                style = body, color = chrome.textMid)
                            val typical = day.typicalDelaySec
                            val longest = day.longestDelaySec
                            if (typical != null && longest != null) {
                                Text("Usually ${howLong(typical)} late, at most ${howLong(longest)}.",
                                    style = body, color = chrome.textMid)
                            }
                        }
                    }
                }
            }
            Gap(12)
            Section("Remove") {
                Plate {
                    Text("Turns this off, deletes every health record Atlas wrote into Health Connect, and " +
                        "Atlas's own list of what arrived. Records from other apps are not touched.",
                        style = body, color = chrome.textMid)
                    Gap(8)
                    Secondary(
                        text = if (confirmRemove) "Are you sure? Tap again to remove" else "Remove all watch data Atlas saved",
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        if (!confirmRemove) {
                            confirmRemove = true
                        } else {
                            confirmRemove = false
                            turnOff()
                            scope.launch {
                                val left = withContext(Dispatchers.IO) { writer.deleteAll() }
                                store.clearHistory()
                                note = if (left.isEmpty()) {
                                    "Removed."
                                } else {
                                    "Atlas's own list is removed, but Android did not let it delete: " +
                                        left.joinToString { it.label } +
                                        ". Delete those in Android's Health Connect settings."
                                }
                            }
                        }
                    }
                }
            }
            Gap(24)
        }
    }
}
