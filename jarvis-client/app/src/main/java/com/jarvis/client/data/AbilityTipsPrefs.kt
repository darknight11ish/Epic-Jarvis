package com.jarvis.client.data

import android.content.Context
import androidx.core.content.edit
import com.jarvis.client.net.AbilityTips
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/**
 * Where the phone remembers gentle tips ([AbilityTips]): ids and a day, on THIS
 * phone only. No request, no card, never a word of a chat. Reads and writes are
 * guarded, so a preference file that cannot be opened leaves tips at their
 * fresh state and never crashes a screen.
 */
class AbilityTipsPrefs private constructor(context: Context) {

    private val prefs = context.applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    private val _state = MutableStateFlow(
        AbilityTips.parseState(runCatching { prefs.getString(KEY, null) }.getOrNull()),
    )
    val state: StateFlow<AbilityTips.State> = _state.asStateFlow()

    /** Applies one change and saves it. False when the phone could not keep it. */
    @Synchronized
    fun update(change: (AbilityTips.State) -> AbilityTips.State): Boolean {
        val next = change(_state.value)
        val saved = runCatching { prefs.edit { putString(KEY, AbilityTips.stateToJson(next)) } }.isSuccess
        if (saved) _state.value = next
        return saved
    }

    companion object {
        private const val PREFS = "jarvis_ability_tips"
        private const val KEY = "state"

        @Volatile private var instance: AbilityTipsPrefs? = null

        fun of(context: Context): AbilityTipsPrefs =
            instance ?: synchronized(this) {
                instance ?: AbilityTipsPrefs(context).also { instance = it }
            }
    }
}
