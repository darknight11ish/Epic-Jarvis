package com.jarvis.client.data

import android.content.Context
import android.content.SharedPreferences
import androidx.core.content.edit
import com.jarvis.client.ui.LiveLook
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow

/**
 * How the Live screen is laid out on this phone ([LiveLook]), kept on this
 * phone (2026-12-14, the owner's "2A").
 *
 * Its own small preferences file, for the same reason as [NavTabsStore]: the
 * desktop has no Live screen to lay out (its Live is the small badge), so this
 * is a phone-only choice, and `jarvis_appearance` is shared with the desktop
 * and changed by other work. The file IS a setting, so a settings backup
 * carries it ([SettingsBackup.FILES]).
 *
 * One flow for the whole app: a change in Settings redraws Live at once, and
 * the listener follows the file itself, so a settings restore shows without
 * the app being reopened. Every read and write is guarded: a file that cannot
 * be opened leaves the default layout and never crashes Live.
 */
object LiveLookStore {

    const val PREFS = "jarvis_live_look"
    private const val KEY = "look"

    private val state = MutableStateFlow(LiveLook.DEFAULT)
    val look: StateFlow<LiveLook> = state

    @Volatile private var prefs: SharedPreferences? = null

    // Held here so it is not garbage collected: SharedPreferences keeps its
    // listeners weakly.
    private val listener = SharedPreferences.OnSharedPreferenceChangeListener { p, key ->
        if (key == null || key == KEY) state.value = read(p)
    }

    private fun read(p: SharedPreferences): LiveLook =
        runCatching { LiveLook.parse(p.getString(KEY, null)) }.getOrDefault(LiveLook.DEFAULT)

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

    fun save(context: Context, look: LiveLook) {
        load(context)
        state.value = look
        runCatching { prefs?.edit { putString(KEY, look.key) } }
    }
}
