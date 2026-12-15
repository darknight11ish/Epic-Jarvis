package com.jarvis.client.data

import android.content.Context
import android.content.SharedPreferences
import androidx.core.content.edit
import com.jarvis.client.ui.NavTabs
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow

/**
 * Home's tabs row as the owner set it (see [NavTabs]), kept on this phone.
 *
 * Its own small preferences file rather than a key in `jarvis_appearance`:
 * that store's Look is shared with the desktop and is being changed by other
 * work, and which buttons a phone's Home row carries is a phone-only choice.
 * The file IS a setting, so a settings backup carries it
 * ([SettingsBackup.FILES]).
 *
 * One flow for the whole app, so a change in Appearance redraws Home at once.
 * The flow also follows the file itself: a settings restore rewrites it, and
 * the listener picks that up without the app being reopened.
 *
 * Every read and write is guarded: a file that cannot be opened leaves the
 * row as it always was and never crashes Home.
 */
object NavTabsStore {

    const val PREFS = "jarvis_nav_tabs"
    private const val KEY = "tabs"

    private val state = MutableStateFlow(NavTabs.DEFAULT)
    val tabs: StateFlow<List<String>> = state

    @Volatile private var prefs: SharedPreferences? = null

    // Held here so it is not garbage collected: SharedPreferences keeps its
    // listeners weakly.
    private val listener = SharedPreferences.OnSharedPreferenceChangeListener { p, key ->
        if (key == null || key == KEY) state.value = read(p)
    }

    private fun read(p: SharedPreferences): List<String> =
        runCatching { NavTabs.parse(p.getString(KEY, null)) }.getOrDefault(NavTabs.DEFAULT)

    /** Opens the file once and starts following it. Safe to call from every screen. */
    fun load(context: Context) {
        if (prefs != null) return
        synchronized(this) {
            if (prefs != null) return
            val p = runCatching {
                context.applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            }.getOrNull() ?: return
            prefs = p
            state.value = read(p)
            runCatching { p.registerOnSharedPreferenceChangeListener(listener) }
        }
    }

    fun save(context: Context, tabs: List<String>) {
        load(context)
        val clean = NavTabs.clean(tabs)
        state.value = clean
        runCatching { prefs?.edit { putString(KEY, NavTabs.encode(clean)) } }
    }
}
