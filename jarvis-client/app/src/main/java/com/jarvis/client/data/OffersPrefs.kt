package com.jarvis.client.data

import android.content.Context
import androidx.core.content.edit
import com.jarvis.client.net.Offers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/**
 * What THIS phone remembers about [Offers]: whether they show here (the old
 * "Gentle tips" switch, so a phone where tips were off stays quiet), and which
 * of the small visual extras the owner has set themselves. No request, no card,
 * never a word of a chat. Guarded, so a preference file that cannot be opened
 * never crashes a screen.
 */
class OffersPrefs private constructor(context: Context) {

    private val prefs = context.applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    private val _shown = MutableStateFlow(
        Offers.shownHere(runCatching { prefs.getString(KEY, null) }.getOrNull()),
    )
    val shown: StateFlow<Boolean> = _shown.asStateFlow()

    /** False when the phone could not keep it. */
    fun setShown(on: Boolean): Boolean {
        val saved = runCatching { prefs.edit { putString(KEY, Offers.hereJson(on)) } }.isSuccess
        if (saved) _shown.value = on
        return saved
    }

    /** The extras the owner has turned on or off here themselves. */
    fun chosen(): Set<String> = runCatching { prefs.getStringSet(CHOSEN, null)?.toSet() }.getOrNull().orEmpty()

    fun addChosen(ids: Set<String>) {
        if (ids.isEmpty()) return
        runCatching { prefs.edit { putStringSet(CHOSEN, chosen() + ids) } }
    }

    companion object {
        private const val PREFS = "jarvis_ability_tips"
        private const val KEY = "state"
        private const val CHOSEN = "chosen_extras"

        @Volatile private var instance: OffersPrefs? = null

        fun of(context: Context): OffersPrefs =
            instance ?: synchronized(this) {
                instance ?: OffersPrefs(context).also { instance = it }
            }
    }
}
