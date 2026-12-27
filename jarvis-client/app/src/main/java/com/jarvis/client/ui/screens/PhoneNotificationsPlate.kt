package com.jarvis.client.ui.screens

import android.content.Intent
import android.provider.Settings
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.data.CapturedNotifications
import com.jarvis.client.data.NotificationDigest
import com.jarvis.client.data.NotificationAllowList
import com.jarvis.client.data.NotificationAllowListStore
import com.jarvis.client.net.ApiError
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.PhoneNotifications
import com.jarvis.client.net.ScreenPlateText
import com.jarvis.client.net.SettingsCatalog
import com.jarvis.client.service.NotificationDigestNote
import com.jarvis.client.service.NotificationDigestSettings
import com.jarvis.client.ui.parts.FoldText
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.TextInput
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/**
 * "Reading phone notifications" ([PhoneNotifications], docs/JARVIS-API.md
 * §61; the owner's decision, CLAUDE.md 2026-09-26; built 2026-09-28): OFF
 * by default, ON is one approval card on the PC, OFF is instant - the same
 * shape as [WatchNotifySwitch] right above this section. This plate is the
 * ONE place this whole feature is explained, set up and reviewed:
 *   - the master switch (this route only; never sees a notification's text);
 *   - Android's own "Notification access" - explained in plain words BEFORE
 *     the button that opens that OS screen, because it is unusually broad;
 *   - the per-app allow list - empty by default, and the one place adding a
 *     banking or SMS/Messages app is refused outright, in words that say so.
 *
 * @param canAct the link is up and fresh: turning the switch ON waits for it.
 * @param notificationAccessGranted Android's own answer, re-read on resume.
 * @param onOpenNotificationAccess opens Android's "Notification access" screen.
 */
@Composable
internal fun PhoneNotificationsSwitch(canAct: Boolean, refresh: Int) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var reads by remember { mutableIntStateOf(0) }
    var enabled by remember { mutableStateOf<Boolean?>(null) }
    var why by remember { mutableStateOf<String?>(null) }
    var unsupported by remember { mutableStateOf(false) }
    var readError by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }

    val queue by JarvisRuntime.pending.collectAsState()
    val cardWaiting = PhoneNotifications.cardWaiting(queue.map { it.action })
    var seen by remember { mutableStateOf(false) }
    LaunchedEffect(cardWaiting) {
        val left = seen && !cardWaiting
        seen = cardWaiting
        if (left) reads += 1
    }
    LaunchedEffect(reads, refresh) {
        when (val r = JarvisRuntime.phoneNotificationsSettings()) {
            is ApiResult.Ok -> {
                enabled = PhoneNotifications.enabled(r.value)
                why = PhoneNotifications.whyLine(r.value)
                unsupported = false
                readError = null
            }
            is ApiResult.Failed -> {
                unsupported = r.error == ApiError.NotFound
                readError = if (unsupported) null else JarvisRuntime.noticeFor(r.error)
            }
        }
    }

    if (unsupported) {
        Text(
            "Your PC's Atlas does not have the phone notifications setting yet.",
            style = MaterialTheme.typography.bodySmall,
            color = chrome.textLo,
        )
        return
    }
    // The words come from the generated catalogue (net/SettingsCatalog.kt,
    // tools/gen_settings_cases.py) because this row's words are the PHONE's
    // own - no PC route sends them. The literals are the fallback, so a
    // missing catalogue row can never leave the switch blank.
    val row = SettingsCatalog.row("phone-notify")
    SwitchRow(
        title = row?.label ?: "Let your phone read notifications",
        big = true,
        detail = row?.detail ?: "Off by default. Atlas never sees a phone notification unless you turn " +
            "this on AND add at least one app below.",
        checked = enabled == true || cardWaiting,
        enabled = !busy && when {
            cardWaiting -> true
            enabled == true -> true
            enabled == false -> canAct
            else -> false
        },
        onChange = { want ->
            if (!(want && cardWaiting)) {
                busy = true
                said = null
                scope.launch {
                    try {
                        said = JarvisRuntime.setPhoneNotifications(want)
                    } finally {
                        busy = false
                        reads += 1
                    }
                }
            }
        },
    )
    Text(
        if (busy) "Asking your PC…" else if (cardWaiting) PhoneNotifications.waitingLine()
        else PhoneNotifications.stateLine(enabled),
        style = MaterialTheme.typography.bodySmall,
        color = if (cardWaiting) chrome.warnInk else chrome.textMid,
    )
    readError?.let {
        Text("Couldn't read this switch: $it", style = MaterialTheme.typography.labelSmall,
            color = chrome.warnInk)
    }
    why?.let {
        Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.warnInk)
    }
    said?.let {
        Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textMid,
            modifier = Modifier.liveStatus())
    }
}

/**
 * Explained BEFORE the button that opens Android's "Notification access"
 * screen is ever shown, always - `Settings.ACTION_NOTIFICATION_LISTENER_
 * SETTINGS` is unusually broad (once granted, this app COULD read every
 * notification on the phone; the allow list below, and Jarvis's own switch
 * above, are what actually narrows that down to nothing until the owner
 * chooses otherwise).
 */
@Composable
private fun NotificationAccessRow(granted: Boolean, onOpen: () -> Unit) {
    val chrome = LocalChrome.current
    Gap(10)
    Text(
        "Android's own permission",
        style = MaterialTheme.typography.labelLarge,
        color = chrome.textHi,
    )
    Gap(4)
    Text(
        "Reading notifications at all needs a phone-wide permission Android calls " +
            "\"Notification access\" - once granted, an app COULD see every notification " +
            "on the phone. Atlas's own switch above, and the list below (empty until you " +
            "add an app), are what actually limit it: nothing is read unless BOTH are set.",
        style = MaterialTheme.typography.bodySmall,
        color = chrome.textMid,
    )
    Gap(8)
    Text(
        if (granted) "Notification access: granted." else "Notification access: not granted yet.",
        style = MaterialTheme.typography.labelSmall,
        color = if (granted) chrome.textMid else chrome.warnInk,
    )
    Gap(8)
    Secondary(
        if (granted) "Open Android's Notification access screen" else "Turn on Notification access",
        modifier = Modifier.fillMaxWidth(),
        onClick = onOpen,
    )
}

/**
 * The per-app allow list - EMPTY BY DEFAULT (CLAUDE.md). Adding an app that
 * looks like a bank/payment app or the phone's own SMS/Messages app is
 * refused right here, in words, before anything is saved
 * ([NotificationAllowListStore.add] does the real check).
 */
@Composable
private fun AllowedAppsList() {
    val chrome = LocalChrome.current
    val context = LocalContext.current
    val store = remember { NotificationAllowListStore(context) }
    var version by remember { mutableIntStateOf(0) }
    var allowed by remember { mutableStateOf<List<String>>(emptyList()) }
    var picking by remember { mutableStateOf(false) }
    var query by remember { mutableStateOf("") }
    var message by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(version) { allowed = store.packages().sorted() }

    Gap(12)
    Text("Apps Atlas may read", style = MaterialTheme.typography.labelLarge, color = chrome.textHi)
    Gap(4)
    Text(
        "None, until you add one. Never a banking, brokerage or payment app, and never " +
            "your phone's own Messages (SMS) app - both are refused here, not just discouraged.",
        style = MaterialTheme.typography.bodySmall,
        color = chrome.textMid,
    )
    Gap(8)
    if (allowed.isEmpty()) {
        Text("No apps added yet.", style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
    } else {
        allowed.forEach { pkg ->
            Row(Modifier.fillMaxWidth().heightIn(min = 48.dp)) {
                // The app's own name (the package name only when Android will not say).
                val appName = remember(pkg) { labelOf(context, pkg) }
                Text(
                    appName,
                    style = MaterialTheme.typography.bodyMedium,
                    color = chrome.textHi,
                    modifier = Modifier.weight(1f),
                )
                // What was already captured from it goes too (audit A3).
                Quiet(
                    "Remove",
                    modifier = Modifier.semantics { contentDescription = ScreenPlateText.removeLabel(appName) },
                    onClick = {
                        store.remove(pkg)
                        CapturedNotifications(context).removeApp(pkg)
                        version += 1
                    },
                )
            }
        }
    }
    Gap(8)
    Secondary(
        if (picking) "Close the list" else "Add an app",
        modifier = Modifier.fillMaxWidth(),
        onClick = { picking = !picking; message = null; query = "" },
    )
    message?.let {
        Gap(6)
        Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.warnInk)
    }
    if (picking) {
        Gap(8)
        // Read off the main thread: it asks Android for every installed app and
        // each one's name, which on a phone with many apps froze the screen
        // (bug audit 2026-09-29). Null while it loads.
        val loaded by produceState<List<NotificationAllowListStore.InstalledApp>?>(
            initialValue = null, version,
        ) { value = withContext(Dispatchers.IO) { store.installedApps() } }
        val candidates = loaded
        if (candidates == null) {
            Text(
                "Looking for apps...",
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textLo,
            )
        } else if (candidates.isEmpty()) {
            Text(
                "No other apps found to add.",
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textLo,
            )
        } else {
            TextInput(value = query, onValueChange = { query = it }, placeholder = "Search apps")
            Gap(8)
            val shown = ScreenPlateText.filterApps(candidates, query, { it.label }, { it.packageName })
            if (shown.isEmpty()) {
                Text("No app matches that.", style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
            }
            LazyColumn(Modifier.fillMaxWidth().heightIn(max = 240.dp)) {
                items(shown, key = { it.packageName }) { app ->
                    Row(
                        Modifier.fillMaxWidth().heightIn(min = 48.dp),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        Text(
                            app.label,
                            style = MaterialTheme.typography.bodyMedium,
                            color = chrome.textHi,
                            modifier = Modifier.weight(1f),
                        )
                        Quiet(
                            "Add",
                            modifier = Modifier.semantics { contentDescription = ScreenPlateText.addLabel(app.label) },
                            onClick = {
                                message = when (store.add(app.packageName)) {
                                    is NotificationAllowList.AddResult.Added -> {
                                        version += 1
                                        picking = false
                                        null
                                    }
                                    is NotificationAllowList.AddResult.BlockedBanking ->
                                        "${app.label} looks like a banking, brokerage or " +
                                            "payment app, so it is refused here."
                                    is NotificationAllowList.AddResult.BlockedSms ->
                                        "${app.label} is (or acts as) this phone's text " +
                                            "message app, so it is never added."
                                    is NotificationAllowList.AddResult.AlreadyAdded ->
                                        "${app.label} is already on the list."
                                }
                            },
                        )
                    }
                }
            }
        }
    }
}

/**
 * What is kept on this phone, and "Delete captured notifications" - asks
 * "are you sure?" first, like Forget, because it cannot be undone (audit
 * A3). Never held on a stale link: it only deletes this phone's own copies.
 * Turning the switch off deletes them too ([JarvisRuntime] watches it).
 */
@Composable
private fun CapturedRow() {
    val chrome = LocalChrome.current
    val context = LocalContext.current
    val store = remember { CapturedNotifications(context) }
    val switchOn by JarvisRuntime.settings.phoneNotifications.collectAsState()
    var version by remember { mutableIntStateOf(0) }
    var count by remember { mutableIntStateOf(0) }
    var confirming by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(version, switchOn) {
        count = withContext(Dispatchers.IO) { store.count() }
    }

    Gap(12)
    Text(PhoneNotifications.keptLine(count), style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
    if (count > 0) {
        Gap(8)
        Quiet(
            PhoneNotifications.DELETE_LABEL,
            color = chrome.badInk,
            onClick = { confirming = true; said = null },
        )
        if (confirming) {
            Text(
                PhoneNotifications.deleteQuestion(count),
                style = MaterialTheme.typography.bodySmall,
                color = chrome.warnInk,
            )
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Quiet(PhoneNotifications.DELETE_YES, color = chrome.badInk, onClick = {
                    confirming = false
                    store.clear()
                    said = PhoneNotifications.DELETED
                    version += 1
                })
                Quiet(PhoneNotifications.DELETE_NO, onClick = { confirming = false })
            }
        }
    }
    said?.let {
        Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textMid,
            modifier = Modifier.liveStatus())
    }
}

/**
 * The notification digest (2026-12-13): "Show the digest" says, on this
 * screen, how many notifications came in over the last day and from which
 * apps; "Daily digest" turns on one quiet note a day with the same counts,
 * in the morning or the evening. Counts and app names only, never what a
 * notification said, and nothing reaches the PC. The same three things can be
 * typed in chat ("what did I miss on my phone", "turn on the daily digest",
 * "send the daily digest in the morning").
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun DigestRow() {
    val chrome = LocalChrome.current
    val context = LocalContext.current
    val store = remember { NotificationDigestSettings(context) }
    val readingOn by JarvisRuntime.settings.phoneNotifications.collectAsState()
    var on by remember { mutableStateOf(store.dailyOn) }
    var time by remember { mutableStateOf(store.time) }
    var shown by remember { mutableStateOf<String?>(null) }
    var said by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()

    // Keep the schedule matched to the switch, so a phone restored from a
    // backup or updated from an older build gets its daily job back.
    LaunchedEffect(Unit) { NotificationDigestNote.apply(context) }

    Gap(16)
    Text(DIGEST_HEADING, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
    Gap(6)
    Text(DIGEST_NOTE, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
    Gap(8)
    Secondary(
        "Show the digest",
        modifier = Modifier.fillMaxWidth(),
        onClick = {
            scope.launch {
                shown = withContext(Dispatchers.IO) {
                    val groups = if (readingOn) NotificationDigest.group(
                        CapturedNotifications(context).recent(), System.currentTimeMillis(),
                    ) else emptyList()
                    NotificationDigest.chatLine(readingOn, groups)
                }
            }
        },
    )
    shown?.let {
        Gap(6)
        Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textMid,
            modifier = Modifier.liveStatus())
    }
    Gap(10)
    SwitchRow(
        title = "Daily digest",
        detail = "One quiet note a day: how many came in, and from which apps. " +
            "Off by default. No note on a day when nothing came in.",
        checked = on,
        onChange = { want ->
            store.setDailyOn(want)
            on = want
            NotificationDigestNote.apply(context)
            said = if (want) NotificationDigest.saidOn(time) else NotificationDigest.SAID_OFF
        },
    )
    Text("When it comes", style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
    FlowRow(
        modifier = Modifier.semantics { contentDescription = "When the daily digest comes" },
        horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        NotificationDigest.Time.entries.forEach { choice ->
            Quiet(
                if (choice == time) "✓ ${choice.label}" else choice.label,
                onClick = {
                    store.setTime(choice)
                    time = choice
                    NotificationDigestNote.apply(context)
                    said = NotificationDigest.saidTime(choice, on)
                },
            )
        }
    }
    if (!readingOn) {
        Text(
            "Reading phone notifications is off above, so there is nothing to count yet.",
            style = MaterialTheme.typography.labelSmall,
            color = chrome.textLo,
        )
    }
    said?.let {
        Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textMid,
            modifier = Modifier.liveStatus())
    }
}

internal const val DIGEST_HEADING = "Notification digest"
internal const val DIGEST_NOTE =
    "A count of what came in over the last day, from the apps above. It names apps and " +
        "counts only, never what a notification said, and it stays on this phone."

/**
 * "Alerts and reminders on this phone": what the phone's own alerts are, the
 * one button that opens Android's own screen for them, and nothing else.
 *
 * "SEND TEST" MOVED OUT OF HERE (2026-10-10). It was a second copy of the
 * Test button the desktop's Notifications card has, and the parity audit
 * (GAP 1-6) asked for that card on the phone; the button now lives there, in
 * [PcNotifySection], under the desktop's own words ("Send test notification"),
 * with the same honest post-and-report it always had. Duplicating it here would
 * have left Settings with two buttons that do the same thing. The line it
 * writes when nothing was posted still names THIS button, which is above it.
 */
@Composable
private fun NotificationPreferencesRow() {
    val chrome = LocalChrome.current
    val context = LocalContext.current

    Gap(16)
    Text(
        "Alerts and reminders on this phone",
        style = MaterialTheme.typography.titleSmall,
        color = chrome.textHi,
    )
    Gap(6)
    FoldText(
        "Timers, scheduled reminders, and morning briefings go off while connected to your PC's Atlas. " +
            "Alarms and urgent alerts ring through Do Not Disturb when alarms are allowed on your phone. " +
            "If an alert arrives more than 10 minutes late, it appears as a silent \"Missed\" notice. " +
            "All of it needs Android's notification permission for Atlas: switched off, none of these " +
            "appear, and neither does an approval waiting for your answer.",
        style = MaterialTheme.typography.bodySmall,
        color = chrome.textMid,
    )
    Gap(10)
    Secondary(
        "Android notification settings",
        modifier = Modifier.fillMaxWidth(),
        onClick = {
            val intent = Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                .putExtra(Settings.EXTRA_APP_PACKAGE, context.packageName)
            runCatching { context.startActivity(intent) }
        },
    )
}

/**
 * "Phone notifications" - a section of its own, beside [WatchNotifySection].
 */
@Composable
internal fun PhoneNotificationsSection(
    canAct: Boolean = false,
    notificationAccessGranted: Boolean = false,
    onOpenNotificationAccess: () -> Unit = {},
) {
    var reads by remember { mutableIntStateOf(0) }
    Section("Phone notifications", trailing = { Quiet("Refresh", onClick = { reads += 1 }) }) {
        Plate {
            PhoneNotificationsSwitch(canAct = canAct, refresh = reads)
            NotificationAccessRow(granted = notificationAccessGranted, onOpen = onOpenNotificationAccess)
            AllowedAppsList()
            CapturedRow()
            DigestRow()
            NotificationPreferencesRow()
        }
    }
}
