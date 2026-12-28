package com.jarvis.client.platform

import android.media.AudioDeviceInfo
import android.media.AudioManager

/**
 * The Bluetooth audio devices connected now, by name, from Android's own audio
 * device list. No Bluetooth permission is needed for this.
 */
object BluetoothAudio {

    private val TYPES = setOf(
        AudioDeviceInfo.TYPE_BLUETOOTH_A2DP,
        AudioDeviceInfo.TYPE_BLUETOOTH_SCO,
        AudioDeviceInfo.TYPE_BLE_HEADSET,
        AudioDeviceInfo.TYPE_BLE_SPEAKER,
        AudioDeviceInfo.TYPE_HEARING_AID,
    )

    fun names(audio: AudioManager): Set<String> =
        runCatching { names(audio.getDevices(AudioManager.GET_DEVICES_OUTPUTS)) }.getOrDefault(emptySet())

    fun names(devices: Array<out AudioDeviceInfo>): Set<String> =
        devices.filter { it.isSink && it.type in TYPES }
            .mapNotNull { it.productName?.toString()?.trim()?.takeIf(String::isNotEmpty) }
            .toSet()
}
