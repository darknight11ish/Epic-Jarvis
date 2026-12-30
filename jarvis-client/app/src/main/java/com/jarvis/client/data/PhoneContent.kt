package com.jarvis.client.data

import com.jarvis.client.offline.MyDay
import com.jarvis.client.offline.PhoneNotes
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.Json

/**
 * What the owner made on this phone, as the phone's backup carries it
 * (2026-12-30, the owner: "the phone's backup holds everything: settings plus
 * notes, reminders, calendar and lists made on the phone").
 *
 * A RESTORE ONLY ADDS. Settings are replaced by the backup's, but a note, a
 * reminder, a calendar entry or a list item on this phone is never removed or
 * rewritten: what the backup holds and the phone lacks is added, up to each
 * list's own limit, and what did not fit is counted and said.
 *
 * Pure: `PhoneContentTest` runs it on a plain JVM.
 */
data class PhoneContent(
    val notes: List<PhoneNotes.Note> = emptyList(),
    val myDay: MyDay.Data = MyDay.Data(),
    val places: List<PlaceReminder> = emptyList(),
) {
    val isEmpty: Boolean
        get() = notes.isEmpty() && myDay == MyDay.Data() && places.isEmpty()

    /** "3 notes, 2 reminders and 1 list item", or "" for nothing. */
    fun words(): String = countWords(
        notes.size,
        myDay.reminders.size + places.size,
        myDay.events.size,
        myDay.items.size,
    )

    /** The backup's sections, each as its own JSON text. Empty ones are left out. */
    fun sections(): Map<String, String> = buildMap {
        if (notes.isNotEmpty()) put(NOTES, JSON.encodeToString(NOTE_LIST, notes))
        if (myDay != MyDay.Data()) put(MY_DAY, MyDay.encode(myDay))
        if (places.isNotEmpty()) put(PLACES, JSON.encodeToString(PLACE_LIST, places))
    }

    /** What adding this to [here] leaves, and what was added and did not fit. */
    fun mergeInto(here: PhoneContent): Merged {
        var left = 0
        fun <T> add(mine: List<T>, theirs: List<T>, max: Int, key: (T) -> Any): List<T> {
            val have = mine.mapTo(HashSet(), key)
            val new = theirs.filter { have.add(key(it)) }
            val room = (max - mine.size).coerceAtLeast(0)
            left += (new.size - room).coerceAtLeast(0)
            return mine + new.take(room)
        }
        val all = PhoneContent(
            notes = add(here.notes, notes, PhoneNotes.MAX_NOTES) { it },
            myDay = MyDay.Data(
                reminders = add(here.myDay.reminders, myDay.reminders, MyDay.MAX_EACH) { it.id },
                events = add(here.myDay.events, myDay.events, MyDay.MAX_EACH) { it.id },
                items = add(here.myDay.items, myDay.items, MyDay.MAX_EACH) { it.id },
                // Only a phone with nothing at all in My day takes the backup's
                // briefing: one the owner turned off here stays off.
                briefing = if (here.myDay == MyDay.Data()) myDay.briefing else here.myDay.briefing,
            ),
            places = add(here.places, places, PlaceReminders.MAX) { it.id },
        )
        val added = countWords(
            all.notes.size - here.notes.size,
            all.myDay.reminders.size - here.myDay.reminders.size + all.places.size - here.places.size,
            all.myDay.events.size - here.myDay.events.size,
            all.myDay.items.size - here.myDay.items.size,
        )
        return Merged(all, added, left)
    }

    data class Merged(val content: PhoneContent, val added: String, val didNotFit: Int)

    companion object {
        const val NOTES = "notes"
        const val MY_DAY = "my_day"
        const val PLACES = "place_reminders"

        private val JSON = Json { ignoreUnknownKeys = true }
        private val NOTE_LIST = ListSerializer(PhoneNotes.Note.serializer())
        private val PLACE_LIST = ListSerializer(PlaceReminder.serializer())

        /**
         * Reads the sections of a backup, or null when one cannot be read or is
         * not one this build knows. Never "read as empty": a damaged section
         * must refuse the backup, not quietly restore nothing.
         */
        fun read(sections: Map<String, String>): PhoneContent? {
            if (sections.keys.any { it != NOTES && it != MY_DAY && it != PLACES }) return null
            return runCatching {
                PhoneContent(
                    notes = sections[NOTES]?.let { JSON.decodeFromString(NOTE_LIST, it) }.orEmpty(),
                    myDay = sections[MY_DAY]?.let { JSON.decodeFromString(MyDay.Data.serializer(), it) }
                        ?: MyDay.Data(),
                    places = sections[PLACES]?.let { JSON.decodeFromString(PLACE_LIST, it) }.orEmpty()
                        .filter { PlaceReminders.problem(it.what, it.place, it.lat, it.lon, it.radiusM) == null },
                )
            }.getOrNull()
        }

        private fun countWords(notes: Int, reminders: Int, events: Int, items: Int): String {
            fun part(n: Int, one: String, many: String) = if (n == 0) null else "$n ${if (n == 1) one else many}"
            val parts = listOfNotNull(
                part(notes, "note", "notes"),
                part(reminders, "reminder", "reminders"),
                part(events, "calendar entry", "calendar entries"),
                part(items, "list item", "list items"),
            )
            return when (parts.size) {
                0 -> ""
                1 -> parts[0]
                else -> parts.dropLast(1).joinToString(", ") + " and " + parts.last()
            }
        }
    }
}
