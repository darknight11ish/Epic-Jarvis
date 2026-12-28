package com.jarvis.client.data

import android.content.Context
import androidx.core.content.edit
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.serialization.Serializable
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.Json

/** A timer an automation started, kept so a restart can set it again. */
@Serializable
data class AutomationTimer(val id: String, val atMs: Long, val seconds: Int, val label: String = "")

/**
 * The automations (2026-12-27; [PhoneAutomations]), kept on this phone only.
 * The app's backup is off, so the saved spots are not copied to any cloud. A
 * file that cannot be read reads as empty.
 */
class PhoneAutomationStore(context: Context) {
    private val prefs = context.applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    fun all(): List<PhoneAutomation> =
        PhoneAutomations.decode(runCatching { prefs.getString(LIST, null) }.getOrNull())

    fun save(list: List<PhoneAutomation>) {
        runCatching { prefs.edit { putString(LIST, PhoneAutomations.encode(list)) } }
        changed()
    }

    /** On unless the owner switched it off. Only approved automations run either way. */
    var enabled: Boolean
        get() = prefs.getBoolean(ON, true)
        set(value) {
            prefs.edit { putBoolean(ON, value) }
            changed()
        }

    fun timers(): List<AutomationTimer> {
        val raw = runCatching { prefs.getString(TIMERS, null) }.getOrNull() ?: return emptyList()
        return runCatching { JSON.decodeFromString(TIMER_LIST, raw) }.getOrDefault(emptyList())
    }

    fun saveTimers(list: List<AutomationTimer>) {
        runCatching { prefs.edit { putString(TIMERS, JSON.encodeToString(TIMER_LIST, list)) } }
    }

    companion object {
        private const val PREFS = "atlas_phone_automations"
        private const val LIST = "list"
        private const val ON = "on"
        private const val TIMERS = "timers"
        private val JSON = Json { ignoreUnknownKeys = true }
        private val TIMER_LIST = ListSerializer(AutomationTimer.serializer())

        private val _changes = MutableStateFlow(0)

        /** Ticks whenever the list or the switch changes, so a screen reads again. */
        val changes: StateFlow<Int> = _changes.asStateFlow()

        private fun changed() = _changes.update { it + 1 }
    }
}
