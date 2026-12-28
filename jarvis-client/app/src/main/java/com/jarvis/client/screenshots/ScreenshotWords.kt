package com.jarvis.client.screenshots

import java.time.LocalDate
import java.time.LocalTime
import java.time.format.DateTimeFormatter
import java.time.format.FormatStyle

/** Every sentence the phone's screenshot search shows or says. */
object ScreenshotWords {
    const val TITLE = "Screenshots on this phone"
    const val LEAD =
        "Atlas reads the words in your screenshots on this phone, so you can search and sort them. " +
            "Nothing is sent anywhere, and no cloud model ever sees them."
    const val ALLOW_ALL = "When Android asks about photos, choose Allow all. Atlas only reads your Screenshots folder."
    const val TURN_ON = "Turn on"
    const val ALLOW = "Allow photos"
    const val SOME_ONLY = "Only the photos you picked can be read."
    const val SEARCH = "Search the words in your screenshots"
    const val NONE_YET = "No screenshots read yet."
    const val NO_MATCH = "No screenshot matches."
    const val WHILE_CHARGING = "Read new ones while charging"
    const val READ_NOW = "Read new screenshots now"
    const val FORGET = "Forget all words"
    const val FORGET_ASK =
        "Delete every word, note and collection Atlas kept, and turn this off? Your pictures are not touched."
    const val TURN_OFF = "Turn off"
    const val OFF_ASK = "Stop reading new screenshots? What was read is kept."
    const val KEEP = "Keep"
    const val OPEN = "Open the picture"
    const val DELETE_PICTURE = "Delete the picture, keep the words"
    const val PICTURE_DELETED = "picture deleted"
    const val NEW_COLLECTION = "New collection"
    const val ADD = "Add to collection"
    const val NOTE = "A note about this screenshot"
    const val SAVE_NOTE = "Save note"
    const val NO_WORDS = "No words were read from this picture."
    const val CAN_BE_WRONG = "Read from the picture, so a letter or number can be wrong."
    const val CALENDAR_SYNC = "Your calendar app may sync it online."

    const val SHOWING_ALL = "Showing the screenshots on this phone."
    const val READING = "Reading your new screenshots on this phone."
    const val CONFIRM_FORGET = "Tap Forget all words on the Screenshots screen to confirm."
    const val OFF_NOW = "Screenshot reading on this phone is off. What was read is kept."
    const val NOT_ON = "Turn on Screenshots on this phone first."

    fun searching(query: String) = "Showing this phone's screenshots that match \"$query\"."
    fun count(n: Int) = if (n == 1) "1 screenshot" else "$n screenshots"
    fun reading(done: Int, total: Int) = "Reading $done of $total on this phone..."
    fun readDone(n: Int?) = when (n) {
        null -> "Your screenshots could not be read."
        0 -> "Up to date."
        1 -> "Read 1 new screenshot."
        else -> "Read $n new screenshots."
    }

    fun calendar(date: LocalDate, time: LocalTime?): String {
        val day = date.format(DateTimeFormatter.ofLocalizedDate(FormatStyle.MEDIUM))
        val at = time?.let { " at " + it.format(DateTimeFormatter.ofLocalizedTime(FormatStyle.SHORT)) } ?: ""
        return "Add to calendar: $day$at"
    }
}
