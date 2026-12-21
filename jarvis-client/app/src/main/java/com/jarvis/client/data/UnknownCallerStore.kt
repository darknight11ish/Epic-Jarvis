package com.jarvis.client.data

import android.content.Context
import androidx.core.content.edit

/**
 * The unknown-callers choice and list (2026-12-12), kept on this phone only.
 * The app's backup is off, so the numbers are not copied to a cloud backup
 * either. A preference file that cannot be read reads as Off and empty.
 */
class UnknownCallerStore(context: Context) {
    private val prefs = context.applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    fun mode(): UnknownCallers.Mode =
        UnknownCallers.parseMode(runCatching { prefs.getString(MODE, null) }.getOrNull())

    fun setMode(m: UnknownCallers.Mode) {
        runCatching { prefs.edit { putString(MODE, m.name) } }
    }

    fun all(): List<ScreenedCall> =
        UnknownCallers.decode(runCatching { prefs.getString(LIST, null) }.getOrNull())

    fun add(call: ScreenedCall) {
        runCatching { prefs.edit { putString(LIST, UnknownCallers.encode(UnknownCallers.add(all(), call))) } }
    }

    fun clear() {
        runCatching { prefs.edit { remove(LIST) } }
    }

    private companion object {
        const val PREFS = "jarvis_unknown_callers"
        const val MODE = "mode"
        const val LIST = "list"
    }
}
