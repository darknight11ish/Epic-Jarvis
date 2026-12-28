package com.jarvis.client.phonemodel

import android.content.Context
import com.jarvis.client.localai.LocalAiSettings
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/**
 * Which model on this phone does which job ([Purpose]), by file name. Null
 * means "Atlas picks": the smallest that fits for a quick answer, the biggest
 * otherwise. Kept in the same private file as the Local AI switch; it is never
 * sent anywhere.
 */
class PhoneModelChoices(context: Context) {

    private val prefs = context.applicationContext
        .getSharedPreferences(LocalAiSettings.PREFS, Context.MODE_PRIVATE)

    fun get(purpose: Purpose): String? = prefs.getString(key(purpose), null)

    fun set(purpose: Purpose, fileName: String?) {
        prefs.edit().apply {
            if (fileName == null) remove(key(purpose)) else putString(key(purpose), fileName)
        }.apply()
        writes.value = writes.value + 1
    }

    private fun key(purpose: Purpose) = "model_for_" + purpose.name.lowercase()

    companion object {
        private val writes = MutableStateFlow(0L)

        /** Climbs on every write, so a screen redraws when a choice changes in chat. */
        val changes: StateFlow<Long> = writes.asStateFlow()
    }
}
