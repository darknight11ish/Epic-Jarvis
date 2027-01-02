package com.jarvis.client.data

import com.jarvis.client.net.BatteryRules
import com.jarvis.client.net.LinkPace

import android.content.Context
import android.media.audiofx.AcousticEchoCanceler
import androidx.core.content.edit
import com.jarvis.client.net.ChatHistory
import com.jarvis.client.net.HostSource
import com.jarvis.client.voice.LiveRules
import com.jarvis.client.voice.MicPress
import com.jarvis.client.voice.PrivateAloud
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/**
 * Everything the client needs to find and re-find the desktop.
 *
 * The token is deliberately not here — it lives in [TokenStore], behind the
 * Keystore. This class holds only things that are not secrets.
 */
class ClientSettings(context: Context) : HostSource {

    private val prefs = context.applicationContext
        .getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    private val _host = MutableStateFlow(prefs.getString(KEY_HOST, "") ?: "")

    /** A MagicDNS name or `host:port`. Empty until the user pairs. */
    val host: StateFlow<String> = _host.asStateFlow()

    fun setHost(value: String) {
        val trimmed = value.trim().trim('/')
        prefs.edit { putString(KEY_HOST, trimmed) }
        _host.value = trimmed
    }

    /**
     * The last event id seen on the stream, persisted so a process restart
     * resumes where it left off rather than re-reading the ring buffer from
     * wherever the server happens to be (§3, and the §7 checklist).
     */
    var lastEventId: String?
        get() = prefs.getString(KEY_LAST_EVENT, null)
        set(value) = prefs.edit { putString(KEY_LAST_EVENT, value) }

    /** The PC's start number at the last hello ([com.jarvis.client.net.PcRestart]). */
    var lastPcBoot: String?
        get() = prefs.getString(KEY_PC_BOOT, null)
        set(value) = prefs.edit { putString(KEY_PC_BOOT, value) }

    /** The phone/PC version notice the owner dismissed (net/VersionMatch.kt). */
    var dismissedVersionNotice: String?
        get() = prefs.getString(KEY_VERSION_NOTICE, null)
        set(value) = prefs.edit { putString(KEY_VERSION_NOTICE, value) }

    /** Forgotten deliberately on a stale resume, so a replay cannot be attempted. */
    fun clearResumePoint() = prefs.edit { remove(KEY_LAST_EVENT) }

    /** Whether this phone has an echo canceller: the interrupt default follows it. */
    val echoCanceller: Boolean by lazy {
        runCatching { AcousticEchoCanceler.isAvailable() }.getOrDefault(false)
    }

    private val _interrupt = MutableStateFlow(
        LiveRules.interruptChoice(
            saved = prefs.getString(KEY_INTERRUPT, null),
            oldBargeIn = if (prefs.contains(KEY_BARGE_IN)) prefs.getBoolean(KEY_BARGE_IN, false) else null,
            oldLive = prefs.getString(KEY_LIVE_INTERRUPT, null),
            echo = runCatching { AcousticEchoCanceler.isAvailable() }.getOrDefault(false),
        ),
    )

    /**
     * "Interrupting Atlas" on this phone (voice.LiveRules.INTERRUPT):
     * "voice" (talking over Atlas stops it for the owner's voice), "tap" (by
     * button only; the microphone is closed while Atlas talks) or "off"
     * (don't interrupt). ONE setting since 2026-09-28 (the owner's answer):
     * it replaced "Interrupt Atlas while it talks" and "Interrupting Atlas
     * in Live", and an older choice carries over (the old switch turned off
     * becomes "off", Live's "tap only" becomes "tap"). Never chosen: by voice
     * only where the phone has an echo canceller, as before. This phone's
     * own; it changes only how this phone listens, never what is trusted.
     */
    val interrupt: StateFlow<String> = _interrupt.asStateFlow()

    fun setInterrupt(value: String) {
        val v = LiveRules.interruptChoice(value, null, null, echoCanceller)
        prefs.edit { putString(KEY_INTERRUPT, v) }
        _interrupt.value = v
    }

    // --- battery saving (net/BatteryRules, 2026-12-26). Each is the owner's to
    // change on the checks screen or by asking Atlas.

    private val _batteryNotice = MutableStateFlow(prefs.getBoolean(KEY_BATTERY_NOTICE, true))

    /** Say so when Battery Saver comes on and it affects something. */
    val batteryNotice: StateFlow<Boolean> = _batteryNotice.asStateFlow()

    fun setBatteryNotice(value: Boolean) {
        prefs.edit { putBoolean(KEY_BATTERY_NOTICE, value) }
        _batteryNotice.value = value
    }

    private val _batteryUpdateCheck = MutableStateFlow(prefs.getBoolean(KEY_BATTERY_UPDATE_CHECK, true))

    /** Remind about the battery settings after something may have reset them. */
    val batteryUpdateCheck: StateFlow<Boolean> = _batteryUpdateCheck.asStateFlow()

    fun setBatteryUpdateCheck(value: Boolean) {
        prefs.edit { putBoolean(KEY_BATTERY_UPDATE_CHECK, value) }
        _batteryUpdateCheck.value = value
    }

    private val _batteryMode = MutableStateFlow(BatteryRules.mode(prefs.getString(KEY_BATTERY_MODE, null)))

    /** When to save battery: "off" (the default), "saver" or "low". */
    val batteryMode: StateFlow<String> = _batteryMode.asStateFlow()

    fun setBatteryMode(value: String) {
        val v = BatteryRules.mode(value)
        prefs.edit { putString(KEY_BATTERY_MODE, v) }
        _batteryMode.value = v
    }

    private val _batteryPauseWake = MutableStateFlow(prefs.getBoolean(KEY_BATTERY_PAUSE_WAKE, false))

    /** While saving battery, "Hey Atlas" rests. Off by default: it loses hands-free. */
    val batteryPauseWake: StateFlow<Boolean> = _batteryPauseWake.asStateFlow()

    fun setBatteryPauseWake(value: Boolean) {
        prefs.edit { putBoolean(KEY_BATTERY_PAUSE_WAKE, value) }
        _batteryPauseWake.value = value
    }

    private val _offlineRetry = MutableStateFlow(BatteryRules.retry(prefs.getString(KEY_OFFLINE_RETRY, null)))

    /** The longest wait between tries while the PC is off: "30s" (default), "2m", "5m". */
    val offlineRetry: StateFlow<String> = _offlineRetry.asStateFlow()

    fun setOfflineRetry(value: String) {
        val v = BatteryRules.retry(value)
        prefs.edit { putString(KEY_OFFLINE_RETRY, v) }
        _offlineRetry.value = v
    }

    private val _freeAiMemory = MutableStateFlow(prefs.getBoolean(KEY_FREE_AI_MEMORY, true))

    /** Unload the phone's model when Android says memory is running out. */
    val freeAiMemory: StateFlow<Boolean> = _freeAiMemory.asStateFlow()

    fun setFreeAiMemory(value: Boolean) {
        prefs.edit { putBoolean(KEY_FREE_AI_MEMORY, value) }
        _freeAiMemory.value = value
    }

    private val _downloadResume = MutableStateFlow(prefs.getBoolean(KEY_DOWNLOAD_RESUME, true))

    /** A model download picks up where it stopped after a dropped connection. */
    val downloadResume: StateFlow<Boolean> = _downloadResume.asStateFlow()

    fun setDownloadResume(value: Boolean) {
        prefs.edit { putBoolean(KEY_DOWNLOAD_RESUME, value) }
        _downloadResume.value = value
    }

    /** The owner said they did the battery steps. */
    var batterySetupDone: Boolean
        get() = prefs.getBoolean(KEY_BATTERY_SETUP_DONE, false)
        set(value) = prefs.edit { putBoolean(KEY_BATTERY_SETUP_DONE, value) }

    /** Android's build the last time it was looked at, to notice an update. */
    var batteryBuild: String?
        get() = prefs.getString(KEY_BATTERY_BUILD, null)
        set(value) = prefs.edit { putString(KEY_BATTERY_BUILD, value) }

    /** Whether Atlas was allowed to run in the background at that time. */
    var batteryWasAllowed: Boolean
        get() = prefs.getBoolean(KEY_BATTERY_WAS_ALLOWED, false)
        set(value) = prefs.edit { putBoolean(KEY_BATTERY_WAS_ALLOWED, value) }

    private val _idlePing = MutableStateFlow(LinkPace.choice(prefs.getString(KEY_IDLE_PING, null)))

    /**
     * "Ping less often when the phone is idle" (net/LinkPace): "off" (the
     * default), "45s", "60s" or "2m". Idle means on battery, the app out of
     * sight and Live not running.
     */
    val idlePing: StateFlow<String> = _idlePing.asStateFlow()

    fun setIdlePing(value: String) {
        val v = LinkPace.choice(value)
        prefs.edit { putString(KEY_IDLE_PING, v) }
        _idlePing.value = v
    }

    private val _liveBargeStyle = MutableStateFlow(LiveRules.bargeStyle(prefs.getString(KEY_LIVE_BARGE_STYLE, null)))

    /**
     * "When you talk over Atlas in Live" on this phone (voice.LiveRules.BARGE_STYLE):
     * "pause" (Atlas goes quiet at once and carries on if the voice wasn't the
     * owner's - the default, the owner's answer of 2026-12-13) or "lower" (it
     * keeps talking quietly until the PC says it was the owner). This phone's
     * own; it changes only how this phone sounds, never what is trusted.
     */
    val liveBargeStyle: StateFlow<String> = _liveBargeStyle.asStateFlow()

    fun setLiveBargeStyle(value: String) {
        val v = LiveRules.bargeStyle(value)
        prefs.edit { putString(KEY_LIVE_BARGE_STYLE, v) }
        _liveBargeStyle.value = v
    }

    private val _oneMoment = MutableStateFlow(prefs.getBoolean(KEY_ONE_MOMENT, true))

    /**
     * "Say 'One moment' if I'm kept waiting" on this phone (voice.OneMoment),
     * on by default - the desktop's switch of the same name is its own. The
     * PC's `[voice] one_moment_enabled` can still turn the clip off for both.
     */
    val oneMoment: StateFlow<Boolean> = _oneMoment.asStateFlow()

    fun setOneMoment(value: Boolean) {
        prefs.edit { putBoolean(KEY_ONE_MOMENT, value) }
        _oneMoment.value = value
    }

    private val _hapticLevel = MutableStateFlow(
        com.jarvis.client.ui.HapticLevel.from(prefs.getString(KEY_HAPTIC_LEVEL, null)),
    )

    /** How strongly the phone buzzes for approvals, listening and errors (ui/Haptics.kt). Normal by default. */
    val hapticLevel: StateFlow<com.jarvis.client.ui.HapticLevel> = _hapticLevel.asStateFlow()

    fun setHapticLevel(value: com.jarvis.client.ui.HapticLevel) {
        prefs.edit { putString(KEY_HAPTIC_LEVEL, value.key) }
        _hapticLevel.value = value
    }

    private val _heardSound = MutableStateFlow(prefs.getBoolean(KEY_HEARD_SOUND, false))

    /**
     * "Play a short sound when I finish speaking" on this phone
     * (voice.HeardSound), OFF by default (the owner's choice, 2026-09-25),
     * beside [oneMoment]. The sound is
     * made on the phone; nothing about it is on the PC. The desktop's switch
     * of the same name is its own.
     */
    val heardSound: StateFlow<Boolean> = _heardSound.asStateFlow()

    fun setHeardSound(value: Boolean) {
        prefs.edit { putBoolean(KEY_HEARD_SOUND, value) }
        _heardSound.value = value
    }

    private val _tidySpeech = MutableStateFlow(prefs.getBoolean(KEY_TIDY_SPEECH, false))

    /**
     * "Tidy what I say" on this phone, OFF by default: Dictate and voice
     * drafts arrive tidied by the PC's model. The desktop keeps its own.
     */
    val tidySpeech: StateFlow<Boolean> = _tidySpeech.asStateFlow()

    fun setTidySpeech(value: Boolean) {
        prefs.edit { putBoolean(KEY_TIDY_SPEECH, value) }
        _tidySpeech.value = value
    }

    private val _keepReading = MutableStateFlow(prefs.getBoolean(KEY_KEEP_READING, false))

    /**
     * "When I send a new message, keep reading aloud" on this phone, OFF by
     * default (the owner's ask, 2026-12-22). Off: a new typed message stops
     * the reading. On: the reading runs to its end. Speaking by voice stops it
     * either way. This phone's own; the desktop keeps reading already.
     */
    val keepReading: StateFlow<Boolean> = _keepReading.asStateFlow()

    fun setKeepReading(value: Boolean) {
        prefs.edit { putBoolean(KEY_KEEP_READING, value) }
        _keepReading.value = value
    }

    private val _micPress = MutableStateFlow(MicPress.of(prefs.getString(KEY_MIC_PRESS, null)))

    /**
     * What a press of the mic does while Atlas is busy ([MicPress]) - THE PC'S
     * ONE VALUE as this phone last heard it, so it is right while the PC is away.
     */
    val micPress: StateFlow<MicPress.Mode> = _micPress.asStateFlow()

    fun setMicPress(value: MicPress.Mode) {
        prefs.edit().putString(KEY_MIC_PRESS, value.id).apply()
        _micPress.value = value
    }

    private val _readMemoriesAloud =
        MutableStateFlow(prefs.getBoolean(KEY_READ_MEMORIES_ALOUD, PrivateAloud.MEMORY_ALOUD_DEFAULT))

    /**
     * "Read out answers that use what Atlas remembers" on this phone
     * (voice.MemoryAloud) - the owner's setting of 2026-11-05, **ON by
     * default** since the owner's decision of 2026-11-07
     * ([PrivateAloud.MEMORY_ALOUD_DEFAULT]) and this phone's own: the PC now
     * has its own read-aloud switch and rule (Wave 9), and nothing here
     * changes what the PC reads. It
     * covers every VOICE answer on this phone - the mic press, "hey Atlas"
     * and Atlas Live - while it was unlocked at the press, and a TYPED answer
     * read aloud ("Read aloud") while it is unlocked. A typed answer is silent
     * by default. An extremely sensitive saved fact, a private tool, a stale
     * link or a locked phone still keeps the answer on screen
     * (voice.PrivateAloud, voice.ReadAloud). The chat can change the switch:
     * "stop reading remembered answers out loud" / "read everything out
     * loud" (voice.ReadMemoriesCommand).
     */
    val readMemoriesAloud: StateFlow<Boolean> = _readMemoriesAloud.asStateFlow()

    fun setReadMemoriesAloud(value: Boolean) {
        prefs.edit { putBoolean(KEY_READ_MEMORIES_ALOUD, value) }
        _readMemoriesAloud.value = value
    }


    private val _keepAliveOfferPending = MutableStateFlow(prefs.getBoolean(KEY_KEEP_ALIVE_PENDING, false))

    /**
     * True while the one-time "Background restart" offer waits on Home
     * (phone walk-through C9, 2026-09-27): queued by the first successful
     * pairing ([queueKeepAliveOffer]), gone once the owner taps either of
     * its buttons ([answerKeepAliveOffer]). Two plain yes/no values on this
     * phone, nothing secret.
     */
    val keepAliveOfferPending: StateFlow<Boolean> = _keepAliveOfferPending.asStateFlow()

    /** Queues the offer - once ever, on this phone. A later pairing never queues it again. */
    fun queueKeepAliveOffer() {
        if (prefs.getBoolean(KEY_KEEP_ALIVE_OFFERED, false)) return
        prefs.edit {
            putBoolean(KEY_KEEP_ALIVE_OFFERED, true)
            putBoolean(KEY_KEEP_ALIVE_PENDING, true)
        }
        _keepAliveOfferPending.value = true
    }

    /** The owner answered the offer (either button): it does not come back. */
    fun answerKeepAliveOffer() {
        prefs.edit { putBoolean(KEY_KEEP_ALIVE_PENDING, false) }
        _keepAliveOfferPending.value = false
    }

    private val _watchNotifications = MutableStateFlow(prefs.getBoolean(KEY_WATCH_NOTIFICATIONS, false))

    /**
     * A CACHE of the PC's own smartwatch-notifications switch
     * ([com.jarvis.client.net.WatchNotify]), off by default - the same
     * direction every notification builder already defaults to
     * (`.setLocalOnly(true)`). This is not the setting's only copy: the PC
     * decides it, behind an approval card to turn it on; this is only what
     * the phone last heard, kept so a notification can be built without a
     * network round trip. [JarvisRuntime] writes it whenever it reads or
     * changes the real setting. Unknown or stale reads as OFF, on purpose -
     * staying on the phone leaks nothing, showing on a watch that never
     * asked would.
     */
    val watchNotifications: StateFlow<Boolean> = _watchNotifications.asStateFlow()

    fun setWatchNotifications(value: Boolean) {
        prefs.edit { putBoolean(KEY_WATCH_NOTIFICATIONS, value) }
        _watchNotifications.value = value
    }

    private val _phoneNotifications = MutableStateFlow(prefs.getBoolean(KEY_PHONE_NOTIFICATIONS, false))

    /**
     * A CACHE of the PC's own "read my phone's notifications" switch
     * ([com.jarvis.client.net.PhoneNotifications]), off by default. Not the
     * setting's only copy: the PC decides it, behind an approval card to
     * turn it on; this is only what the phone last heard, kept so
     * [com.jarvis.client.service.PhoneNotificationListenerService] can
     * decide whether to store anything without a network round trip on
     * every notification. [com.jarvis.client.JarvisRuntime] writes it
     * whenever it reads or changes the real setting. Unknown or stale
     * reads as OFF, on purpose - reading nothing leaks nothing.
     */
    val phoneNotifications: StateFlow<Boolean> = _phoneNotifications.asStateFlow()

    fun setPhoneNotifications(value: Boolean) {
        prefs.edit { putBoolean(KEY_PHONE_NOTIFICATIONS, value) }
        _phoneNotifications.value = value
    }

    private val _floatingAvatar = MutableStateFlow(
        FloatingAvatarMode.fromWire(prefs.getString(KEY_FLOATING_AVATAR, null)),
    )

    /**
     * "Floating Atlas" (Settings -> This app, [FloatingAvatarMode]): off or
     * Overlay. Off by default, like every new setting. Saved on
     * this phone only - nothing about it reaches the PC.
     */
    val floatingAvatar: StateFlow<FloatingAvatarMode> = _floatingAvatar.asStateFlow()

    fun setFloatingAvatar(mode: FloatingAvatarMode) {
        prefs.edit { putString(KEY_FLOATING_AVATAR, mode.wire) }
        _floatingAvatar.value = mode
    }

    private val _extras = MutableStateFlow(
        PhoneExtras.Switch.entries.filter { prefs.getBoolean(it.key, false) }.toSet(),
    )

    /**
     * The [PhoneExtras] switches that are on (the owner's pick of 2026-12-27).
     * All off by default. Saved on this phone only.
     */
    val extras: StateFlow<Set<PhoneExtras.Switch>> = _extras.asStateFlow()

    private val _triggerCar = MutableStateFlow(prefs.getString("trigger_car_device", null))

    /** The name of the Bluetooth device the owner said is their car ([PhoneTriggers]). */
    val triggerCar: StateFlow<String?> = _triggerCar.asStateFlow()

    fun setTriggerCar(name: String?) {
        prefs.edit { putString("trigger_car_device", name) }
        _triggerCar.value = name
    }

    private val _triggerHeadphones = MutableStateFlow(prefs.getString("trigger_headphones_device", null))

    /** The name of the Bluetooth device the owner said is their headphones. */
    val triggerHeadphones: StateFlow<String?> = _triggerHeadphones.asStateFlow()

    fun setTriggerHeadphones(name: String?) {
        prefs.edit { putString("trigger_headphones_device", name) }
        _triggerHeadphones.value = name
    }

    fun extraOn(switch: PhoneExtras.Switch): Boolean = switch in _extras.value

    fun setExtra(switch: PhoneExtras.Switch, on: Boolean) {
        prefs.edit { putBoolean(switch.key, on) }
        _extras.value = if (on) _extras.value + switch else _extras.value - switch
        onExtraChanged?.invoke(switch, on)
    }

    /** Told after a switch changes, so Android's side can follow (Atlas in the car). */
    var onExtraChanged: ((PhoneExtras.Switch, Boolean) -> Unit)? = null

    private val _floatingIconSize = MutableStateFlow(
        FloatingIconSize.fromWire(prefs.getString(KEY_FLOATING_ICON_SIZE, null)),
    )

    /**
     * The size of the Overlay's small floating icon ([FloatingIconSize]).
     * Medium unless chosen - the size it always was. Settable in Settings or
     * by chat ("make the floating icon smaller"). Saved on this phone only.
     */
    val floatingIconSize: StateFlow<FloatingIconSize> = _floatingIconSize.asStateFlow()

    fun setFloatingIconSize(size: FloatingIconSize) {
        prefs.edit { putString(KEY_FLOATING_ICON_SIZE, size.wire) }
        _floatingIconSize.value = size
    }

    private val _hangClosed = MutableStateFlow(prefs.getBoolean(KEY_HANG_CLOSED, false))

    /**
     * "Hang out on my screen" was turned off on THIS phone, from its own
     * notification: the choice itself is shared with the PC and stays on
     * there. Forgotten once the choice is turned off, so turning it on again
     * brings the face back here too ([HangOut]).
     */
    val hangClosed: StateFlow<Boolean> = _hangClosed.asStateFlow()

    fun setHangClosed(value: Boolean) {
        if (_hangClosed.value == value) return
        prefs.edit { putBoolean(KEY_HANG_CLOSED, value) }
        _hangClosed.value = value
    }

    private val _floatingIconMotion = MutableStateFlow(prefs.getBoolean(KEY_FLOATING_ICON_MOTION, true))

    /**
     * Whether the small floating icon moves ([floatingMotion]). On by default:
     * the owner asked for an animated icon (2026-12-16). Android's own
     * "Remove animations" still keeps it still. Saved on this phone only.
     */
    val floatingIconMotion: StateFlow<Boolean> = _floatingIconMotion.asStateFlow()

    fun setFloatingIconMotion(value: Boolean) {
        prefs.edit { putBoolean(KEY_FLOATING_ICON_MOTION, value) }
        _floatingIconMotion.value = value
    }

    private val _pipMode = MutableStateFlow(
        PipMode.fromWire(prefs.getString(KEY_PIP_MODE, null)),
    )

    /**
     * "Picture-in-picture" (Settings -> This app, [PipMode], `docs/PIP-DESIGN.md`):
     * the small Atlas window that stays on screen while the owner uses other
     * apps - Off, the face and the answer, the conversation, or Atlas Live.
     *
     * Saved on this phone only, like [floatingAvatar] and every other display
     * setting - nothing about it reaches the PC. The design's default is the
     * face and the answer (`PipMode.DEFAULT`), not Off: the owner asked for
     * "1 or 3 by default" and the lead's recorded call is 1. "Off" is one of the
     * four values, so a phone that has never chosen is not the same as a phone
     * that chose Off - that is what `fromWire`'s missing-value fallback is for.
     */
    val pipMode: StateFlow<PipMode> = _pipMode.asStateFlow()

    fun setPipMode(mode: PipMode) {
        prefs.edit { putString(KEY_PIP_MODE, mode.wire) }
        _pipMode.value = mode
    }

    private val _activityPanel = MutableStateFlow(
        ActivityPanelMode.fromWire(prefs.getString(KEY_ACTIVITY_PANEL, null)),
    )

    /**
     * "Live activity panel" (Settings -> How it looks, [ActivityPanelMode]):
     * when the panel showing what Atlas is doing on the PC and the phone opens
     * by itself. Saved on this phone only; nothing about it reaches the PC.
     */
    val activityPanel: StateFlow<ActivityPanelMode> = _activityPanel.asStateFlow()

    fun setActivityPanel(mode: ActivityPanelMode) {
        prefs.edit { putString(KEY_ACTIVITY_PANEL, mode.wire) }
        _activityPanel.value = mode
    }

    private val _activityPanelControls = MutableStateFlow(prefs.getBoolean(KEY_ACTIVITY_PANEL_CONTROLS, true))

    /**
     * Whether the live activity panel carries Stop and Pause (on by default).
     * They are the phone's existing buttons - Stop everything and Pause - so
     * turning this off only takes them off the panel.
     */
    val activityPanelControls: StateFlow<Boolean> = _activityPanelControls.asStateFlow()

    fun setActivityPanelControls(value: Boolean) {
        prefs.edit { putBoolean(KEY_ACTIVITY_PANEL_CONTROLS, value) }
        _activityPanelControls.value = value
    }

    private val _idleNewChoice = MutableStateFlow(
        runCatching { prefs.getString(ChatHistory.IDLE_NEW_KEY, null) }
            .fold({ ChatHistory.idleNewChoice(it) }, { ChatHistory.IDLE_NEW_DEFAULT }),
    )

    /**
     * "A new conversation starts after ..." (the audit of 2026-10-08): how long
     * a conversation can sit idle before the next question starts a new one -
     * one of [ChatHistory.IDLE_NEW_CHOICES]'s five ids ([ChatHistory.IDLE_NEW_DEFAULT]
     * - 30 minutes - unless the owner chose another). On this phone only, like
     * every setting here: the PC keeps its own choice of the same five, and
     * nothing about it is sent anywhere.
     *
     * A value that is missing, empty, unknown to this build, or unreadable
     * (a preference file that cannot be opened) reads as 30 minutes, never as
     * "never" ([ChatHistory.idleNewChoice]). Turning it into the threshold
     * [com.jarvis.client.net.ChatSession] compares against is
     * [ChatHistory.idleNewMsFor]'s job, which falls back the same way.
     */
    val idleNewChoice: StateFlow<String> = _idleNewChoice.asStateFlow()

    fun setIdleNewChoice(id: String) {
        val choice = ChatHistory.idleNewChoice(id)
        prefs.edit { putString(ChatHistory.IDLE_NEW_KEY, choice) }
        _idleNewChoice.value = choice
    }

    /**
     * Whether the owner had "Listen on this phone" (Checks) on - set when it
     * is started from the app, cleared when it is stopped on purpose (the
     * switch, the notification's Stop, or the desktop's wake word going
     * off). Read only at boot, to offer ONE "tap to turn it back on"
     * notification ([WakeResume]); it never starts anything by itself.
     */
    var phoneListeningWanted: Boolean
        get() = prefs.getBoolean(KEY_LISTEN_WANTED, false)
        set(value) = prefs.edit { putBoolean(KEY_LISTEN_WANTED, value) }

    /**
     * "Hey Atlas" counters on this phone ([com.jarvis.client.voice.WakeStats]):
     * whole numbers only, never audio or words, never sent anywhere.
     */
    var wakeStats: String?
        get() = prefs.getString(KEY_WAKE_STATS, null)
        set(value) = prefs.edit { if (value == null) remove(KEY_WAKE_STATS) else putString(KEY_WAKE_STATS, value) }

    /** "Hey Atlas" counting on this phone is opt-in: off until turned on. */
    var wakeCountingOn: Boolean
        get() = prefs.getBoolean("wake_counting_on", false)
        set(value) = prefs.edit { putBoolean("wake_counting_on", value) }

    /** The one-time "usage history is off" notice has been shown on this phone. */
    var usageNoticeSeen: Boolean
        get() = prefs.getBoolean("usage_notice_seen", false)
        set(value) = prefs.edit { putBoolean("usage_notice_seen", value) }

    private val _wakeAway = MutableStateFlow(prefs.getBoolean(KEY_WAKE_AWAY, true))

    /**
     * "Listen while my PC is off" (the owner's answer of 2026-12-13): this
     * phone may START listening for "Hey Atlas" while the PC cannot be
     * reached, if it was on the last time the PC answered
     * ([com.jarvis.client.voice.WakeRules.mayStart]). ON by default, because
     * the owner chose it; nothing is sent while the PC is away either way.
     */
    val wakeAway: StateFlow<Boolean> = _wakeAway.asStateFlow()

    fun setWakeAway(value: Boolean) {
        prefs.edit { putBoolean(KEY_WAKE_AWAY, value) }
        _wakeAway.value = value
    }

    private val _quickStop = MutableStateFlow(prefs.getBoolean(KEY_QUICK_STOP, false))

    /**
     * Quick phrase "Stop" (2026-12-15, voice/QuickStop.kt): while an Atlas
     * alarm rings, "stop" with no "Hey Atlas" silences it, like its Stop
     * button. OFF by default - it acts on a word heard without the wake
     * phrase, and Google warns the same thing can go off by mistake.
     */
    val quickStop: StateFlow<Boolean> = _quickStop.asStateFlow()

    fun setQuickStop(value: Boolean) {
        prefs.edit { putBoolean(KEY_QUICK_STOP, value) }
        _quickStop.value = value
    }

    /** "Hey Atlas" was ON the last time the PC answered (false until it has answered once). */
    var wakeLastOn: Boolean
        get() = prefs.getBoolean(KEY_WAKE_LAST_ON, false)
        set(value) = prefs.edit { putBoolean(KEY_WAKE_LAST_ON, value) }

    /** The PC's wake threshold the last time it answered, to listen with while it is away. */
    var wakeLastThreshold: Float
        get() = prefs.getFloat(KEY_WAKE_LAST_THRESHOLD, 0.5f)
        set(value) = prefs.edit { putFloat(KEY_WAKE_LAST_THRESHOLD, value) }

    /**
     * The words typed in the chat box and not yet sent, so an app update or a
     * restart does not lose them (field test, 2026-12-28). Only typed words are
     * kept - never pasted or shared text - in this app's private storage, which
     * is left out of backups.
     */
    var savedDraft: String
        get() = prefs.getString("saved_draft", "").orEmpty()
        set(value) = prefs.edit { if (value.isBlank()) remove("saved_draft") else putString("saved_draft", value) }

    /**
     * The ONE phone folder the owner lets "send a file to my PC" search
     * (Android's own folder grant, read only). Blank until they choose one.
     */
    var phoneSearchFolder: String
        get() = prefs.getString("phone_search_folder", "").orEmpty()
        set(value) = prefs.edit { putString("phone_search_folder", value) }

    private val _quickTiles = MutableStateFlow(
        QuickTiles.slotsFrom { prefs.getString(KEY_TILE_PREFIX + it, null) },
    )

    /**
     * What each Quick Settings tile slot does ([QuickTiles]), always
     * [QuickTiles.SLOTS] long; null is "nothing chosen". On this phone only.
     */
    val quickTiles: StateFlow<List<TileAction?>> = _quickTiles.asStateFlow()

    fun setQuickTile(slot: Int, action: TileAction?) {
        if (slot !in 0 until QuickTiles.SLOTS) return
        prefs.edit {
            if (action == null) remove(KEY_TILE_PREFIX + slot) else putString(KEY_TILE_PREFIX + slot, action.wire)
        }
        _quickTiles.value = _quickTiles.value.toMutableList().also { it[slot] = action }
    }

    private val _homeWidgets = MutableStateFlow(
        (0 until com.jarvis.client.net.JarvisWidgets.SLOTS).map { slot ->
            prefs.getString(KEY_HOME_WIDGET_PREFIX + slot, null)
                ?.takeIf { com.jarvis.client.net.JarvisWidgets.validId(it) }
        },
    )

    /**
     * Which saved widget each home-screen "Atlas widget" slot shows
     * ([com.jarvis.client.net.JarvisWidgets], docs/JARVIS-API.md section
     * 87), always [com.jarvis.client.net.JarvisWidgets.SLOTS] long; null is
     * "nothing chosen". Only the widget's id is kept here, on this phone -
     * never its words.
     */
    val homeWidgets: StateFlow<List<String?>> = _homeWidgets.asStateFlow()

    fun setHomeWidget(slot: Int, id: String?) {
        if (slot !in 0 until com.jarvis.client.net.JarvisWidgets.SLOTS) return
        val keep = id?.takeIf { com.jarvis.client.net.JarvisWidgets.validId(it) }
        prefs.edit {
            if (keep == null) remove(KEY_HOME_WIDGET_PREFIX + slot) else putString(KEY_HOME_WIDGET_PREFIX + slot, keep)
        }
        _homeWidgets.value = _homeWidgets.value.toMutableList().also { it[slot] = keep }
    }

    private val _security = MutableStateFlow(SecurityRules.fromStored { prefs.getString(it, null) })

    /**
     * The lock and fingerprint settings (Checks, Security). On this phone
     * only: nothing here is ever sent to the PC. Only [setSecurity] writes
     * them, and the caller checks the fingerprint first for any loosening
     * (`SecurityRules.loosens`) - this class does not know how to ask.
     */
    val security: StateFlow<Security> = _security.asStateFlow()

    /** Reads them again after a backup restore added to the never-read app list. */
    fun reloadSecurity() {
        _security.value = SecurityRules.fromStored { prefs.getString(it, null) }
    }

    fun setSecurity(value: Security) {
        prefs.edit { SecurityRules.toStored(value).forEach { (k, v) -> putString(k, v) } }
        _security.value = value
    }

    /** A one-time hint that has already been shown ("Show first time"). */
    fun hintSeen(key: String): Boolean = prefs.getBoolean("hint_seen_$key", false)

    fun markHintSeen(key: String) = prefs.edit { putBoolean("hint_seen_$key", true) }

    /**
     * The changes the "What's new" pop-up has already shown on this phone, or
     * null before the first one (`ui/screens/WhatsNewPopup.kt`).
     */
    var whatsNewSeen: Set<String>?
        get() = prefs.getStringSet("whats_new_seen", null)?.toSet()
        set(value) = prefs.edit { putStringSet("whats_new_seen", value) }

    /** The PC's offline mode as last heard (2026-12-22). */
    var pcOfflineSeen: Boolean
        get() = prefs.getBoolean("pc_offline_seen", false)
        set(value) = prefs.edit { putBoolean("pc_offline_seen", value) }

    private val _updateAtlasMeans = MutableStateFlow(
        com.jarvis.client.net.UpdateAtlasMeaning.Mode.of(prefs.getString(KEY_UPDATE_ATLAS_MEANS, null)),
    )

    /**
     * What "update Atlas" said on this phone does when it names no device
     * (2026-12-26, the owner's "All, ask by default"): ask, both, or the PC
     * only. Ask is the default.
     */
    val updateAtlasMeans: StateFlow<com.jarvis.client.net.UpdateAtlasMeaning.Mode> =
        _updateAtlasMeans.asStateFlow()

    fun setUpdateAtlasMeans(mode: com.jarvis.client.net.UpdateAtlasMeaning.Mode) {
        prefs.edit { putString(KEY_UPDATE_ATLAS_MEANS, mode.key) }
        _updateAtlasMeans.value = mode
    }

    private val _updateChecks = MutableStateFlow(prefs.getBoolean(KEY_UPDATE_CHECKS, true))

    /**
     * "Check for new versions" (Checks, This app). On by default; off means
     * the phone never asks GitHub at all (`net/UpdateCheck.kt`).
     */
    val updateChecks: StateFlow<Boolean> = _updateChecks.asStateFlow()

    fun setUpdateChecks(on: Boolean) {
        prefs.edit {
            putBoolean(KEY_UPDATE_CHECKS, on)
            // Off forgets what the last check found, so nothing stale is
            // shown if it is turned back on later. The version the line was
            // cached on goes with it.
            if (!on) {
                remove(KEY_UPDATE_NEWER)
                remove(KEY_UPDATE_NEWER_VERSION)
                remove(KEY_UPDATE_PROBLEM)
            }
        }
        _updateChecks.value = on
    }

    /** When GitHub was last asked (wall clock, so it survives a restart), or null. */
    var updateLastTryMs: Long?
        get() = prefs.getLong(KEY_UPDATE_LAST_TRY, -1L).takeIf { it >= 0 }
        set(value) = prefs.edit { if (value == null) remove(KEY_UPDATE_LAST_TRY) else putLong(KEY_UPDATE_LAST_TRY, value) }

    /** The line for a newer build, as last found, or null. Shown until a check says otherwise. */
    var updateNewerLine: String?
        get() = prefs.getString(KEY_UPDATE_NEWER, null)
        set(value) = prefs.edit { if (value == null) remove(KEY_UPDATE_NEWER) else putString(KEY_UPDATE_NEWER, value) }

    /** The app's own version (`BuildConfig.VERSION_NAME`) that was running when
     * [updateNewerLine] was stored, or null for a cache written before this
     * was recorded.
     *
     * ADDITIVE, on purpose: an existing install keeps every stored setting.
     * A missing value simply reads as "cached by an older APK", which is
     * exactly what it is, and the update checker then drops only that one
     * cached line - never the "check for new versions" switch, the last-try
     * time, or anything else on the phone.
     */
    var updateNewerLineVersion: String?
        get() = prefs.getString(KEY_UPDATE_NEWER_VERSION, null)
        set(value) = prefs.edit {
            if (value == null) remove(KEY_UPDATE_NEWER_VERSION) else putString(KEY_UPDATE_NEWER_VERSION, value)
        }

    /**
     * Store the cached line and the app version that cached it in ONE commit
     * (or forget both). The pair is read together by
     * [com.jarvis.client.platform.UpdateChecker], so a crash between two
     * separate writes must never leave a line that looks newer than it is:
     * this way there is no gap to crash in.
     */
    fun setUpdateNewerLine(line: String?, version: String?) {
        prefs.edit {
            if (line == null) remove(KEY_UPDATE_NEWER) else putString(KEY_UPDATE_NEWER, line)
            if (version == null) remove(KEY_UPDATE_NEWER_VERSION) else putString(KEY_UPDATE_NEWER_VERSION, version)
        }
    }

    /** Why the last check did not get an answer, for Checks only, or null. */
    var updateProblem: String?
        get() = prefs.getString(KEY_UPDATE_PROBLEM, null)
        set(value) = prefs.edit { if (value == null) remove(KEY_UPDATE_PROBLEM) else putString(KEY_UPDATE_PROBLEM, value) }

    /**
     * The base URL. `http` rather than `https`: the desktop serves plain HTTP
     * over the tailnet, which is why the network security config exists at all.
     * A name typed without a port gets Atlas's, 4719 - see [BaseUrl].
     *
     * Null, too, for an address off the owner's own networks ([OwnNetwork],
     * CLAUDE.md 2026-09-26) - one an older version saved included - so
     * nothing, the token above all, is ever sent there. And null for one on
     * the owner's own networks that Android will not let this app reach in
     * plain http:// (a home-network number, a `.local` name, a raw 100.x
     * mesh number - [PhoneAddress]), which used to be accepted and then fail
     * every request as "the connection dropped". Not silently: [baseProblem]
     * says why, and every request and the event stream show that sentence
     * where they would show any other connection failure.
     */
    override fun baseUrl(): String? = BaseUrl.normalise(_host.value)?.takeIf {
        // Debug builds may reach a MockWebServer/emulator on loopback; a
        // release build keeps the strict ts.net/nord-only rule.
        PhoneAddress.problem(it, allowLoopback = com.jarvis.client.BuildConfig.DEBUG) == null
    }

    /** Why the saved address is not used, in one plain sentence, or null. */
    override fun baseProblem(): String? = BaseUrl.normalise(_host.value)?.let {
        PhoneAddress.problem(it, allowLoopback = com.jarvis.client.BuildConfig.DEBUG)
    }

    private companion object {
        const val PREFS = "jarvis_client"
        const val KEY_HOST = "host"
        const val KEY_LAST_EVENT = "last_event_id"
        const val KEY_PC_BOOT = "pc_boot"
        const val KEY_VERSION_NOTICE = "version_notice_dismissed"
        const val KEY_BARGE_IN = "barge_in"
        const val KEY_ONE_MOMENT = "one_moment"
        const val KEY_HEARD_SOUND = "heard_sound"
        const val KEY_KEEP_READING = "keep_reading"
        const val KEY_TIDY_SPEECH = "tidy_speech"
        const val KEY_HAPTIC_LEVEL = "haptic_level"

        /** The last "Mic button while Atlas is busy" choice the PC told us. */
        const val KEY_MIC_PRESS = "mic_press_mode"

        /** The owner's 2026-11-05 setting: off unless he turned it on. */
        const val KEY_READ_MEMORIES_ALOUD = "read_memories_aloud"
        const val KEY_LIVE_INTERRUPT = "live_interrupt"
        const val KEY_INTERRUPT = "interrupt"
        const val KEY_IDLE_PING = "idle_ping"
        const val KEY_BATTERY_NOTICE = "battery_notice"
        const val KEY_BATTERY_UPDATE_CHECK = "battery_update_check"
        const val KEY_BATTERY_MODE = "battery_mode"
        const val KEY_BATTERY_PAUSE_WAKE = "battery_pause_wake"
        const val KEY_OFFLINE_RETRY = "offline_retry"
        const val KEY_FREE_AI_MEMORY = "free_ai_memory"
        const val KEY_DOWNLOAD_RESUME = "download_resume"
        const val KEY_BATTERY_SETUP_DONE = "battery_setup_done"
        const val KEY_BATTERY_BUILD = "battery_build"
        const val KEY_BATTERY_WAS_ALLOWED = "battery_was_allowed"
        const val KEY_LIVE_BARGE_STYLE = "live_barge_style"
        const val KEY_WATCH_NOTIFICATIONS = "watch_notifications"
        const val KEY_PHONE_NOTIFICATIONS = "phone_notifications"
        const val KEY_KEEP_ALIVE_OFFERED = "keep_alive_offered"
        const val KEY_KEEP_ALIVE_PENDING = "keep_alive_pending"
        const val KEY_FLOATING_AVATAR = "floating_avatar"
        const val KEY_FLOATING_ICON_SIZE = "floating_icon_size"
        const val KEY_HANG_CLOSED = "hang_closed"
        const val KEY_FLOATING_ICON_MOTION = "floating_icon_motion"
        const val KEY_PIP_MODE = "pip_mode"
        const val KEY_ACTIVITY_PANEL = "activity_panel"
        const val KEY_ACTIVITY_PANEL_CONTROLS = "activity_panel_controls"
        const val KEY_UPDATE_CHECKS = "update_checks"
        const val KEY_UPDATE_ATLAS_MEANS = "update_atlas_means"
        const val KEY_UPDATE_LAST_TRY = "update_last_try_ms"
        const val KEY_UPDATE_NEWER = "update_newer_line"
        /** Additive key: absent on installs that cached a line before it existed. */
        const val KEY_UPDATE_NEWER_VERSION = "update_newer_line_version"
        const val KEY_UPDATE_PROBLEM = "update_problem"
        const val KEY_LISTEN_WANTED = "phone_listening_wanted"
        const val KEY_WAKE_STATS = "wake_stats"
        const val KEY_WAKE_AWAY = "wake_away"
        const val KEY_QUICK_STOP = "quick_stop"
        const val KEY_WAKE_LAST_ON = "wake_last_on"
        const val KEY_WAKE_LAST_THRESHOLD = "wake_last_threshold"
        /** `quick_tile_0`, `quick_tile_1`, ... - one per tile slot. */
        const val KEY_TILE_PREFIX = "quick_tile_"
        const val KEY_HOME_WIDGET_PREFIX = "home_widget_"
    }
}
