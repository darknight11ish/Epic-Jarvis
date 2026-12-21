package com.jarvis.client.data

import android.content.Context
import androidx.core.content.edit

/**
 * The PC's network card address for "Wake my PC" (2026-12-12), kept on this
 * phone only, written the one tidy way [com.jarvis.client.net.WakePc.tidy]
 * gives. Empty until the owner types it. A preference file that cannot be
 * opened reads as empty.
 */
class WakePcPrefs(context: Context) {
    private val prefs = context.applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    fun address(): String = runCatching { prefs.getString(KEY, "") ?: "" }.getOrDefault("")

    fun save(address: String) {
        runCatching { prefs.edit { putString(KEY, address) } }
    }

    private companion object {
        const val PREFS = "jarvis_wake_pc"
        const val KEY = "address"
    }
}
