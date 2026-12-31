package com.jarvis.client.ui.screens

import com.jarvis.client.ui.theme.liquidField
import com.jarvis.client.ui.theme.LocalLiquid
import com.jarvis.client.ui.theme.LocalAccent
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.jarvis.client.BuildConfig
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.LinkState
import com.jarvis.client.net.BatteryRules
import com.jarvis.client.net.ReleaseNotes
import com.jarvis.client.net.UpdateCheck
import com.jarvis.client.net.VoiceStatus
import com.jarvis.client.net.VoiceStrict
import com.jarvis.client.net.WakeWord
import com.jarvis.client.platform.DisplayRate
import com.jarvis.client.platform.PlatformReadiness
import com.jarvis.client.platform.ReadinessItem
import com.jarvis.client.service.WakeListen
import com.jarvis.client.ui.parts.Dot
import com.jarvis.client.ui.parts.Field
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.ScrollToKeyOnce
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.ageText
import com.jarvis.client.ui.parts.rememberTickingNow
import com.jarvis.client.ui.theme.LocalChrome
import com.jarvis.client.voice.OrtWakeModels
import com.jarvis.client.voice.StrictVoice
import com.jarvis.client.voice.VoiceTraining
import kotlinx.coroutines.delay

/**
 * What the Connection card shows: the link as the rest of the app sees it.
 *
 * Home's status line opens this screen so the owner can find out why the link
 * is down, and the screen used to say nothing about the link at all. The
 * token is deliberately not here, not even as "set" or a masked tail: the
 * pairing screen already says whether one is stored, and this card has no
 * reason to touch it.
 *
 * @param host the desktop address that is saved and in use - not one being
 *   typed on the pairing screen.
 * @param paired whether this phone has a desktop and a token at all.
 * @param detail why the link is down, as the runtime reported it, or null.
 */
data class ConnectionInfo(
    val host: String,
    val paired: Boolean,
    val link: LinkState,
    val stale: Boolean,
    val detail: String?,
    /** "Tailscale (or Meshnet) is off on this phone", or null ([com.jarvis.client.LinkWords.vpnOffLine]). */
    val vpnLine: String? = null,
)

/**
 * The four §3.1 items, reported rather than assumed — plus the two the audit
 * added.
 *
 * Three of the originals fail silently and look like something else: cleartext
 * looks like a network outage, a denied notification looks like the service not
 * running, and Doze looks like the backend going away. This screen exists so
 * they are visible on the device rather than inferred from a symptom.
 *
 * Order is by what needs doing, not by when a check was written: the
 * Connection card first (it is the question Home sends people here to
 * answer), then anything warning, then the rest. Each fix button sits inside
 * the card that explains it. They used to share a strip at the bottom,
 * a third of the width each, far from the reason to press them.
 */
@Composable
fun ReadinessScreen(
    items: List<ReadinessItem>,
    onRequestNotifications: () -> Unit,
    onRequestBatteryExemption: () -> Unit,
    onStartService: () -> Unit,
    onBack: () -> Unit,
    /** Null hides the button entirely - this phone has no assistant role to
     *  request at all, or Atlas already holds it. */
    onRequestAssistantRole: (() -> Unit)? = null,
    /**
     * Asks Android for local network access. Only ever offered when the
     * platform actually gates it - on Android 16 and 17 the row reads "nothing
     * to do" and no button is drawn, because the permission does not exist
     * there and a permanent unfixable warning is worse than none. Null hides
     * the button.
     */
    onRequestLocalNetwork: (() -> Unit)? = null,
    /**
     * Opens Android's own screen for choosing the assistant app. Offered
     * beside the role request because the request is not always answerable:
     * the owner's phone reports the role as available, then its own permission
     * controller refuses with "Role is not requestable" and draws nothing
     * (measured on the attached handset, 2026-10-09). Null hides the button.
     */
    onOpenAssistantSettings: (() -> Unit)? = null,
    /** What the last role request ended up doing, or null - drawn in that card. */
    assistantRoleNote: String? = null,
    /** What the last "Start link" tap ended up doing, or null - drawn in that card. */
    linkStartNote: String? = null,
    /** The desktop's wake word, as three states — never as a boolean. */
    wakeWord: WakeWord = WakeWord.UNKNOWN,
    /** A card to turn it on is waiting for the owner. */
    wakeWordPending: Boolean = false,
    /** What this phone's own "Hey Atlas" listener is doing. */
    phoneListening: WakeListen = WakeListen.Off,
    /**
     * Opens Settings, Voice, where the switches (turn "Hey Atlas" on or off,
     * Listen on this phone, interrupting, "One moment", the "I heard you"
     * sound) now are. Null hides the button.
     */
    onOpenVoiceSettings: (() -> Unit)? = null,
    modifier: Modifier = Modifier,
    /** The link, for the Connection card. Null hides the card. */
    connection: ConnectionInfo? = null,
    /** A reconnect the owner asked for - the same call as Home's Retry. Null hides it. */
    onReconnect: (() -> Unit)? = null,
    /** Opens pairing again with the saved host filled in. Null hides it. */
    onChangeDesktop: (() -> Unit)? = null,
    /** The desktop's voice status, for the "Your voice" card. Null hides the card. */
    voiceStatus: VoiceStatus? = null,
    /** Whether that status is a real answer rather than the refusing defaults. */
    voiceAnswered: Boolean = false,
    /** Opens "Train my voice". Null hides the button. */
    onTrainVoice: (() -> Unit)? = null,
    /** The stricter voice check, from the same status read. */
    voiceStrict: VoiceStrict.View = VoiceStrict.View(),
    /** Opens "Voice check" (how strict, private answers, the repeat test). Null hides the button. */
    onVoiceCheck: (() -> Unit)? = null,
    /** Opens "Atlas's voice" (custom voices). Null hides the button. */
    onVoices: (() -> Unit)? = null,
    /** One line on what Security has on (`SecurityRules.summary`). Null hides the card. */
    securitySummary: String? = null,
    /** Opens Security. */
    onOpenSecurity: () -> Unit = {},
    /** The last update check (`net/UpdateCheck.kt`). Null hides the card. */
    update: UpdateCheck.State? = null,
    /** "Check for new versions" - on by default. */
    updateChecks: Boolean = true,
    onUpdateChecks: (Boolean) -> Unit = {},
    /** Opens the release page in the browser. */
    onOpenRelease: () -> Unit = {},
    /**
     * What the Download button is doing (`platform/UpdateChecker.kt`): idle,
     * fetching a newer build, ready to install, or refused. Null hides the
     * download line entirely (an older caller, or a screen with no updater).
     */
    updateDownload: UpdateCheck.Download? = null,
    /** The owner pressed Download. Nothing is fetched before this. */
    onDownloadUpdate: () -> Unit = {},
    /** The owner pressed Install on a VERIFIED download. */
    onInstallUpdate: () -> Unit = {},
    /** True while a question to GitHub is out. */
    updateChecking: Boolean = false,
    /** The owner pressed "Check now". */
    onCheckUpdate: () -> Unit = {},
    /**
     * Opens the phone's own Settings screen (ease-of-use audit 2026-09-27,
     * row 16), where "How Atlas talks", web search and the other settings
     * that used to sit under Brain's "Settings" group now live, alongside
     * voice, security and appearance. Null draws no way in. Nothing already
     * on this screen moved - the voice and Security cards below still work
     * exactly as they did.
     */
    onOpenSettings: (() -> Unit)? = null,
    /**
     * "Open connection" or "open updates" by voice or chat
     * ([com.jarvis.client.ui.OpenPlace]): the item key to bring into view
     * once ("connection" or "this-app"), or null for the top.
     */
    initialSection: String? = null,
    /** Called once [initialSection] has been acted on, so it is not acted on again. */
    onSectionConsumed: () -> Unit = {},
) {
    val chrome = LocalChrome.current
    val listState = rememberLazyListState()
    ScrollToKeyOnce(listState, initialSection, onDone = onSectionConsumed)
    // Split rather than re-sorted, so within each group the order stays the
    // one PlatformReadiness wrote.
    val warnings = remember(items) { items.filter { it.state == ReadinessItem.State.WARN } }
    val others = remember(items) { items.filter { it.state != ReadinessItem.State.WARN } }

    // Which button belongs in which card. A local function rather than a
    // field on ReadinessItem, because the callbacks live here and the item
    // only names which fix it wants.
    fun fixFor(item: ReadinessItem): CardFix? = when (item.fix) {
        ReadinessItem.Fix.NOTIFICATIONS ->
            if (item.state == ReadinessItem.State.WARN) {
                CardFix("Allow notifications", warn = true, onClick = onRequestNotifications)
            } else {
                null
            }
        ReadinessItem.Fix.BATTERY ->
            if (item.state == ReadinessItem.State.WARN) {
                CardFix(PlatformReadiness.KEEP_LINK_ALIVE, warn = true, onClick = onRequestBatteryExemption)
            } else {
                null
            }
        ReadinessItem.Fix.START_LINK ->
            CardFix(
                "Start link",
                warn = item.state == ReadinessItem.State.WARN,
                onClick = onStartService,
                note = linkStartNote,
            )
        ReadinessItem.Fix.ASSISTANT_ROLE ->
            onRequestAssistantRole?.let {
                CardFix(
                    "Set Atlas as the assistant app",
                    warn = false,
                    onClick = it,
                    alternative = onOpenAssistantSettings?.let { open ->
                        CardFix.Alternative("Open Android's assistant settings", open)
                    },
                    note = assistantRoleNote,
                )
            }
        ReadinessItem.Fix.LOCAL_NETWORK ->
            // Only ever reached in the WARN state: the row itself passes no fix
            // at all when local network access is not gated or already allowed.
            onRequestLocalNetwork?.let {
                CardFix("Allow local network", warn = true, onClick = it)
            }
        null -> null
    }

    Column(modifier.fillMaxSize().background(chrome.surface0).liquidField(LocalLiquid.current, LocalAccent.current, chrome.cloudInk).navigationBarsPadding()) {
        TopBar("Platform checks", onBack, subtitle = "What this phone will and will not allow")

        LazyColumn(
            Modifier.weight(1f).fillMaxWidth(),
            state = listState,
            contentPadding = PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            if (connection != null) {
                item(key = "connection") {
                    ConnectionCard(
                        info = connection,
                        onReconnect = onReconnect,
                        onChangeDesktop = onChangeDesktop,
                    )
                }
            }
            if (onOpenSettings != null) {
                item(key = "settings-pointer") { SettingsPointerCard(onOpenSettings) }
            }
            items(warnings, key = { it.title }) { ReadinessCard(it, fixFor(it)) }
            if (voiceStatus != null) {
                item(key = "your-voice") {
                    YourVoiceCard(voiceStatus, voiceAnswered, onTrainVoice, voiceStrict, onVoiceCheck, onVoices)
                }
            }
            item(key = "wake-word") {
                WakeWordSummaryCard(
                    state = wakeWord,
                    pending = wakeWordPending,
                    phone = phoneListening,
                    onOpenVoiceSettings = onOpenVoiceSettings,
                )
            }
            if (securitySummary != null) {
                item(key = "security") { SecurityCard(securitySummary, onOpenSecurity) }
            }
            items(others, key = { it.title }) { ReadinessCard(it, fixFor(it)) }
            item(key = "frame-rate") { FrameRateCard() }
            item(key = "idle-ping") { IdlePingCard() }
            item(key = "battery-saving") { BatteryCard() }
            if (update != null) {
                item(key = "this-app") {
                    ThisAppCard(
                        update, updateChecks, onUpdateChecks, onOpenRelease, updateDownload,
                        onDownloadUpdate, onInstallUpdate, updateChecking, onCheckUpdate,
                    )
                }
            }
            // "Update Atlas" (2026-12-08; docs/JARVIS-API.md section 226): the
            // update of the PC's Atlas, kept beside the update of this app so
            // "open updates" lands on both, with each saying which one it is.
            // Always drawn: a PC too old for the route says so in its own words.
            item(key = "pc-update") {
                UpdateSection(canAct = JarvisRuntime.actionBlocker() == null)
            }
            item(key = "update-atlas-means") { UpdateAtlasMeansCard() }
        }
    }
}

/**
 * What "update Atlas" said on this phone does when it names no device
 * (2026-12-26, the owner's "All, ask by default"). Saying "when I say update
 * Atlas, update both" changes the same setting.
 */
@Composable
private fun UpdateAtlasMeansCard() {
    val chrome = LocalChrome.current
    val mode by JarvisRuntime.settings.updateAtlasMeans.collectAsState()
    Plate {
        Text(
            "When you say \"update Atlas\" on this phone",
            style = MaterialTheme.typography.titleSmall,
            color = chrome.textHi,
        )
        Gap(6)
        Text(
            "For words that name no device. \"Update my phone\", \"update my PC\" and " +
                "\"update both\" always do what they say.",
            style = MaterialTheme.typography.bodySmall,
            color = chrome.textMid,
        )
        for (choice in com.jarvis.client.net.UpdateAtlasMeaning.Mode.entries) {
            Gap(10)
            val picked = choice == mode
            if (picked) {
                Primary(
                    text = choice.label,
                    modifier = Modifier.fillMaxWidth(),
                    onClick = {},
                )
            } else {
                Secondary(
                    text = choice.label,
                    color = chrome.textMid,
                    modifier = Modifier.fillMaxWidth(),
                    onClick = { JarvisRuntime.settings.setUpdateAtlasMeans(choice) },
                )
            }
            Gap(4)
            Text(choice.detail, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        }
    }
}

/** A fix button, as it will be drawn inside its card. */
private data class CardFix(
    val label: String,
    val warn: Boolean,
    val onClick: () -> Unit,
    /**
     * A second, always-available route drawn quietly under the main button.
     * The assistant card is the reason this exists: its main button goes
     * through the platform's role request, which some phones refuse without
     * showing anything, and this is the way in that still works there.
     */
    val alternative: Alternative? = null,
    /** A line the last tap on this card produced, or null. Shown under the buttons. */
    val note: String? = null,
) {
    data class Alternative(val label: String, val onClick: () -> Unit)
}

/**
 * The link, in words, with the two things that can be done about it.
 *
 * The state names are the same ones Home's status line uses, and each comes
 * with what it means for approving: that is the part rule 4 turns on, and the
 * owner should not have to know the rule to understand why Approve is grey.
 */
@Composable
private fun ConnectionCard(
    info: ConnectionInfo,
    onReconnect: (() -> Unit)?,
    onChangeDesktop: (() -> Unit)?,
) {
    val chrome = LocalChrome.current
    val tint = when {
        !info.paired -> chrome.warnInk
        info.link == LinkState.OFFLINE -> chrome.badInk
        info.link == LinkState.RECONNECTING || info.stale -> chrome.warnInk
        else -> chrome.okInk
    }
    val word = when {
        !info.paired -> "Not paired"
        info.link == LinkState.OFFLINE -> "Offline"
        info.link == LinkState.RECONNECTING -> "Reconnecting"
        // The same word Home's status line and the desktop use for this
        // state (LinkWords.CATCHING_UP). It used to say Stale here while
        // Home said "Catching up…" - two names for one thing.
        info.stale -> "Catching up…"
        else -> "Connected"
    }
    val line = when {
        !info.paired ->
            "This phone is not paired with a desktop yet. Go back to type the " +
                "desktop's address and token."
        info.link == LinkState.OFFLINE ->
            "Atlas cannot reach your desktop. Approving is blocked until it " +
                "reconnects."
        info.link == LinkState.RECONNECTING ->
            "Atlas lost the desktop and is trying again. Approving is blocked " +
                "until it is back."
        info.stale ->
            "Connected, but updates have stopped arriving, so what you see may be " +
                "out of date. Approving is blocked until they resume."
        else -> "Connected, and updates are arriving."
    }
    // Only while something is wrong. The runtime clears it when the link comes
    // up, but a last reason shown beside "Connected" would read as a current one.
    val problem = info.detail?.takeIf { info.link != LinkState.CONNECTED || info.stale }
    var showTechnical by rememberSaveable { mutableStateOf(false) }

    Plate {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Dot(tint)
            Spacer(Modifier.width(10.dp))
            Text("Connection", style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
            Spacer(Modifier.weight(1f))
            Text(word, style = MaterialTheme.typography.labelMedium, color = tint)
        }
        Gap(6)
        Text(line, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        Gap(6)
        Field("Desktop", info.host.ifBlank { "Not set" }, machine = info.host.isNotBlank())

        // The likeliest reason the link is down, and the one fix the owner can
        // make in one tap: switch Tailscale or Meshnet back on.
        val vpnLine = info.vpnLine?.takeIf { info.paired && info.link != LinkState.CONNECTED }
        if (vpnLine != null) {
            Gap(6)
            Text(vpnLine, style = MaterialTheme.typography.bodySmall, color = chrome.warnInk)
        }

        if (problem != null) {
            Gap(6)
            Text(
                plainReason(problem),
                style = MaterialTheme.typography.bodySmall,
                color = chrome.warnInk,
            )
            Quiet(
                if (showTechnical) "Hide technical detail" else "Technical detail",
                color = chrome.textMid,
            ) { showTechnical = !showTechnical }
            if (showTechnical) {
                Text(
                    "Reported by the link: $problem",
                    style = MaterialTheme.typography.labelSmall,
                    color = chrome.textMid,
                )
            }
        }

        if (info.paired && onReconnect != null) {
            Gap(12)
            Primary(
                text = "Reconnect",
                modifier = Modifier.fillMaxWidth(),
                onClick = onReconnect,
            )
        }
        if (onChangeDesktop != null) {
            Gap(8)
            // Secondary (visual-5): Reconnect above is the usual answer, and
            // this is the second choice beside it.
            Secondary(
                text = "Change desktop or token",
                color = chrome.textMid,
                modifier = Modifier.fillMaxWidth(),
                onClick = onChangeDesktop,
            )
            Gap(4)
            Text(
                "Your current desktop and token stay saved until new ones connect.",
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textMid,
            )
        }
    }
}

/**
 * The runtime's reason for a dropped link, in words the owner can act on.
 *
 * The strings matched here are written in `net/EventStream.kt` and
 * `JarvisRuntime.kt`. Anything not recognised is shown as it came, so a new
 * reason is never hidden - only left unexplained.
 */
private fun plainReason(detail: String): String = when {
    // The PC said why (docs/PAIRING-DESIGN.md §5.3): removed, or the old
    // shared key retired. Its own sentence, which names what to do.
    detail == "Token refused" && com.jarvis.client.net.KeyRefusal.words() != null ->
        com.jarvis.client.net.KeyRefusal.words()!!
    detail == "Token refused" ->
        "Your PC didn't accept this phone's key. Pair again with the QR code in " +
            "Settings, Devices, on your PC."
    detail.startsWith("No keepalive for ") ->
        "The desktop went quiet: nothing has been heard from it for " +
            detail.removePrefix("No keepalive for ") + "."
    detail == "This server has no event stream" ->
        "Something answered at that address, but it is not an Atlas desktop that " +
            "sends live updates."
    detail.startsWith("Server said ") ->
        "The desktop answered with an error (" + detail.removePrefix("Server said ") + ")."
    else -> "Last problem: $detail"
}

/**
 * Whether Atlas knows the owner's voice, and the way to teach it.
 *
 * Here rather than on Home because this is where the phone's other voice
 * setting (the wake word) already lives, and because the talk button on Home
 * is hidden until training is done - so Home cannot be where the reason is.
 * The talk button's own reason (`listening.push_to_talk_why`) is shown too:
 * after training it may still be hidden, for example because the PC has no
 * speech-to-text set up, and that should be findable.
 */
@Composable
private fun YourVoiceCard(
    status: VoiceStatus,
    answered: Boolean,
    onTrain: (() -> Unit)?,
    strict: VoiceStrict.View,
    onVoiceCheck: (() -> Unit)?,
    onVoices: (() -> Unit)?,
) {
    val chrome = LocalChrome.current
    val trained = answered && status.available && status.gate.enrolled &&
        !status.gate.needsRetraining
    Plate {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Dot(if (trained) chrome.okInk else chrome.warnInk)
            Spacer(Modifier.width(10.dp))
            Text("Your voice", style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
            Spacer(Modifier.weight(1f))
            Text(
                when {
                    !answered -> "Unknown"
                    trained -> "Trained"
                    else -> "Not trained"
                },
                style = MaterialTheme.typography.labelMedium,
                color = if (trained) chrome.okInk else chrome.warnInk,
            )
        }
        Gap(6)
        Text(
            VoiceTraining.stateLine(status, answered),
            style = MaterialTheme.typography.bodySmall,
            color = chrome.textMid,
        )
        StrictVoice.nowLine(strict)?.let {
            Gap(4)
            Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        }
        VoiceTraining.lastLine(status.gate.training.last, strict.last, strict)?.let {
            Gap(4)
            Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        }
        VoiceTraining.basicCheckLine(status, answered)?.let {
            Gap(6)
            Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.warnInk)
        }
        StrictVoice.modelLine(strict)?.let {
            Gap(6)
            Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.warnInk)
        }
        val why = status.listening.pushToTalkWhy
        // Only once trained: before that the line above already says why, and
        // the desktop's sentence points at this very card.
        if (trained && !status.canPushToTalk && why.isNotBlank()) {
            Gap(6)
            Text(
                "Talk button on Home: hidden. $why",
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textMid,
            )
        }
        if (onTrain != null) {
            Gap(12)
            Primary(
                text = if (trained) "Train my voice again" else "Train my voice",
                modifier = Modifier.fillMaxWidth(),
                onClick = onTrain,
            )
        }
        // The stricter check's settings and test - only on a PC that has them.
        if (onVoiceCheck != null && (strict.settings || strict.measure)) {
            Gap(8)
            Secondary(
                text = "Voice check: how strict, private answers",
                modifier = Modifier.fillMaxWidth(),
                onClick = onVoiceCheck,
            )
        }
        if (onVoices != null) {
            Gap(8)
            Secondary(
                text = "Atlas's voice",
                modifier = Modifier.fillMaxWidth(),
                onClick = onVoices,
            )
        }
    }
}

/**
 * "Wake phrase: Hey Atlas." on Platform checks: only the STATUS (a check), and a
 * button to Settings, Voice, where the switches now are ([WakeWordSwitchesCard]).
 * Nothing here changes anything. The sentence is the owner's ruling of
 * 2026-11-21: simple and factual, with no promise about an unshipped model
 * (decisions.d/2026-11-21-wake-copy-hey-jarvis.md).
 */
@Composable
private fun WakeWordSummaryCard(
    state: WakeWord,
    pending: Boolean,
    phone: WakeListen,
    onOpenVoiceSettings: (() -> Unit)?,
) {
    val chrome = LocalChrome.current
    val tint = when {
        state == WakeWord.ON -> chrome.warnInk
        state == WakeWord.OFF && pending -> chrome.warnInk
        state == WakeWord.OFF -> chrome.okInk
        else -> chrome.textMid
    }
    Plate {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Dot(tint)
            Spacer(Modifier.width(10.dp))
            Text("Wake phrase: ${OrtWakeModels.WAKE_PHRASE}.", style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
            Spacer(Modifier.weight(1f))
            Text(
                when {
                    state == WakeWord.ON -> "ON"
                    state == WakeWord.OFF && pending -> "Waiting"
                    state == WakeWord.OFF -> "Off"
                    else -> "Unknown"
                },
                style = MaterialTheme.typography.labelMedium,
                color = tint,
            )
        }
        Gap(6)
        val desktopLine = when {
            state == WakeWord.ON -> "Your desktop takes \"${OrtWakeModels.WAKE_PHRASE}\"."
            state == WakeWord.OFF && pending -> "A card to turn it on is waiting on your PC."
            state == WakeWord.OFF -> "Off. Nothing can wake Atlas by speaking a phrase; the talk button still works."
            else -> "The desktop has not answered, so this is not known."
        }
        val phoneLine = if (phone.on) "This phone is listening." else "This phone is not listening."
        Text(
            "$desktopLine $phoneLine",
            style = MaterialTheme.typography.bodySmall,
            color = chrome.textMid,
        )
        if (onOpenVoiceSettings != null) {
            Gap(10)
            Secondary(
                text = "Turn it on or off, listening and interrupting: Settings, Voice",
                enabled = true,
                modifier = Modifier.fillMaxWidth(),
                onClick = onOpenVoiceSettings,
            )
        }
    }
}

/**
 * One check: a plain sentence first, the platform's own words one tap away,
 * and the button that fixes it - if there is one - right underneath.
 */
@Composable
private fun ReadinessCard(item: ReadinessItem, fix: CardFix?) {
    val chrome = LocalChrome.current
    val tint = when (item.state) {
        ReadinessItem.State.OK -> chrome.okInk
        ReadinessItem.State.WARN -> chrome.warnInk
        ReadinessItem.State.INFO -> chrome.textMid
    }
    // Per card, and saved: opening one card's detail should not open them all,
    // and a rotation should not close the one being read.
    var showTechnical by rememberSaveable(item.title) { mutableStateOf(false) }
    Plate {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Dot(tint)
            Spacer(Modifier.width(10.dp))
            Text(item.title, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
        }
        Gap(6)
        Text(item.detail, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        val technical = item.technical
        if (technical != null) {
            Quiet(
                if (showTechnical) "Hide technical detail" else "Technical detail",
                color = chrome.textMid,
            ) { showTechnical = !showTechnical }
            if (showTechnical) {
                Text(technical, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
            }
        }
        if (fix != null) {
            Gap(10)
            Primary(
                text = fix.label,
                color = if (fix.warn) chrome.warnInk else null,
                modifier = Modifier.fillMaxWidth(),
                onClick = fix.onClick,
            )
            val alternative = fix.alternative
            if (alternative != null) {
                Gap(8)
                Secondary(
                    text = alternative.label,
                    color = chrome.textMid,
                    modifier = Modifier.fillMaxWidth(),
                    onClick = alternative.onClick,
                )
            }
            val note = fix.note
            if (note != null) {
                Gap(6)
                Text(note, style = MaterialTheme.typography.bodySmall, color = chrome.warnInk)
            }
        }
    }
}

/**
 * The frame-rate readout §11 asks for, on the screen that is already this
 * app's debug surface.
 *
 * Three numbers rather than one, because they answer different questions.
 * *Panel* is what the display is doing. *Asked for* is what was requested —
 * and the gap between those two is the whole reason this exists, since nothing
 * on Android reports why a request was refused. *Face* is what the reactor
 * actually sustained: below the panel means the draw is the limit, level with
 * it means the draw is not.
 *
 * *Face* is never live on this screen, because the face does not run here -
 * it runs on Home (and in Appearance's preview). The number is the last one
 * measured there, and it used to sit beside the two live ones looking just as
 * current. It now says how old it is, which is the same promise [Freshness]
 * makes everywhere else: last-known data, said to be last-known.
 */
/** "Ping less often when the phone is idle" (net/LinkPace). Off by default. */
@Composable
private fun IdlePingCard() {
    val choice by JarvisRuntime.settings.idlePing.collectAsState()
    val wait = when (choice) {
        "45s" -> "45 seconds"
        "2m" -> "2 minutes"
        else -> "60 seconds"
    }
    Plate {
        SwitchRow(
            title = "Ping less often when idle",
            detail = "Saves some battery. On battery with Atlas out of sight, your PC checks in " +
                "every $wait instead of every 20 seconds, so a dropped connection is noticed " +
                "later. Ask Atlas for 45 seconds, 60 seconds or 2 minutes.",
            checked = choice != "off",
            onChange = { on -> JarvisRuntime.settings.setIdlePing(if (on) "60s" else "off") },
        )
    }
}

/**
 * Battery saving (net/BatteryRules): the steps only the owner can take, then
 * one switch for each thing Atlas does about it.
 */
@Composable
private fun BatteryCard() {
    val context = androidx.compose.ui.platform.LocalContext.current
    val chrome = LocalChrome.current
    val st = JarvisRuntime.settings
    val notice by st.batteryNotice.collectAsState()
    val updateCheck by st.batteryUpdateCheck.collectAsState()
    val mode by st.batteryMode.collectAsState()
    val pauseWake by st.batteryPauseWake.collectAsState()
    val retry by st.offlineRetry.collectAsState()
    val freeMemory by st.freeAiMemory.collectAsState()
    val resume by st.downloadResume.collectAsState()
    var done by remember { mutableStateOf(st.batterySetupDone) }
    Plate {
        Text("Keeping Atlas running", style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
        Gap(4)
        Text(
            "Only you can change these phone settings. Their names differ a little between versions.",
            style = MaterialTheme.typography.bodySmall,
            color = chrome.textMid,
        )
        BatteryRules.steps(android.os.Build.MANUFACTURER.orEmpty()).forEachIndexed { i, step ->
            Gap(4)
            Text("${i + 1}. $step", style = MaterialTheme.typography.bodySmall, color = chrome.textHi)
        }
        Gap(6)
        Secondary(
            "Open Atlas's app settings",
            onClick = {
                runCatching {
                    context.startActivity(
                        android.content.Intent(
                            android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                            android.net.Uri.fromParts("package", context.packageName, null),
                        ),
                    )
                }
            },
        )
        Gap(4)
        if (done) {
            Text("You marked these as done.", style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        } else {
            Quiet("I did these", onClick = { st.batterySetupDone = true; done = true })
        }
        Gap(8)
        SwitchRow(
            title = "Tell me when Battery Saver affects Atlas",
            detail = "One quiet note when it comes on and something you use is affected.",
            checked = notice,
            onChange = { st.setBatteryNotice(it) },
        )
        SwitchRow(
            title = "Remind me after an update",
            detail = "A phone update can reset the settings above. One quiet note if it may have.",
            checked = updateCheck,
            onChange = { st.setBatteryUpdateCheck(it) },
        )
        SwitchRow(
            title = "Battery saving mode",
            detail = "While Battery Saver is on, an idle phone checks in with your PC less often.",
            checked = mode != "off",
            onChange = { st.setBatteryMode(if (it) "saver" else "off") },
        )
        if (mode != "off") {
            SwitchRow(
                title = "Also under ${BatteryRules.LOW_PERCENT}% battery",
                detail = "The same saving when the battery is low and not charging.",
                checked = mode == "low",
                onChange = { st.setBatteryMode(if (it) "low" else "saver") },
            )
            SwitchRow(
                title = "Pause \"Hey Atlas\" while saving",
                detail = "Saves the most. You lose hands-free until saving ends; it starts again by itself.",
                checked = pauseWake,
                onChange = { st.setBatteryPauseWake(it) },
            )
        }
        SwitchRow(
            title = "Try less often when your PC is off",
            detail = "With Atlas out of sight and on battery, waits up to " +
                (if (retry == "2m") "2 minutes" else "5 minutes") +
                " between tries instead of 30 seconds. It may reconnect later; opening Atlas tries at once.",
            checked = retry != "30s",
            onChange = { st.setOfflineRetry(if (it) "5m" else "30s") },
        )
        SwitchRow(
            title = "Free the phone's model when memory is low",
            detail = "So Android is less likely to close Atlas. The model loads again when needed.",
            checked = freeMemory,
            onChange = { st.setFreeAiMemory(it) },
        )
        SwitchRow(
            title = "Resume model downloads",
            detail = "After a dropped connection, carry on instead of starting over. Closing Atlas still starts over.",
            checked = resume,
            onChange = { st.setDownloadResume(it) },
        )
    }
}

@Composable
private fun FrameRateCard() {
    val chrome = LocalChrome.current
    val panel by DisplayRate.panelHz.collectAsState()
    val asked by DisplayRate.requestedHz.collectAsState()
    val achieved by DisplayRate.achievedHz.collectAsState()
    val modes by DisplayRate.modes.collectAsState()
    // Read on a slow tick rather than collected: the time of the last frame
    // changes every frame while the face runs, and a flow of it would be the
    // very recomposition storm `DisplayRate.publish` exists to prevent. Once a
    // second is enough to keep "12 s ago" honest.
    var sinceMs by remember { mutableStateOf(DisplayRate.msSinceLastSample()) }
    LaunchedEffect(Unit) {
        while (true) {
            sinceMs = DisplayRate.msSinceLastSample()
            delay(1_000L)
        }
    }

    Plate {
        Text("Frame rate", style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
        Gap(8)
        RateRow("Panel", panel)
        RateRow("Asked for", asked)
        RateRow("Face (last measured)", achieved)
        Text(
            sinceMs.let { ms ->
                if (ms == null) {
                    "The face has not been drawn since the app started. Open Home, " +
                        "then come back here."
                } else {
                    "Measured while the face was on screen, ${ago(ms)}. The face does " +
                        "not run on this screen, so this number is not live."
                }
            },
            style = MaterialTheme.typography.bodySmall,
            color = chrome.textMid,
        )
        if (asked <= 0f) {
            Gap(8)
            Text(
                // Always the case here now, and worth saying so the dash does
                // not read as a fault: the fast rate is requested only with the
                // face on screen (DisplayRate.wantsHigh).
                "Nothing is asked for on this screen. The fastest rate is only asked " +
                    "for on Home, while Atlas is listening, speaking or starting to " +
                    "think, and never in battery saver.",
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textMid,
            )
        }
        if (modes.size > 1) {
            Gap(8)
            Text(
                "This screen offers " + modes.joinToString(", ") { "%.0f".format(it) } + " Hz.",
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textMid,
            )
        }
        if (asked > 0f && panel > 0f && panel + 1f < asked) {
            Gap(8)
            Text(
                // Battery saver, an LTPO panel floating by content cadence, low
                // brightness on many OEM builds, or heat. There is no API that
                // says which, so this says what it can and does not guess.
                "The display did not grant the rate that was asked for. Battery saver, " +
                    "screen brightness or heat can all cap it, and Android does not report which.",
                style = MaterialTheme.typography.bodySmall,
                color = chrome.warnInk,
            )
        }
    }
}

@Composable
private fun RateRow(label: String, hz: Float) {
    val chrome = LocalChrome.current
    Row(Modifier.fillMaxWidth().padding(vertical = 3.dp)) {
        Text(
            label,
            style = MaterialTheme.typography.bodyMedium,
            color = chrome.textMid,
            modifier = Modifier.weight(1f),
        )
        Text(
            if (hz <= 0f) "—" else "%.1f Hz".format(hz),
            style = MaterialTheme.typography.bodyMedium,
            color = chrome.textHi,
        )
    }
}

/** "just now", "40 s ago", "3 min ago", "2 h ago". */
private fun ago(ms: Long): String {
    val s = ms / 1_000L
    return when {
        s < 2L -> "just now"
        s < 60L -> "$s s ago"
        s < 3_600L -> "${s / 60L} min ago"
        else -> "${s / 3_600L} h ago"
    }
}

/**
 * One line pointing at the phone's own Settings screen (ease-of-use audit
 * row 16, 2026-09-27) - the same [Plate]/[Secondary] shape as [SecurityCard]
 * just below it. Purely additive: nothing already on this screen moved.
 */
@Composable
private fun SettingsPointerCard(onOpen: () -> Unit) {
    val chrome = LocalChrome.current
    Plate {
        Text("Settings", style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
        Gap(6)
        Text(
            "How Atlas talks, web search, security, appearance, voice and more, in one place.",
            style = MaterialTheme.typography.bodySmall,
            color = chrome.textMid,
        )
        Gap(12)
        Secondary(
            text = "Open Settings",
            color = chrome.textMid,
            modifier = Modifier.fillMaxWidth(),
            onClick = onOpen,
        )
    }
}

/**
 * What Security has on, and the way there. The settings themselves are on
 * their own screen (SecurityScreen.kt); this is where the phone's other
 * settings already live, so it is where the owner will look.
 */
@Composable
private fun SecurityCard(summary: String, onOpen: () -> Unit) {
    val chrome = LocalChrome.current
    Plate {
        Text("Security", style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
        Gap(6)
        Text(summary, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        Gap(12)
        Secondary(
            text = "Lock and fingerprint settings",
            color = chrome.textMid,
            modifier = Modifier.fillMaxWidth(),
            onClick = onOpen,
        )
    }
}

/** One short line per change; "Show more" adds each one's full note. */
@Composable
private fun WhatsNewSince(since: ReleaseNotes.Since) {
    val chrome = LocalChrome.current
    var more by rememberSaveable { mutableStateOf(false) }
    Gap(8)
    Text(
        "${ReleaseNotes.HEADING} (${ReleaseNotes.count(since.changes.size)})",
        style = MaterialTheme.typography.labelSmall,
        color = chrome.textMid,
    )
    Gap(4)
    since.changes.forEach { change ->
        Text(
            "• ${change.title}",
            style = MaterialTheme.typography.bodySmall,
            color = if (more) chrome.textHi else chrome.textMid,
        )
        if (more && change.detail.isNotEmpty()) {
            Text(change.detail, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            Gap(8)
        }
    }
    if (since.olderMissing) {
        Text(ReleaseNotes.OLDER_NOT_LISTED, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
    }
    Quiet(if (more) ReleaseNotes.SHOW_LESS else ReleaseNotes.SHOW_MORE, onClick = { more = !more })
}

/**
 * This build, and "a newer version is available" (net/UpdateCheck.kt).
 *
 * The one place a failed check is mentioned: Home stays quiet about it.
 * The switch turns the request to GitHub off entirely.
 *
 * Since 2026-10-11 (the owner's request) it also carries the simple changelog
 * the release names, a Download button, and - once the download's signing
 * certificate has been checked against the digest pinned in the app - an
 * Install button that hands the file to Android's own installer.
 */
@Composable
private fun ThisAppCard(
    update: UpdateCheck.State,
    checks: Boolean,
    onChecks: (Boolean) -> Unit,
    onOpenRelease: () -> Unit,
    download: UpdateCheck.Download?,
    onDownload: () -> Unit,
    onInstall: () -> Unit,
    checking: Boolean,
    onCheckNow: () -> Unit,
) {
    val chrome = LocalChrome.current
    val now = rememberTickingNow(update.lastTryMs, periodMs = 60_000L)
    val context = androidx.compose.ui.platform.LocalContext.current
    // The phone's Offline switch (offline/PhoneOffline.kt): while it is on, a
    // press asks "Allow this once" first, and that yes covers this one job.
    val offlineGate = com.jarvis.client.offline.rememberOfflineGate()
    val gatedDownload = { offlineGate.run(com.jarvis.client.offline.PhoneOffline.Use.UPDATE) { onDownload() } }
    val gatedCheckNow = { offlineGate.run(com.jarvis.client.offline.PhoneOffline.Use.UPDATE) { onCheckNow() } }
    Plate {
        Text("This app", style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
        Gap(6)
        Field("Build", UpdateCheck.ownSha(BuildConfig.GIT_SHA)?.take(7) ?: "unknown", machine = true)
        Gap(6)
        Field("Status", "Alpha")
        // The certificate of the running APK (release safety, 2026-10-18):
        // public data, and the one fact that makes a key rotation visible here.
        val signer = remember(context) { com.jarvis.client.platform.AppSignature.installed(context) }
        Gap(6)
        Field(
            "Signed by",
            com.jarvis.client.platform.AppSignature.short(signer) ?: "could not be read",
            machine = true,
        )
        Gap(6)
        SwitchRow(
            title = "Check for new versions",
            detail = "At most every six hours, and when you press Check now, this phone asks GitHub " +
                "whether a newer build of this app is on its release page. Nothing about you or Atlas " +
                "is sent. When one is found you can download and install it here; nothing is " +
                "downloaded until you press Download, and a download is offered for install only when " +
                "its SHA-256 (a fingerprint of the file) matches the one published beside the build " +
                "and it is signed with Atlas's own key.",
            checked = checks,
            onChange = onChecks,
        )
        if (checks) {
            val newer = update.newerLine
            val last = update.lastTryMs
            Gap(6)
            Text(
                when {
                    newer != null -> newer
                    last == null -> "Not checked yet."
                    update.problem == null -> "Up to date, as of ${ageText(now - last)}."
                    else -> "Last checked ${ageText(now - last)}."
                },
                style = MaterialTheme.typography.bodySmall,
                color = if (newer != null) chrome.textHi else chrome.textMid,
            )
            update.problem?.let {
                Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.warnInk)
            }
            // The list is kept in memory only, so after a restart the card asks
            // again rather than showing the line with no list under it.
            LaunchedEffect(Unit) {
                if (newer != null && update.published == null) onCheckNow()
            }
            val since = update.published?.since
            if (since != null) {
                WhatsNewSince(since)
            } else update.published?.changes?.takeIf { it.isNotEmpty() }?.let { changes ->
                Gap(8)
                Text("What's new", style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
                Gap(4)
                changes.forEach { line ->
                    Text(
                        "• $line",
                        style = MaterialTheme.typography.bodySmall,
                        color = chrome.textMid,
                    )
                }
            }
            if (newer != null) {
                Gap(8)
                when (download) {
                    is UpdateCheck.Download.Fetching -> {
                        com.jarvis.client.ui.parts.StatusArt(
                            com.jarvis.client.ui.theme.MotionArea.FILL,
                            size = 32.dp,
                            progress = if (download.total > 0) download.bytes.toFloat() / download.total else null,
                        )
                        Gap(4)
                        Text(
                            "Downloading… " + UpdateCheck.progress(download.bytes, download.total),
                            style = MaterialTheme.typography.bodySmall,
                            color = chrome.textMid,
                        )
                    }
                    is UpdateCheck.Download.Ready -> {
                        // Only a file that matched the published SHA-256/size
                        // AND carried Atlas's signing certificate gets here.
                        Primary(
                            text = "Install update",
                            modifier = Modifier.fillMaxWidth(),
                            onClick = onInstall,
                        )
                        Gap(4)
                        Text(
                            "The file matches the checksum published with this build and is signed " +
                                "with Atlas's key. The first time, Android asks you to allow installs " +
                                "from Atlas. Then it asks you to confirm the update, and Google Play " +
                                "Protect may offer to scan the app first.",
                            style = MaterialTheme.typography.labelSmall,
                            color = chrome.textLo,
                        )
                    }
                    is UpdateCheck.Download.Refused -> {
                        Text(
                            download.why,
                            style = MaterialTheme.typography.bodySmall,
                            color = chrome.warnInk,
                        )
                        Gap(8)
                        Secondary(
                            text = "Try the download again",
                            color = chrome.textHi,
                            modifier = Modifier.fillMaxWidth(),
                            onClick = gatedDownload,
                        )
                    }
                    else -> Primary(
                        text = "Download update",
                        modifier = Modifier.fillMaxWidth(),
                        onClick = gatedDownload,
                    )
                }
                Gap(8)
                Secondary(
                    text = "Open release page",
                    color = chrome.textMid,
                    modifier = Modifier.fillMaxWidth(),
                    onClick = onOpenRelease,
                )
            }
            Gap(8)
            Secondary(
                text = if (checking) "Checking…" else "Check now",
                color = chrome.textMid,
                modifier = Modifier.fillMaxWidth(),
                enabled = !checking,
                onClick = gatedCheckNow,
            )
        }
    }
}
