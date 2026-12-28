package com.jarvis.client.car

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager

/** Every sentence the car reader says, in one place. */
object CarCopy {
    val PERMISSIONS = arrayOf(Manifest.permission.BLUETOOTH_SCAN, Manifest.permission.BLUETOOTH_CONNECT)

    fun permitted(context: Context): Boolean =
        PERMISSIONS.all { context.checkSelfPermission(it) == PackageManager.PERMISSION_GRANTED }

    const val INTRO = "An optional extra for an OBD plug: the small Bluetooth reader that goes " +
        "into the socket under the dashboard. Made for a Chevrolet Bolt. Atlas only reads from " +
        "the car: it never clears codes or changes anything. It reads when you ask and " +
        "disconnects again. It has not been tried on a real car yet."
    const val DRIVER_ASSIST = "If you drive with StarPilot or another openpilot system, keep the " +
        "plug out while driving until you know the two are safe together. That has not been checked."
    const val HOW_TO_ASK = "Then type, for example, \"check my car\", \"how much charge does my " +
        "car have\", \"car battery health\" or \"turn off the car reader\". The keyboard's " +
        "microphone works; Atlas's Talk button does not read the car yet."
    const val SWITCH = "Car reader"
    const val FIND = "Find my plug"
    const val FINDING = "Looking for plugs. This takes a few seconds."
    const val NONE_FOUND = "No plug found. Check it is in the car's socket, the car is on, and " +
        "Bluetooth is on."
    const val TEST = "Read my car now"
    const val READING = "Reading the car…"
    const val NEEDS_PERMISSION = "Atlas needs the \"Nearby devices\" permission to find the plug."
    const val TURNED_OFF = "Car reader off. Atlas will not connect to the plug until you turn it " +
        "on again. The plug itself stays powered while it is in the socket; unplug it to stop that."
    const val TURNED_ON = "Car reader on."
    const val ON_PICK_PLUG = "Car reader on. Now pick your plug: Settings, Car reader, Find my plug."
    const val IS_OFF = "The car reader is off. Say \"turn on the car reader\" first."
    const val PICK_PLUG = "Pick your plug first: Settings, Car reader, Find my plug."
    const val NO_PERMISSION = "$NEEDS_PERMISSION Open Settings, Car reader, and tap Find my plug."
    const val NOT_REACHED = "Could not reach the plug. Check it is in the socket, Bluetooth is " +
        "on, you are near the car, and no other app is using the plug."

    fun chosen(name: String) = "Plug: $name"
}
