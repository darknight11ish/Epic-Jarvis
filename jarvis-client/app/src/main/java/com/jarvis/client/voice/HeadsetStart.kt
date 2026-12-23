package com.jarvis.client.voice

/**
 * May a headset's voice-command press start Jarvis Live with no tap? (The
 * owner's choice of 2026-12-22.) Pure, so HeadsetStartTest can hold each rule.
 *
 * Android does not say who sent `VOICE_COMMAND`: the headphones and any other
 * app look the same. So every condition must hold, and anything unreadable
 * means no - the press then only opens the Live screen, as with the setting
 * off.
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

    /** A Bluetooth headset with a microphone (hands-free or LE Audio), not a speaker that only plays. */
    fun headsetConnected(deviceTypes: List<Int>): Boolean =
        deviceTypes.any { it == LiveAudioRoute.TYPE_BLUETOOTH_SCO || it == LiveAudioRoute.TYPE_BLE_HEADSET }

    const val TITLE = "Start Atlas Live from my headphone button"
    const val DETAIL =
        "Holding your headphones' voice button starts Atlas Live with no tap, only while " +
            "this phone is unlocked and a Bluetooth headset is connected. Other apps on this " +
            "phone can send the same signal, so one could start the microphone too - you " +
            "would see the Live screen. Off, the button only opens the Live screen."
    const val APP_LOCK_NOTE =
        "If App lock is asking for your fingerprint, the button only opens the screen: unlock, " +
            "then tap Start."
}
