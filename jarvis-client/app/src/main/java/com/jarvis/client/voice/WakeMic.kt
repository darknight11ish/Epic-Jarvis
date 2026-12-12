package com.jarvis.client.voice

/**
 * Which microphone "Hey Atlas" is hearing you on, in words (the field-test
 * sheet's W7 question: with earbuds in, does the phone listen through the
 * earbuds or through its own microphone?).
 *
 * This only NAMES the route Android picked for the wake word's recorder
 * (`AudioRecord.getRoutedDevice()`). It changes nothing: the wake word still
 * opens the recorder exactly as before, so a Bluetooth earbud is not switched
 * into its lower-quality call mode just to listen. Atlas Live has its own
 * "Microphone when a car is connected" choice ([LiveAudioRoute.MicChoice]).
 *
 * Pure Kotlin so `WakeMicTest` holds the wording on a plain JVM.
 */
object WakeMic {
    /** [type] is an `AudioDeviceInfo.TYPE_*` value, or null when Android has not said yet. */
    fun describe(type: Int?): String? = when (type) {
        null -> null
        LiveAudioRoute.TYPE_BUILTIN_MIC -> "this phone's own microphone"
        LiveAudioRoute.TYPE_WIRED_HEADSET, LiveAudioRoute.TYPE_USB_HEADSET -> "the headset plugged into the phone"
        LiveAudioRoute.TYPE_BLUETOOTH_SCO, LiveAudioRoute.TYPE_BLE_HEADSET -> "a Bluetooth headset's microphone"
        else -> "a microphone Android did not name (type $type)"
    }

    /** The sentence under the listening status, or null while the route is unknown. */
    fun sentence(type: Int?): String? = describe(type)?.let { "Hearing you on $it." }
}
