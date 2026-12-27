package com.jarvis.client.data

import android.content.Context
import androidx.core.content.edit

/**
 * The "Reading texts" switch, kept on this phone only. OFF on a fresh install:
 * the PC has no way to turn it on, only the owner's tap here (with Android's
 * own permission dialog) does.
 */
class PhoneTextsStore(context: Context) {
    private val prefs = context.applicationContext.getSharedPreferences("phone_texts", Context.MODE_PRIVATE)

    fun on(): Boolean = prefs.getBoolean("on", false)

    fun set(on: Boolean) {
        prefs.edit { putBoolean("on", on) }
    }
}
