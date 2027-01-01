package com.jarvis.client.data

import android.content.Context
import androidx.core.content.edit

/**
 * The ids of text-to-many lists already approved, so one yes covers one list
 * once even if the PC's event arrives again. Random ids only: no name, number
 * or words are kept.
 */
class TextManyUsed(context: Context) {
    private val prefs =
        context.applicationContext.getSharedPreferences("text_many_used", Context.MODE_PRIVATE)

    fun used(id: String): Boolean = id in all()

    fun mark(id: String) {
        prefs.edit(commit = true) { putString(KEY, (all() + id).takeLast(KEEP).joinToString(",")) }
    }

    private fun all(): List<String> =
        prefs.getString(KEY, "").orEmpty().split(",").filter { it.isNotBlank() }

    private companion object {
        const val KEY = "ids"
        const val KEEP = 50
    }
}
