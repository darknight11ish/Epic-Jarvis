package com.jarvis.client.data

import android.content.Context
import androidx.core.content.edit

/**
 * Whether the Today card also shows the briefing's goals (2026-12-10). One
 * yes/no flag, kept on this phone, OFF until the owner turns it on. Never a
 * goal's words. A preference file that cannot be opened reads as off.
 */
class TodayGoalsPrefs(context: Context) {
    private val prefs = context.applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    fun on(): Boolean = runCatching { prefs.getBoolean(KEY, false) }.getOrDefault(false)

    fun save(on: Boolean) {
        runCatching { prefs.edit { putBoolean(KEY, on) } }
    }

    private companion object {
        const val PREFS = "jarvis_today_goals"
        const val KEY = "show_goals"
    }
}
