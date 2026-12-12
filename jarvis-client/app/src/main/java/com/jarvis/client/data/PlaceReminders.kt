package com.jarvis.client.data

import kotlinx.serialization.Serializable
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.Json
import kotlin.math.asin
import kotlin.math.cos
import kotlin.math.pow
import kotlin.math.sin
import kotlin.math.sqrt

/**
 * One place reminder (2026-12-12): "remind me to buy milk when I get to the
 * shop". Saved on this phone only, with the spot the owner was standing on when
 * they saved it.
 */
@Serializable
data class PlaceReminder(
    val id: String,
    val what: String,
    val place: String,
    val lat: Double,
    val lon: Double,
    val radiusM: Int,
    /** True: when the owner gets there. False: when they leave. */
    val onArrive: Boolean,
    /** False: it goes off once and is then removed. True: every time. */
    val repeat: Boolean = false,
)

/**
 * Place reminders, the fourth gap on the owner's "add everything" list
 * (2026-12-12). The phone alone decides when a place is reached or left -
 * Android's own proximity alert, which needs no Google service, so it works on
 * GrapheneOS - and the reminder is a notification on this phone. Nothing about
 * where the owner is or was goes to the PC or anywhere else: not a spot, not a
 * "they arrived" ping. The desktop app has no such plate, on purpose: a PC does
 * not move (docs/ARCHITECTURE.md section 8).
 *
 * Pure Kotlin, so `PlaceRemindersTest` holds the rules on a plain JVM.
 */
object PlaceReminders {
    const val HEADING = "Place reminders"
    const val INTRO = "A reminder for when you get to a place, or leave it. Stand at the place, " +
        "then save. Your phone alone notices when you get there; where you are never leaves this phone."
    const val WHAT_LABEL = "Remind me to…"
    const val PLACE_LABEL = "Name of the place"
    const val PLACE_HINT = "For example: the grocery store"
    const val ARRIVE = "When I get there"
    const val LEAVE = "When I leave"
    const val REPEAT = "Every time, not just once"
    const val SAVE = "Save, using where I am now"
    const val FINDING = "Finding where you are…"
    const val NO_SPOT = "I could not tell where you are. Check that Location is on in the phone's " +
        "quick settings, then try again."
    const val NEEDS_LOCATION = "Place reminders need the phone's location. Nothing was saved."
    const val BACKGROUND_NOTE = "Right now your phone only notices places while Atlas is open. To be " +
        "reminded at any time, choose \"Allow all the time\" for Atlas's location."
    const val ALLOW_ALWAYS = "Allow all the time"
    const val EMPTY = "No place reminders yet."
    const val DELETE = "Delete"
    const val NOTICE_LOCKED = "A place reminder"
    const val SAVED = "Saved. Your phone will remind you."
    const val ONCE_NOTE = "A one-time reminder is removed after it goes off."
    const val FULL = "You have the most place reminders this phone keeps. Delete one first."

    /** How close counts as "there", in metres. The middle one is the default. */
    val RADII = listOf(100, 250, 500)
    const val DEFAULT_RADIUS = 250
    const val MAX = 20
    const val MAX_WHAT = 200
    const val MAX_PLACE = 60

    private val json = Json { ignoreUnknownKeys = true }
    private val listSerializer = ListSerializer(PlaceReminder.serializer())

    fun radiusLabel(m: Int): String = "$m m"

    fun encode(list: List<PlaceReminder>): String = json.encodeToString(listSerializer, list)

    /** A saved list that cannot be read, or rows that make no sense, read as nothing. */
    fun decode(raw: String?): List<PlaceReminder> {
        if (raw.isNullOrBlank()) return emptyList()
        val list = runCatching { json.decodeFromString(listSerializer, raw) }.getOrNull() ?: return emptyList()
        return list.filter { problem(it.what, it.place, it.lat, it.lon, it.radiusM) == null }.take(MAX)
    }

    /** Why these cannot be saved, in plain words, or null when they can. */
    fun problem(what: String, place: String, lat: Double, lon: Double, radiusM: Int): String? = when {
        what.isBlank() -> "Say what to remind you of."
        what.length > MAX_WHAT -> "That reminder is too long. Keep it under $MAX_WHAT letters."
        place.isBlank() -> "Give the place a name, so the reminder can say where you are."
        place.length > MAX_PLACE -> "That place name is too long. Keep it under $MAX_PLACE letters."
        lat.isNaN() || lon.isNaN() || lat !in -90.0..90.0 || lon !in -180.0..180.0 ->
            "That spot is not a real place on the map."
        radiusM !in RADII -> "Pick one of the distances shown."
        else -> null
    }

    /** Distance between two spots, in metres (the haversine formula). */
    fun distanceM(lat1: Double, lon1: Double, lat2: Double, lon2: Double): Double {
        val r = 6_371_000.0
        val p1 = Math.toRadians(lat1)
        val p2 = Math.toRadians(lat2)
        val dp = Math.toRadians(lat2 - lat1)
        val dl = Math.toRadians(lon2 - lon1)
        val a = sin(dp / 2).pow(2) + cos(p1) * cos(p2) * sin(dl / 2).pow(2)
        return 2 * r * asin(sqrt(a.coerceIn(0.0, 1.0)))
    }

    /** Whether Android's "entering" or "leaving" signal is the one this reminder waits for. */
    fun goesOff(r: PlaceReminder, entering: Boolean): Boolean = entering == r.onArrive

    fun title(r: PlaceReminder): String = if (r.onArrive) "You're at ${r.place}" else "You left ${r.place}"

    fun summary(r: PlaceReminder): String {
        val whenWords = if (r.onArrive) "When you get to" else "When you leave"
        val how = if (r.repeat) "every time" else "once"
        return "$whenWords ${r.place} (${radiusLabel(r.radiusM)}, $how): ${r.what}"
    }

    /** The list with [r] added, or null when the phone already keeps [MAX]. */
    fun add(list: List<PlaceReminder>, r: PlaceReminder): List<PlaceReminder>? =
        if (list.size >= MAX) null else list + r

    fun remove(list: List<PlaceReminder>, id: String): List<PlaceReminder> = list.filterNot { it.id == id }

    /** What a crossing leaves behind: a one-time reminder is gone once it went off. */
    fun afterGoingOff(list: List<PlaceReminder>, r: PlaceReminder): List<PlaceReminder> =
        if (r.repeat) list else remove(list, r.id)
}
