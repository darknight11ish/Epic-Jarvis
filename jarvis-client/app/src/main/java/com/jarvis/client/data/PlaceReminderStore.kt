package com.jarvis.client.data

import android.content.Context
import androidx.core.content.edit

/**
 * The place reminders (2026-12-12), kept on this phone only. The app's backup
 * is off (`allowBackup="false"`), so the saved spots are not copied to any
 * cloud backup either. A preference file that cannot be read reads as empty.
 */
class PlaceReminderStore(context: Context) {
    private val prefs = context.applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    fun all(): List<PlaceReminder> =
        PlaceReminders.decode(runCatching { prefs.getString(KEY, null) }.getOrNull())

    fun save(list: List<PlaceReminder>) {
        runCatching { prefs.edit { putString(KEY, PlaceReminders.encode(list)) } }
    }

    private companion object {
        const val PREFS = "jarvis_place_reminders"
        const val KEY = "list"
    }
}
