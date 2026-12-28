package com.jarvis.client.voice

/**
 * May a headset's voice-command press start Atlas Live with no tap? (The
 * owner's choice of 2026-12-22.) Pure, so HeadsetStartTest can hold each rule.
 *
 * Android does not say who sent `VOICE_COMMAND`: the headphones and any other
 * app look the same. So every condition must hold, and anything unreadable
 * means no - the press then only opens the Live screen, as with the setting
 * off.
 *
 * Two rules, one per state of the phone: [mayStart] for an unlocked phone and
 * [mayStartLocked] for a locked one (the owner's choice of 2026-12-22: also
 * when locked). A locked start is always sent to the PC as locked, so the voice
 * check runs; approval cards still need the phone unlocked.
 */
object HeadsetStart {

    /**
     * @param settingOn "Start Atlas Live from my headphone button", off by default.
     * @param phoneLocked the phone's lock screen is up; null when it cannot be read.
     * @param appWouldLock Atlas's own App lock is asking, or would now.
     * @param deviceTypes `AudioDeviceInfo.TYPE_*` of the devices a call can use.
     */
    fun mayStart(
        settingOn: Boolean,
        phoneLocked: Boolean?,
        appWouldLock: Boolean,
        deviceTypes: List<Int>,
    ): Boolean =
        settingOn && phoneLocked == false && !appWouldLock && headsetConnected(deviceTypes)

    /**
     * The press on a LOCKED phone (or one behind its lock screen).
     *
     * @param appLockOn Atlas's own App lock is switched on. It refuses: App lock
     *   ends Live on a locked phone ("End Live when"), and its fingerprint
     *   cannot be asked over the lock screen.
     */
    fun mayStartLocked(settingOn: Boolean, appLockOn: Boolean, deviceTypes: List<Int>): Boolean =
        settingOn && !appLockOn && headsetConnected(deviceTypes)

    /** A Bluetooth headset with a microphone (hands-free or LE Audio), not a speaker that only plays. */
    fun headsetConnected(deviceTypes: List<Int>): Boolean =
        deviceTypes.any { it == LiveAudioRoute.TYPE_BLUETOOTH_SCO || it == LiveAudioRoute.TYPE_BLE_HEADSET }

    /** Shown over the lock screen while a locked start is under way. Nothing private. */
    const val STARTING = "Starting Atlas Live. Say a full sentence, so it can check your voice."
    const val STARTING_UNLOCKED = "Starting Atlas Live."
    const val NOT_STARTED = "Atlas Live did not start. Unlock the phone and start it in Atlas."

    const val TITLE = "Start Atlas Live from my headphone button"
    const val DETAIL =
        "Holding your headphones' voice button starts Atlas Live in the background, with " +
            "no tap and without opening Atlas, while a Bluetooth headset is connected, " +
            "also when this phone is locked. On a locked " +
            "phone Atlas answers nothing until it recognises your voice, and approval cards " +
            "still need you to unlock. The risk left: other apps on this phone can send the " +
            "same signal, and a recording of your voice might pass the voice check. Off, " +
            "the button only opens the Live screen."
    const val APP_LOCK_NOTE =
        "With App lock on, the button does not start Live on a locked phone. If App lock is " +
            "asking for your fingerprint, the button only opens the screen: unlock, then tap Start."
}
