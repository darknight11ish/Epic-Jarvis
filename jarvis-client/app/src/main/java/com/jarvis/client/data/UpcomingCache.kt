package com.jarvis.client.data

import android.content.Context
import com.jarvis.client.net.Upcoming

/**
 * The phone's own copy of the last "Coming up" read (2026-11-30, PR-S2).
 *
 * ONE small JSON document in SharedPreferences - not Room, not a database:
 * the read is bounded to 40 rows, so the whole cache is a few kilobytes and
 * there is nothing to migrate. It is written only after a read that SUCCEEDED,
 * and read only when the PC cannot be reached, so a stale copy can never
 * overwrite a newer PC answer. The screen says when it last saw the PC
 * ([Upcoming.cachedSentence]).
 */
object UpcomingCache {
    private const val FILE = "jarvis-upcoming"
    private const val KEY = "upcoming"
    private const val NUDGED = "nudged"

    /** Write a read that succeeded, with the moment the phone saw it. */
    fun save(context: Context, doc: Upcoming.Doc, savedAtMillis: Long = System.currentTimeMillis()) {
        try {
            context.getSharedPreferences(FILE, Context.MODE_PRIVATE).edit()
                .putString(KEY, Upcoming.toCache(doc, savedAtMillis))
                .apply()
        } catch (e: Exception) {
            // A cache that cannot be written is a slow read later, never a crash
            // in the middle of the owner's list.
        }
    }

    /** Forgets the copy, when this phone is unpaired from that PC. */
    fun clear(context: Context) {
        context.getSharedPreferences(FILE, Context.MODE_PRIVATE).edit().clear().apply()
    }

    /** The occurrences the phone has already nudged about. */
    fun nudged(context: Context): Set<String> = try {
        context.getSharedPreferences(FILE, Context.MODE_PRIVATE)
            .getStringSet(NUDGED, null)?.toSet() ?: emptySet()
    } catch (e: Exception) {
        emptySet()
    }

    /** Remember what was just nudged, keeping only keys still in [doc]. */
    fun rememberNudged(context: Context, doc: Upcoming.Doc, keys: Collection<String>) {
        try {
            val live = doc.all.map(Upcoming::nudgeKey).toSet()
            val next = (nudged(context) + keys).filter { it in live }.toSet()
            context.getSharedPreferences(FILE, Context.MODE_PRIVATE).edit()
                .putStringSet(NUDGED, next)
                .apply()
        } catch (e: Exception) {
            // Worst case one repeated quiet nudge.
        }
    }

    /** The last copy, or null when there is none (or it is unreadable). */
    fun load(context: Context): Pair<Long, Upcoming.Doc>? {
        return try {
            val text = context.getSharedPreferences(FILE, Context.MODE_PRIVATE)
                .getString(KEY, null) ?: return null
            Upcoming.fromCache(text)
        } catch (e: Exception) {
            null
        }
    }
}
