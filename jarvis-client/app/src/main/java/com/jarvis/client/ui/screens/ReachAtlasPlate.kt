package com.jarvis.client.ui.screens

import android.Manifest
import android.app.StatusBarManager
import android.bluetooth.BluetoothManager
import android.content.ComponentName
import android.content.Context
import android.content.pm.PackageManager
import android.graphics.drawable.Icon
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.R
import com.jarvis.client.data.PhoneExtras
import com.jarvis.client.data.PhoneTriggers
import com.jarvis.client.net.ReachWords
import com.jarvis.client.platform.PlatformReadiness
import com.jarvis.client.service.LiveTileService
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.theme.LocalChrome
import com.jarvis.client.widget.WidgetPin

/**
 * "Reach Atlas from anywhere" (Settings; the owner's pick of 2026-12-26):
 * every way to get to Atlas from outside the app, in one place, each with how
 * to use it and, where Android lets an app ask, a button that sets it up.
 * The words are [ReachWords], with no Android in them.
 *
 * Nothing here turns anything on by itself: the assistant role, the tile and
 * the widget each go through Android's own question, and reading the screen
 * stays behind Security's fingerprint or PIN. Nothing reaches the PC.
 */
@Composable
internal fun ReachAtlasSection(
    /** Android's "make Atlas the assistant" question. */
    onRequestAssistantRole: () -> Unit,
    /** Android's own assistant screen, for phones that refuse the question. */
    onOpenAssistantSettings: () -> Unit,
    assistantRoleNote: String?,
    onOpenSecurity: () -> Unit,
    /** Jumps to another Settings row (a SettingsJump key). */
    onOpenRow: (String) -> Unit,
) {
    val chrome = LocalChrome.current
    val context = LocalContext.current
    val security by JarvisRuntime.settings.security.collectAsState()
    val extras by JarvisRuntime.settings.extras.collectAsState()

    // Read again on every return to the app: the answer is given on Android's screens.
    var held by remember { mutableStateOf(PlatformReadiness.assistantRoleHeld(context)) }
    val owner = LocalLifecycleOwner.current
    DisposableEffect(owner) {
        val watch = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_RESUME) held = PlatformReadiness.assistantRoleHeld(context)
        }
        owner.lifecycle.addObserver(watch)
        onDispose { owner.lifecycle.removeObserver(watch) }
    }
    var tileNote by remember { mutableStateOf<String?>(null) }
    var widgetNote by remember { mutableStateOf<String?>(null) }

    Section(ReachWords.TITLE) {
        Plate {
            Text(ReachWords.ABOUT, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)

            Way(ReachWords.HOME_TITLE, ReachWords.home(held, security.screenRead))
            if (!held) {
                Gap(6)
                Secondary(ReachWords.MAKE_ASSISTANT, modifier = Modifier.fillMaxWidth(), onClick = onRequestAssistantRole)
                Gap(6)
                Secondary(ReachWords.ASSISTANT_SETTINGS, modifier = Modifier.fillMaxWidth(), onClick = onOpenAssistantSettings)
                assistantRoleNote?.let { Note(it) }
            } else if (!security.screenRead) {
                Gap(6)
                Secondary(ReachWords.SCREEN_SETTING, modifier = Modifier.fillMaxWidth(), onClick = onOpenSecurity)
            }

            if (held) {
                Gap(6)
                val panel = PhoneExtras.Switch.PANEL in extras
                SwitchRow(
                    title = ReachWords.PANEL_TITLE,
                    detail = ReachWords.PANEL,
                    checked = panel,
                    onChange = { JarvisRuntime.settings.setExtra(PhoneExtras.Switch.PANEL, it) },
                )
                if (panel) {
                    SwitchRow(
                        title = ReachWords.PANEL_LISTEN_TITLE,
                        detail = ReachWords.PANEL_LISTEN,
                        checked = PhoneExtras.Switch.PANEL_LISTEN in extras,
                        onChange = { JarvisRuntime.settings.setExtra(PhoneExtras.Switch.PANEL_LISTEN, it) },
                    )
                }
            }

            ReadsToYou(extras)

            Way(ReachWords.SHARE_TITLE, ReachWords.SHARE)
            Way(ReachWords.SELECT_TITLE, ReachWords.SELECT)

            Way(ReachWords.TILE_TITLE, ReachWords.TILE)
            Gap(6)
            Secondary(ReachWords.ADD_TILE, modifier = Modifier.fillMaxWidth()) {
                addLiveTile(context) { tileNote = it }
            }
            tileNote?.let { Note(it) }
            Gap(6)
            Secondary(ReachWords.MORE_TILES, modifier = Modifier.fillMaxWidth()) { onOpenRow("quick-tiles") }

            Way(ReachWords.WIDGET_TITLE, ReachWords.WIDGET)
            Gap(6)
            Secondary(ReachWords.ADD_WIDGET, modifier = Modifier.fillMaxWidth()) {
                widgetNote = WidgetPin.request(context, 0)
            }
            widgetNote?.let { Note(it) }

            Gap(14)
            SwitchRow(
                title = ReachWords.AUTO_TITLE,
                detail = ReachWords.AUTO,
                checked = PhoneExtras.Switch.CAR_AUTO in extras,
                onChange = { JarvisRuntime.settings.setExtra(PhoneExtras.Switch.CAR_AUTO, it) },
            )
            if (PhoneExtras.Switch.CAR_AUTO in extras) Note(ReachWords.AUTO_HOW)

            Way(ReachWords.LOCK_TITLE, ReachWords.LOCK)

            Way(ReachWords.ICON_TITLE, ReachWords.ICON)

            Way(ReachWords.FLOATING_TITLE, ReachWords.FLOATING)
            Gap(6)
            Secondary(ReachWords.FLOATING_SETTING, modifier = Modifier.fillMaxWidth()) { onOpenRow("floating-avatar") }
        }
    }
}

/** The phone's own triggers ([PhoneTriggers]): three switches and two device pickers. */
@Composable
private fun ReadsToYou(extras: Set<PhoneExtras.Switch>) {
    val settings = JarvisRuntime.settings
    val car by settings.triggerCar.collectAsState()
    val headphones by settings.triggerHeadphones.collectAsState()

    Way(ReachWords.READS_TITLE, ReachWords.READS)
    Gap(6)
    fun set(switch: PhoneExtras.Switch): (Boolean) -> Unit = { settings.setExtra(switch, it) }
    SwitchRow(
        title = ReachWords.CAR_TITLE,
        detail = ReachWords.CAR,
        checked = PhoneExtras.Switch.CAR_BRIEF in extras,
        onChange = set(PhoneExtras.Switch.CAR_BRIEF),
    )
    if (PhoneExtras.Switch.CAR_BRIEF in extras) {
        DevicePicker(ReachWords.PICK_CAR, car) { settings.setTriggerCar(it) }
    }
    SwitchRow(
        title = ReachWords.HEADPHONES_TITLE,
        detail = ReachWords.HEADPHONES,
        checked = PhoneExtras.Switch.HEADPHONES_MISSED in extras,
        onChange = set(PhoneExtras.Switch.HEADPHONES_MISSED),
    )
    if (PhoneExtras.Switch.HEADPHONES_MISSED in extras) {
        DevicePicker(ReachWords.PICK_HEADPHONES, headphones) { settings.setTriggerHeadphones(it) }
    }
    SwitchRow(
        title = ReachWords.NIGHT_TITLE,
        detail = ReachWords.NIGHT,
        checked = PhoneExtras.Switch.NIGHT_MISSED in extras,
        onChange = set(PhoneExtras.Switch.NIGHT_MISSED),
    )
}

/** Picks one paired Bluetooth device. Android's permission is asked for on the first tap. */
@Composable
private fun DevicePicker(
    label: String,
    chosen: PhoneTriggers.Device?,
    onPick: (PhoneTriggers.Device) -> Unit,
) {
    val context = LocalContext.current
    var listed by remember { mutableStateOf<List<PhoneTriggers.Device>?>(null) }
    var note by remember { mutableStateOf<String?>(null) }

    fun show() {
        val devices = pairedDevices(context)
        listed = devices
        note = if (devices.isEmpty()) ReachWords.NO_PAIRED else null
    }
    val ask = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        if (granted) show() else note = ReachWords.NEARBY_NEEDED
    }

    Gap(4)
    Secondary(chosen?.let { "$label (${it.name})" } ?: label, modifier = Modifier.fillMaxWidth()) {
        val allowed = context.checkSelfPermission(Manifest.permission.BLUETOOTH_CONNECT) ==
            PackageManager.PERMISSION_GRANTED
        if (allowed) show() else ask.launch(Manifest.permission.BLUETOOTH_CONNECT)
    }
    listed?.forEach { device ->
        Gap(4)
        Secondary(device.name, modifier = Modifier.fillMaxWidth()) {
            onPick(device)
            listed = null
        }
    }
    note?.let { Note(it) }
    Gap(6)
}

/** The phone's paired Bluetooth devices, or none if Android will not say. */
private fun pairedDevices(context: Context): List<PhoneTriggers.Device> = runCatching {
    context.getSystemService(BluetoothManager::class.java)?.adapter?.bondedDevices.orEmpty()
        .map { PhoneTriggers.Device(it.address, it.name?.takeIf { n -> n.isNotBlank() } ?: it.address) }
        .sortedBy { it.name.lowercase() }
}.getOrDefault(emptyList())

@Composable
private fun Way(title: String, words: String) {
    val chrome = LocalChrome.current
    Gap(14)
    Text(title, style = MaterialTheme.typography.labelLarge, color = chrome.textHi)
    Gap(4)
    Text(words, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
}

@Composable
private fun Note(words: String) {
    Gap(6)
    Text(words, style = MaterialTheme.typography.bodySmall, color = LocalChrome.current.textMid)
}

/** Android's own "add this tile?" question for the Atlas Live tile. */
private fun addLiveTile(context: Context, say: (String) -> Unit) {
    val manager = context.getSystemService(StatusBarManager::class.java)
    if (manager == null) {
        say(ReachWords.tile(null))
        return
    }
    runCatching {
        manager.requestAddTileService(
            ComponentName(context, LiveTileService::class.java),
            context.getString(R.string.live_tile_label),
            Icon.createWithResource(context, R.drawable.ic_notification),
            context.mainExecutor,
        ) { result -> say(ReachWords.tile(result)) }
    }.onFailure { say(ReachWords.tile(null)) }
}
