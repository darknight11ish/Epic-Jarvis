package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.width
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.WakeWord
import com.jarvis.client.service.WakeListen
import com.jarvis.client.ui.parts.Dot
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.theme.LocalChrome
import com.jarvis.client.voice.BargeIn
import com.jarvis.client.voice.HeardSound
import com.jarvis.client.voice.LiveRules
import com.jarvis.client.voice.MicPress
import com.jarvis.client.voice.OneMoment
import com.jarvis.client.voice.QuickStop
import com.jarvis.client.voice.WakeMic
import com.jarvis.client.voice.WakeRules
import com.jarvis.client.voice.OrtWakeModels

/**
 * "Hey Atlas": the desktop's switch, and this phone's own listening.
 *
 * The "Hey Atlas" switches, in Settings, under Voice (moved from Platform
 * checks by the settings audit of 2026-09-30, so they sit with the other voice
 * settings, as on the desktop's #voice; Checks keeps a short status card,
 * [WakeWordSummaryCard], that opens this).
 *
 * Two switches, on purpose, because they are two different things.
 *
 * THE DESKTOP'S SWITCH says whether Atlas takes wake-word clips at all.
 * Turning it on is a change to where Atlas listens, so it is an approval
 * card (`change_own_config`), never a toggle that flips here: "Turn on"
 * asks, and the card is where the owner decides. Off is immediate.
 *
 * THIS PHONE'S LISTENING is the microphone on this handset, open for as long
 * as it is on (`WakeWordService`, with a notification and Android's
 * microphone dot the whole time). It can only be switched on while the
 * desktop's switch is on, and it is never on by default or after a restart.
 *
 * Three states for the desktop, not a checkbox, because [WakeWord.UNKNOWN]
 * must never render as off - see that type. And the state shown is always the
 * one the desktop last reported, never the one just requested.
 */
@Composable
internal fun WakeWordSwitchesCard(
    state: WakeWord,
    busy: Boolean,
    notice: String?,
    onTurnOff: (() -> Unit)?,
    onRecheck: (() -> Unit)?,
    onTurnOn: (() -> Unit)?,
    pending: Boolean,
    phone: WakeListen,
    onPhone: ((Boolean) -> Unit)?,
    interrupt: String? = null,
    bargeInEchoCanceller: Boolean = false,
    onInterrupt: ((String) -> Unit)? = null,
    /**
     * "When you talk over Atlas in Live" ([LiveRules.BARGE_STYLE]): pause at
     * once (default, the owner's answer of 2026-12-13) or lower its voice
     * first. This phone's own. Null in a preview that does not own it.
     */
    bargeStyle: String? = null,
    onBargeStyle: ((String) -> Unit)? = null,
    oneMoment: Boolean? = null,
    onOneMoment: ((Boolean) -> Unit)? = null,
    heardSound: Boolean? = null,
    onHeardSound: ((Boolean) -> Unit)? = null,
    tidySpeech: Boolean? = null,
    onTidySpeech: ((Boolean) -> Unit)? = null,
    keepReading: Boolean? = null,
    onKeepReading: ((Boolean) -> Unit)? = null,
    hapticLevel: com.jarvis.client.ui.HapticLevel? = null,
    onHapticLevel: ((com.jarvis.client.ui.HapticLevel) -> Unit)? = null,
    /** "Mic button while Atlas is busy" ([MicPress]); null hides the row. */
    micPress: MicPress.Mode? = null,
    onMicPress: ((MicPress.Mode) -> Unit)? = null,
    /**
     * "Read out answers that use what Atlas remembers" - the owner's setting
     * of 2026-11-05, on THIS phone only and ON by default since his decision
     * of 2026-11-07 (the PC now has its own read-aloud switch; this row is
     * this phone's rule). Null only in a preview/test that does not own the
     * setting; the real screen always passes it.
     */
    memoryAloud: Boolean? = null,
    onMemoryAloud: ((Boolean) -> Unit)? = null,
    /** "Check my voice on my locked phone" (2026-11-03): null = the PC has not answered. */
    voiceCheck: Boolean? = null,
    onVoiceCheck: ((Boolean) -> Unit)? = null,
    voiceCheckNotice: String? = null,
    // Atlas Live without voice training: the PC's switch; null = no answer.
    untrained: Boolean? = null,
    onUntrained: ((Boolean) -> Unit)? = null,
    untrainedNotice: String? = null,
    /**
     * "Listen while my PC is off" (the owner's answer of 2026-12-13): THIS
     * phone's own switch, ON by default. Null only in a preview/test.
     */
    wakeAway: Boolean? = null,
    onWakeAway: ((Boolean) -> Unit)? = null,
    /** "Hey Atlas" was ON the last time the PC answered. */
    wakeLastOn: Boolean = false,
    /**
     * Quick phrase "Stop" for a ringing alarm (2026-12-15): THIS phone's own
     * switch, OFF by default. Null only in a preview/test.
     */
    quickStop: Boolean? = null,
    onQuickStop: ((Boolean) -> Unit)? = null,
) {
    var statsReset by remember { mutableIntStateOf(0) }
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
            // The owner's ruling of 2026-11-25: the phrase is read from the ONE
            // constant beside WAKE_FILE (OrtWakeModels.WAKE_PHRASE), never
            // typed here, so the plate cannot promise a phrase the phone's
            // own model does not hear.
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
        Text(
            when {
                state == WakeWord.ON ->
                    "Your desktop takes \"${OrtWakeModels.WAKE_PHRASE}\". It checks the phrase and your voice " +
                        "again before it writes down a word."
                state == WakeWord.OFF && pending ->
                    "A card to turn it on is waiting. ${com.jarvis.client.net.Approvals.WHERE} " +
                        "Nothing listens until you do."
                state == WakeWord.OFF ->
                    "Off. Nothing can wake Atlas by speaking a phrase; the talk button still works."
                else ->
                    "The desktop has not answered, so this is not known. It is not being " +
                        "reported as off, because \"off\" and \"could not ask\" are not the " +
                        "same thing and only one of them is safe to believe."
            },
            style = MaterialTheme.typography.bodySmall,
            color = chrome.textMid,
        )

        Gap(8)
        Text(
            // True whatever the desktop says: this handset listens only while
            // its own switch below is on.
            when (phone) {
                WakeListen.Off ->
                    "This phone is not listening. Its microphone opens only while you hold " +
                        "the talk button, or while \"Listen on this phone\" is on."
                WakeListen.Starting -> "This phone is starting to listen…"
                WakeListen.Listening ->
                    "This phone is listening. The microphone stays open - Android shows its " +
                        "microphone dot and a notification the whole time - but nothing leaves " +
                        "the phone until it hears \"${OrtWakeModels.WAKE_PHRASE}\". It also uses some battery."
                WakeListen.Heard -> "Heard \"${OrtWakeModels.WAKE_PHRASE}\" - listening to what you say next."
                WakeListen.Paused -> "Paused while the talk button has the microphone."
                is WakeListen.Failed -> "This phone stopped listening: ${phone.why}"
            },
            style = MaterialTheme.typography.bodySmall,
            color = if (phone is WakeListen.Failed) chrome.warnInk else chrome.textMid,
        )

        if (notice != null) {
            Gap(8)
            Text(notice, style = MaterialTheme.typography.bodySmall, color = chrome.warnInk)
        }

        // Which microphone it hears you on (voice/WakeMic.kt): words only.
        if (onPhone != null && phone.on) {
            val micType by com.jarvis.client.service.WakeWordService.mic.collectAsState()
            WakeMic.sentence(micType)?.let {
                Gap(4)
                Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
            }
        }

        // Counting is opt-in (the owner, 2026-12-31). What was counted before
        // stays until Reset.
        if (onPhone != null) WakeCountingSwitch()

        // Numbers from this phone's own pocket (voice/WakeStats.kt): whole
        // counts only, kept here, never sent. Re-read whenever the listener
        // changes state, which is when they change.
        if (onPhone != null) {
            // A minute's tick while listening, so the running session's time
            // shows as it grows (field test 2026-12-18, finding 14).
            var minuteTick by remember { mutableIntStateOf(0) }
            androidx.compose.runtime.LaunchedEffect(phone.on) {
                while (phone.on) {
                    kotlinx.coroutines.delay(60_000L)
                    minuteTick++
                }
            }
            val statsLine = remember(phone, statsReset, minuteTick) {
                val since = com.jarvis.client.service.WakeWordService.liveSinceMs
                val liveMs = if (since > 0L) android.os.SystemClock.elapsedRealtime() - since else 0L
                runCatching {
                    com.jarvis.client.voice.WakeStats.decode(JarvisRuntime.settings.wakeStats).sentence(liveMs)
                }.getOrNull()
            }
            if (statsLine != null) {
                Gap(8)
                Text(statsLine, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
                Gap(4)
                Secondary(
                    text = "Reset these numbers",
                    enabled = true,
                    modifier = Modifier.fillMaxWidth(),
                    onClick = {
                        runCatching { JarvisRuntime.settings.wakeStats = null }
                        statsReset++
                    },
                )
            }
        }

        if (onPhone != null && phone.on) {
            Gap(12)
            Secondary(
                text = "Stop listening on this phone",
                enabled = true,
                modifier = Modifier.fillMaxWidth(),
                onClick = { onPhone(false) },
            )
        } else if (onPhone != null &&
            WakeRules.offerListen(state == WakeWord.ON, state == WakeWord.UNKNOWN, wakeAway == true, wakeLastOn)
        ) {
            Gap(12)
            Primary(
                text = "Listen on this phone",
                enabled = !busy,
                modifier = Modifier.fillMaxWidth(),
                onClick = { onPhone(true) },
            )
            Gap(4)
            Text(
                "Keeps the microphone open until you stop it, restart the phone, or " +
                    "Android closes Atlas. Off by default, and never turns itself on.",
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textMid,
            )
        }

        // "Interrupting Jarvis": ONE setting, for "Hey Atlas" replies and
        // Atlas Live alike (the owner's answer of 2026-09-28 merged "Interrupt
        // Atlas while it talks" and "Interrupting Atlas in Live"). Shown
        // whether or not "Hey Atlas" is on - it matters in Live too. This
        // phone's own; no card either way.
        if (interrupt != null && onInterrupt != null) {
            Gap(12)
            Text(
                LiveRules.INTERRUPT_TITLE,
                style = MaterialTheme.typography.labelLarge,
                color = chrome.textHi,
            )
            LiveRules.INTERRUPT.forEach { c ->
                Gap(6)
                OptionChip(
                    label = if (c.recommended) "${c.label} (recommended)" else c.label,
                    isSelected = interrupt == c.id,
                    modifier = Modifier.fillMaxWidth(),
                    onClick = { onInterrupt(c.id) },
                )
                Gap(4)
                Text(c.detail, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
            }
            if (interrupt == LiveRules.INTERRUPT_VOICE && !bargeInEchoCanceller) {
                Gap(4)
                Text(
                    BargeIn.describe(true, echoCancellerAvailable = false),
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.warnInk,
                )
            }
            // "When you talk over Atlas in Live": only matters when talking
            // over Atlas interrupts it, so it shows under "Interrupt by voice".
            if (interrupt == LiveRules.INTERRUPT_VOICE && bargeStyle != null && onBargeStyle != null) {
                Gap(12)
                Text(
                    LiveRules.BARGE_TITLE,
                    style = MaterialTheme.typography.labelLarge,
                    color = chrome.textHi,
                )
                LiveRules.BARGE_STYLE.forEach { c ->
                    Gap(6)
                    OptionChip(
                        label = if (c.recommended) "${c.label} (recommended)" else c.label,
                        isSelected = bargeStyle == c.id,
                        modifier = Modifier.fillMaxWidth(),
                        onClick = { onBargeStyle(c.id) },
                    )
                    Gap(4)
                    Text(c.detail, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
                }
            }
        }

        // What a press of the mic does while Atlas is busy (2026-12-21): one
        // choice of three, the PC's value, shared with the desktop.
        if (micPress != null && onMicPress != null) {
            Gap(12)
            Text(
                MicPress.NAME,
                style = MaterialTheme.typography.labelLarge,
                color = chrome.textHi,
            )
            Gap(4)
            Text(
                MicPress.describe(micPress),
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textMid,
            )
            MicPress.Mode.entries.forEach { mode ->
                Gap(6)
                Secondary(
                    text = if (mode == micPress) "${mode.label} (chosen)" else mode.label,
                    enabled = mode != micPress,
                    modifier = Modifier.fillMaxWidth(),
                    onClick = { onMicPress(mode) },
                )
            }
            Gap(4)
            Text(
                MicPress.NOTE,
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textMid,
            )
        }

        // "Listen while my PC is off" (2026-12-13). This phone's own switch:
        // it decides only whether listening may START while the PC cannot be
        // reached. Nothing is sent while the PC is away either way, so no card.
        if (wakeAway != null && onWakeAway != null) {
            Gap(12)
            Text(
                WakeRules.AWAY_NAME,
                style = MaterialTheme.typography.labelLarge,
                color = chrome.textHi,
            )
            Gap(4)
            Text(
                WakeRules.describeAway(wakeAway),
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textMid,
            )
            Gap(6)
            Secondary(
                text = if (wakeAway) "Wait for my PC first" else "Listen while my PC is off",
                enabled = true,
                modifier = Modifier.fillMaxWidth(),
                onClick = { onWakeAway(!wakeAway) },
            )
        }

        // Quick phrase "Stop" (2026-12-15, voice/QuickStop.kt): Google's
        // "Quick phrases" for alarms, on Atlas's own ringing alarms. Off by
        // default, with the same "may go off by mistake" note Google shows.
        // Stopping an alarm only does less, so no card either way.
        if (quickStop != null && onQuickStop != null) {
            Gap(12)
            Text(
                QuickStop.NAME,
                style = MaterialTheme.typography.labelLarge,
                color = chrome.textHi,
            )
            Gap(4)
            Text(
                QuickStop.describe(quickStop),
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textMid,
            )
            Gap(6)
            Secondary(
                text = if (quickStop) QuickStop.TURN_OFF else QuickStop.TURN_ON,
                enabled = true,
                modifier = Modifier.fillMaxWidth(),
                onClick = { onQuickStop(!quickStop) },
            )
            Gap(4)
            Text(
                QuickStop.NOTE,
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textMid,
            )
        }

        // Not tied to "Hey Atlas": it is about any spoken question, the
        // talk button's too. This phone's own switch; the desktop has its own.
        if (oneMoment != null && onOneMoment != null) {
            Gap(12)
            Text(
                OneMoment.NAME,
                style = MaterialTheme.typography.labelLarge,
                color = chrome.textHi,
            )
            Gap(4)
            Text(
                OneMoment.describe(oneMoment),
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textMid,
            )
            Gap(6)
            Secondary(
                text = if (oneMoment) "Stay quiet while I wait" else "Say \"One moment\"",
                enabled = true,
                modifier = Modifier.fillMaxWidth(),
                onClick = { onOneMoment(!oneMoment) },
            )
        }

        // THE OWNER'S 2026-11-03 ASK - ONE setting over the ONE voice-check
        // rule (voice/VoiceCheckRule.kt, the PC's own copy is
        // jarvis_live.voice_check_needed). ON (the default) is the EXEMPTION
        // the owner asked for: only the wake phrase on a LOCKED phone checks, and
        // Live started on an unlocked phone does not. OFF withdraws that
        // exemption and gives the OLD, FULL checks back, with the phone's
        // unlock then ignored - it is never "no checks", which is why OFF is
        // the stricter direction and applies at once while ON asks first (ONE
        // card on the PC). THE WAKE-WORD HALF IS NOT APPLIED YET (DEF-033):
        // the wake phrase is still checked on an unlocked phone until a later PC
        // update, which is MORE checking than the rule asks, never less, and
        // this switch says so in its own words rather than claiming it.
        // `null` is "the PC has not answered", never "off" - it says so and
        // offers nothing to press.
        if (onUntrained != null) {
            Gap(12)
            Text(
                com.jarvis.client.voice.LiveRules.UNTRAINED_LABEL,
                style = MaterialTheme.typography.labelLarge,
                color = chrome.textHi,
            )
            Gap(4)
            Text(
                when (untrained) {
                    true -> "On. " + com.jarvis.client.voice.LiveRules.UNTRAINED_WHAT
                    false -> "Off. Atlas Live needs your voice trained first."
                    null -> com.jarvis.client.voice.LiveRules.UNTRAINED_UNKNOWN
                },
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textMid,
            )
            if (untrained != null) {
                Gap(6)
                Secondary(
                    text = if (untrained) com.jarvis.client.voice.LiveRules.UNTRAINED_TURN_OFF
                    else com.jarvis.client.voice.LiveRules.UNTRAINED_TURN_ON,
                    enabled = true,
                    modifier = Modifier.fillMaxWidth(),
                    onClick = { onUntrained(!untrained) },
                )
            }
            if (untrainedNotice != null) {
                Gap(4)
                Text(
                    untrainedNotice,
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textMid,
                )
            }
        }
        if (onVoiceCheck != null) {
            Gap(12)
            // THE HEADING NAMES THE GROUP; IT MUST NOT RESTATE THE SETTING.
            // It used to read "Only check my voice on a locked phone", which is
            // the same sentence as the button that turns the setting ON
            // ("Only check it on my locked phone") - so the card said one thing
            // twice, 25 lines apart, and the button read like a status line that
            // might do nothing (audit 2026-11-16, finding 3). The paragraph
            // below says what is checked when, and the button says which way the
            // next tap moves it, so the heading only says what the setting is.
            Text(
                "Checking your voice",
                style = MaterialTheme.typography.labelLarge,
                color = chrome.textHi,
            )
            Gap(4)
            Text(
                when (voiceCheck) {
                    true -> "Atlas checks your voice when you say " +
                        "\"${OrtWakeModels.WAKE_PHRASE}\" on a locked phone, and when " +
                        "Atlas Live starts on a locked phone. Pressing the mic never checks, " +
                        "and Live started on an unlocked phone does not either. Saying " +
                        "\"${OrtWakeModels.WAKE_PHRASE}\" on an unlocked phone is still " +
                        "checked for now - a later PC update stops that."
                    false -> "Atlas checks your voice every time you say " +
                        "\"${OrtWakeModels.WAKE_PHRASE}\", and every time Atlas Live starts, " +
                        "locked or not. Pressing the mic never checks."
                    null -> "Your PC has not answered yet, so this is not shown as off. " +
                        "The microphone buttons and Live work either way."
                },
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textMid,
            )
            if (voiceCheck != null) {
                Gap(6)
                Secondary(
                    text = if (voiceCheck) "Check it on my unlocked phone too"
                    else "Only check it on my locked phone",
                    enabled = true,
                    modifier = Modifier.fillMaxWidth(),
                    onClick = { onVoiceCheck(!voiceCheck) },
                )
            }
            if (voiceCheckNotice != null) {
                Gap(4)
                Text(
                    voiceCheckNotice,
                    style = MaterialTheme.typography.labelSmall,
                    color = chrome.textMid,
                )
            }
        }

        // THE OWNER'S OWN SETTING OF 2026-11-05, and this phone's alone. It
        // became ON by default on 2026-11-07 ("i wanted to read everything out
        // loud ... unless it's extremely sensitive information it's okay"), so
        // it covers EVERY voice answer on this phone - the mic press, "hey
        // Atlas" and Atlas Live - plus a typed answer read aloud. The PC's
        // own read-aloud switch (Wave 9) is separate and unchanged by this
        // row; every sensitive/private rule still holds. Q7 (2026-11-08): one
        // subtle line says the default without a banner.
        if (memoryAloud != null && onMemoryAloud != null) {
            Gap(12)
            Text(
                com.jarvis.client.voice.MemoryAloud.NAME,
                style = MaterialTheme.typography.labelLarge,
                color = chrome.textHi,
            )
            Gap(2)
            Text(
                com.jarvis.client.voice.MemoryAloud.SUBTITLE,
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textMid,
            )
            Gap(4)
            Text(
                com.jarvis.client.voice.MemoryAloud.describe(memoryAloud),
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textMid,
            )
            Gap(6)
            Secondary(
                text = if (memoryAloud) {
                    com.jarvis.client.voice.MemoryAloud.TURN_OFF
                } else {
                    com.jarvis.client.voice.MemoryAloud.TURN_ON
                },
                enabled = true,
                modifier = Modifier.fillMaxWidth(),
                onClick = { onMemoryAloud(!memoryAloud) },
            )
            Gap(4)
            Text(
                com.jarvis.client.voice.MemoryAloud.NOTE,
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textMid,
            )
        }

        // Beside "One moment", and like it about any spoken question (the
        // talk button's too). This phone's own; the desktop has its own.
        if (heardSound != null && onHeardSound != null) {
            Gap(12)
            Text(
                HeardSound.NAME,
                style = MaterialTheme.typography.labelLarge,
                color = chrome.textHi,
            )
            Gap(4)
            Text(
                HeardSound.describe(heardSound),
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textMid,
            )
            Gap(6)
            Secondary(
                text = if (heardSound) "No sound when I finish" else "Play the sound",
                enabled = true,
                modifier = Modifier.fillMaxWidth(),
                onClick = { onHeardSound(!heardSound) },
            )
        }

        // "Tidy what I say" (2026-12-27): this phone's own; the desktop has its own.
        if (tidySpeech != null && onTidySpeech != null) {
            Gap(12)
            Text(
                "Tidy what I say",
                style = MaterialTheme.typography.labelLarge,
                color = chrome.textHi,
            )
            Gap(4)
            Text(
                if (tidySpeech) {
                    "On. Dictate takes out false starts and fixes punctuation, a few seconds slower. " +
                        "Say \"make it shorter\" or \"undo that\" to change the words in the box."
                } else {
                    "Off. Dictate writes what you said, without the \"um\"s."
                },
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textMid,
            )
            Gap(6)
            Secondary(
                text = if (tidySpeech) "Write it as I say it" else "Tidy my words",
                enabled = true,
                modifier = Modifier.fillMaxWidth(),
                onClick = { onTidySpeech(!tidySpeech) },
            )
        }

        // "Read aloud" and a new typed message (2026-12-22). This phone's own.
        if (keepReading != null && onKeepReading != null) {
            Gap(12)
            Text(
                "When I send a new message, keep reading aloud",
                style = MaterialTheme.typography.labelLarge,
                color = chrome.textHi,
            )
            Gap(4)
            Text(
                if (keepReading) {
                    "On. An answer being read aloud carries on to the end. Stop ends it, and so does talking to Atlas."
                } else {
                    "Off. Sending a new message stops the reading."
                },
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textMid,
            )
            Gap(6)
            Secondary(
                text = if (keepReading) "Stop reading when I send" else "Keep reading",
                enabled = true,
                modifier = Modifier.fillMaxWidth(),
                onClick = { onKeepReading(!keepReading) },
            )
        }

        // Haptics (2026-12-08): this phone's own buzzes, not a PC setting. It
        // also stays quiet when Android's own "Touch feedback" is off.
        if (hapticLevel != null && onHapticLevel != null) {
            Gap(12)
            Text(
                "Buzz feedback",
                style = MaterialTheme.typography.labelLarge,
                color = chrome.textHi,
            )
            Gap(4)
            Text(
                "Short buzzes for approvals, when I start or stop listening, and when something goes wrong. " +
                    "Currently: ${hapticLevel.label}. Stays quiet if your phone's Touch feedback is off or the ringer is silent.",
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textMid,
            )
            Gap(6)
            Secondary(
                text = "Change to " + com.jarvis.client.ui.HapticLevel.entries
                    .let { it[(it.indexOf(hapticLevel) + 1) % it.size] }.label,
                enabled = true,
                modifier = Modifier.fillMaxWidth(),
                onClick = {
                    val all = com.jarvis.client.ui.HapticLevel.entries
                    onHapticLevel(all[(all.indexOf(hapticLevel) + 1) % all.size])
                },
            )
        }

        if (state == WakeWord.ON && onTurnOff != null) {
            Gap(12)
            Primary(
                text = if (busy) "Turning it off…" else "Turn the wake word off",
                color = chrome.warnInk,
                enabled = !busy,
                modifier = Modifier.fillMaxWidth(),
                onClick = onTurnOff,
            )
        }

        if (state == WakeWord.OFF && !pending && onTurnOn != null) {
            Gap(12)
            Primary(
                text = if (busy) "Asking…" else "Turn on \"${OrtWakeModels.WAKE_PHRASE}\"",
                enabled = !busy,
                modifier = Modifier.fillMaxWidth(),
                onClick = onTurnOn,
            )
            Gap(4)
            Text(
                "This raises an approval card. Nothing changes until you approve it, " +
                    "and then nothing listens until you switch listening on here or on the desktop.",
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textMid,
            )
        }

        if ((state == WakeWord.UNKNOWN || pending) && onRecheck != null) {
            Gap(12)
            Secondary(
                text = if (busy) "Asking…" else "Ask the desktop again",
                enabled = !busy,
                modifier = Modifier.fillMaxWidth(),
                onClick = onRecheck,
            )
        }
    }
}
