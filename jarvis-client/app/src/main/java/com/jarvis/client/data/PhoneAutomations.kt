package com.jarvis.client.data

import com.jarvis.client.offline.PhoneTools
import java.time.LocalTime
import kotlinx.serialization.Serializable
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.Json

/**
 * Automations said in words, kept and run on this phone only (2026-12-27):
 * "when I get to the gym, start a 45 minute timer".
 *
 * WHAT IT DOES. A sentence is read by fixed rules, with no model, into a draft.
 * Nothing runs until the owner approves the draft with a button on the phone
 * (never by chat or by voice). The place's spot is where the phone is when it
 * is approved, or a spot already saved for that name. Android's own proximity
 * alert then tells the phone when the owner gets there or leaves, with the PC
 * off and no Google service. Nothing about where the owner is leaves the phone.
 *
 * WHAT IT CAN DO: start a timer, save a note on this phone, or show a
 * reminder. A reminder is not kept here: approving one saves an ordinary place
 * reminder ([PlaceReminders]), so there are not two lists of the same thing.
 * The automations screen and chat show those beside the automations, because
 * the Reminders screen needs a PC and these must work without one.
 * It cannot send, call, open a website or change anything on the PC.
 *
 * Pure Kotlin, so `PhoneAutomationsTest` holds it on a plain JVM.
 */
@Serializable
data class PhoneAutomation(
    val id: String,
    /** The place as the owner said it: "the gym", "home". */
    val place: String,
    val onArrive: Boolean,
    val everyTime: Boolean,
    val kind: Kind,
    /** The note's words, the reminder's words, or a timer's label (may be empty). */
    val text: String = "",
    /** A timer's length; 0 for the others. */
    val seconds: Int = 0,
    /** False until the owner's tap: a draft never runs. */
    val approved: Boolean = false,
    val lat: Double = 0.0,
    val lon: Double = 0.0,
    val radiusM: Int = PlaceReminders.DEFAULT_RADIUS,
    /** Whether the phone was last seen inside the place, so staying put never runs it twice. */
    val inside: Boolean = false,
) {
    enum class Kind { TIMER, NOTE, REMIND }
}

object PhoneAutomations {
    const val MAX = 20
    const val MAX_PLACE = 60
    const val MAX_TEXT = 200
    /** A place name is a few words; anything longer is a sentence that was misread. */
    private const val MAX_PLACE_WORDS = 6

    private val json = Json { ignoreUnknownKeys = true }
    private val listSerializer = ListSerializer(PhoneAutomation.serializer())

    fun encode(list: List<PhoneAutomation>): String = json.encodeToString(listSerializer, list)

    /** A saved list that cannot be read, or rows that make no sense, read as nothing. */
    fun decode(raw: String?): List<PhoneAutomation> {
        if (raw.isNullOrBlank()) return emptyList()
        val list = runCatching { json.decodeFromString(listSerializer, raw) }.getOrNull() ?: return emptyList()
        return list.filter { sensible(it) }.take(MAX)
    }

    private fun sensible(a: PhoneAutomation): Boolean =
        a.place.isNotBlank() && a.place.length <= MAX_PLACE && a.text.length <= MAX_TEXT &&
            a.lat in -90.0..90.0 && a.lon in -180.0..180.0 && a.radiusM in PlaceReminders.RADII &&
            when (a.kind) {
                PhoneAutomation.Kind.TIMER -> a.seconds in 1..PhoneTools.MAX_TIMER_SECONDS
                PhoneAutomation.Kind.NOTE, PhoneAutomation.Kind.REMIND -> a.text.isNotBlank()
            }

    // ---- Reading the sentence ------------------------------------------------

    /** What one sentence asks for. */
    sealed interface Parsed {
        data class Draft(val automation: PhoneAutomation) : Parsed

        /** It asked for one, but not one the phone can keep. [why] is said instead. */
        data class Refuse(val why: String) : Parsed
    }

    private const val LEAD = "(every time|each time|whenever|the next time|next time|when|as soon as) i "
    private const val MOVE = "(get back to|get to|arrive back at|arrive at|reach|leave|" +
        // "get home", "come home", "arrive back home": only home goes without "to".
        "get(?: back)?(?= home\\b)|arrive(?: back)?(?= home\\b)|come(?: back)?(?= home\\b)) "
    private val TRIGGER_FIRST = Regex("^$LEAD$MOVE(.+)$", RegexOption.IGNORE_CASE)
    private val TRIGGER_LAST = Regex("^(.+?) $LEAD$MOVE(.+)$", RegexOption.IGNORE_CASE)
    /** "remind me when I get to the shop to buy milk": the place is in the middle. */
    private val REMIND_MIDDLE =
        Regex("^(?:remind me|tell me) $LEAD$MOVE(.+?) to (.+)$", RegexOption.IGNORE_CASE)
    private val REMIND = Regex("^(?:remind me|tell me)(?: to| that)? (.+)$", RegexOption.IGNORE_CASE)

    private data class Do(val kind: PhoneAutomation.Kind, val text: String, val seconds: Int)

    /**
     * The draft [text] asks for, or null when it is not one of these sentences
     * (then it goes to the PC or the phone's model as any question does).
     * [newId] names the draft.
     */
    fun parse(text: String?, newId: () -> String): Parsed? {
        val said = PhoneTools.clean(text)
        if (said.isEmpty()) return null
        TRIGGER_FIRST.matchEntire(said)?.let { m ->
            val (lead, move, rest) = m.destructured
            // Try each place the place's name could end; the first split whose
            // remainder is something the phone can do wins.
            var i = 0
            while (true) {
                i = rest.indexOf(' ', i + 1)
                if (i < 0) return null
                val place = rest.substring(0, i).trim().trimEnd(',').removeSuffix(" then").trimEnd(',').trim()
                val action = rest.substring(i + 1).trim().removePrefix("then ").trim()
                if (!placeLike(place)) continue
                when (val todo = todo(action)) {
                    null -> continue
                    is String -> return Parsed.Refuse(todo)
                    is Do -> return draft(lead, move, place, todo, newId)
                }
            }
        }
        REMIND_MIDDLE.matchEntire(said)?.let { m ->
            val (lead, move, place, words) = m.destructured
            val name = place.trim().trimEnd(',')
            if (placeLike(name)) {
                return when (val todo = todo("remind me to ${words.trim()}")) {
                    is String -> Parsed.Refuse(todo)
                    is Do -> draft(lead, move, name, todo, newId)
                    else -> null
                }
            }
        }
        TRIGGER_LAST.matchEntire(said)?.let { m ->
            val (action, lead, move, place) = m.destructured
            val name = place.trim().trimEnd(',')
            if (!placeLike(name)) return null
            return when (val todo = todo(action.trim().trimEnd(','))) {
                is String -> Parsed.Refuse(todo)
                is Do -> draft(lead, move, name, todo, newId)
                else -> null
            }
        }
        return null
    }

    private fun placeLike(place: String): Boolean =
        place.isNotEmpty() && place.length <= MAX_PLACE && ',' !in place &&
            place.split(' ').size <= MAX_PLACE_WORDS

    /** A [Do], a refusal in words (a String), or null when it is not something this keeps. */
    private fun todo(action: String): Any? {
        REMIND.matchEntire(action)?.let { m ->
            val words = m.groupValues[1].trim()
            return if (words.length > MAX_TEXT) PhoneAutomationWords.TOO_LONG
            else Do(PhoneAutomation.Kind.REMIND, words, 0)
        }
        return when (val a = PhoneTools.parse(action, LocalTime.NOON)) {
            is PhoneTools.Action.Timer -> Do(PhoneAutomation.Kind.TIMER, a.label.orEmpty().take(MAX_TEXT), a.seconds)
            is PhoneTools.Action.Note ->
                if (a.text.length > MAX_TEXT) PhoneAutomationWords.TOO_LONG
                else Do(PhoneAutomation.Kind.NOTE, a.text, 0)
            is PhoneTools.Action.Refuse -> a.why
            else -> null
        }
    }

    private fun draft(lead: String, move: String, place: String, todo: Do, newId: () -> String): Parsed {
        val how = lead.lowercase()
        val everyTime = when {
            how.endsWith("next time") -> false
            how == "every time" || how == "each time" || how == "whenever" -> true
            // "When I get to the gym, start a timer" means each visit; "remind
            // me when I get there" means the once, as place reminders do.
            else -> todo.kind != PhoneAutomation.Kind.REMIND
        }
        return Parsed.Draft(
            PhoneAutomation(
                id = newId(),
                place = place,
                onArrive = !move.lowercase().startsWith("leave"),
                everyTime = everyTime,
                kind = todo.kind,
                text = todo.text,
                seconds = todo.seconds,
            ),
        )
    }

    // ---- Words about one -----------------------------------------------------

    /** "the gym", "my desk" and "gym" are the same place when looking one up. */
    fun placeKey(place: String): String {
        var s = place.lowercase().trim()
        for (lead in listOf("the ", "my ", "your ")) s = s.removePrefix(lead)
        return s
    }

    /** The place as Atlas says it back: the owner's "my desk" is "your desk". */
    fun spoken(place: String): String =
        if (place.startsWith("my ", ignoreCase = true)) "your " + place.substring(3) else place

    fun summary(a: PhoneAutomation): String {
        val whenWords = if (a.onArrive) "When you get to" else "When you leave"
        val what = when (a.kind) {
            PhoneAutomation.Kind.TIMER ->
                "start a timer for ${PhoneTools.durationWords(a.seconds)}" +
                    (if (a.text.isBlank()) "" else " (\"${a.text}\")")
            PhoneAutomation.Kind.NOTE -> "save the note \"${a.text}\""
            PhoneAutomation.Kind.REMIND -> "remind you: ${a.text}"
        }
        val how = if (a.everyTime) "Every time." else "Only once."
        return "$whenWords ${spoken(a.place)}, $what. $how"
    }

    /** Two that do the same thing in the same place. */
    private fun same(a: PhoneAutomation, b: PhoneAutomation): Boolean =
        placeKey(a.place) == placeKey(b.place) && a.onArrive == b.onArrive && a.kind == b.kind &&
            a.text.equals(b.text, ignoreCase = true) && a.seconds == b.seconds

    sealed interface Added {
        data class Yes(val list: List<PhoneAutomation>) : Added
        data class Already(val automation: PhoneAutomation) : Added
        object Full : Added
    }

    fun add(list: List<PhoneAutomation>, a: PhoneAutomation): Added {
        list.firstOrNull { same(it, a) }?.let { return Added.Already(it) }
        return if (list.size >= MAX) Added.Full else Added.Yes(list + a)
    }

    fun remove(list: List<PhoneAutomation>, id: String): List<PhoneAutomation> = list.filterNot { it.id == id }

    /**
     * A spot already saved for [place], by a place reminder or another
     * automation, as (lat, lon); or null when the owner has to stand there.
     */
    fun savedSpot(
        place: String,
        automations: List<PhoneAutomation>,
        reminders: List<PlaceReminder>,
    ): Pair<Double, Double>? {
        val key = placeKey(place)
        automations.firstOrNull { it.approved && placeKey(it.place) == key }?.let { return it.lat to it.lon }
        reminders.firstOrNull { placeKey(it.place) == key }?.let { return it.lat to it.lon }
        return null
    }

    /** The draft, approved at this spot. [standingThere]: the phone is inside it now. */
    fun approve(a: PhoneAutomation, lat: Double, lon: Double, standingThere: Boolean): PhoneAutomation =
        a.copy(approved = true, lat = lat, lon = lon, inside = standingThere)

    /**
     * [a] after the phone was found at (lat, lon), give or take [accuracyM]
     * metres. Android can miss a "leaving" (a restart, or location only while
     * the app is open); clearly outside means outside, so the next arrival runs.
     */
    fun seenAt(a: PhoneAutomation, lat: Double, lon: Double, accuracyM: Double): PhoneAutomation =
        if (a.inside && PlaceReminders.distanceM(a.lat, a.lon, lat, lon) > a.radiusM + accuracyM) {
            a.copy(inside = false)
        } else {
            a
        }

    /**
     * What Android's "entering" or "leaving" means for [a]: whether it runs
     * now, and [a] as it should be kept afterwards. Android may say "entering"
     * again after a restart or right after saving while standing there; that
     * does not run it twice.
     */
    fun crossed(a: PhoneAutomation, entering: Boolean): Pair<Boolean, PhoneAutomation> {
        val kept = a.copy(inside = entering)
        if (!a.approved) return false to kept
        val runs = if (entering) a.onArrive && !a.inside else !a.onArrive
        return runs to kept
    }
}

/** What the owner can say about the automations themselves. */
object PhoneAutomationCommand {
    sealed interface Ask {
        object Show : Ask
        object State : Ask
        data class Turn(val on: Boolean) : Ask
        data class Delete(val place: String) : Ask
    }

    private val SHOW = Regex(
        "^(?:(?:show|list|read)(?: me)?(?: my| the)?(?: phone)? automations" +
            "|what automations (?:do i have|are (?:there|on)))$",
        RegexOption.IGNORE_CASE,
    )
    private val TURN = Regex(
        "^(?:turn|switch) (?:(on|off)(?: my| the)?(?: phone)? automations" +
            "|(?:my |the )?(?:phone )?automations (on|off))$",
        RegexOption.IGNORE_CASE,
    )
    private val STATE = Regex("^are (?:my |the )?(?:phone )?automations (?:on|off)$", RegexOption.IGNORE_CASE)
    private val DELETE = Regex(
        "^(?:delete|remove|forget) (?:my |the )?(.+?) automations?$",
        RegexOption.IGNORE_CASE,
    )

    fun command(text: String?): Ask? {
        val said = PhoneTools.clean(text)
        if (said.isEmpty()) return null
        if (SHOW.matches(said)) return Ask.Show
        if (STATE.matches(said)) return Ask.State
        TURN.matchEntire(said)?.let { m ->
            val on = m.groupValues[1].ifEmpty { m.groupValues[2] }
            return Ask.Turn(on.equals("on", ignoreCase = true))
        }
        DELETE.matchEntire(said)?.let { return Ask.Delete(it.groupValues[1]) }
        return null
    }
}

/** The words, in one place so the screen, the chat and the tests agree. */
object PhoneAutomationWords {
    const val HEADING = "Automations"
    const val INTRO = "Say what should happen when you get to a place or leave it, like \"When I get " +
        "to the gym, start a 45 minute timer\". Nothing runs until you approve it here. It runs on " +
        "this phone, with no PC, and where you are never leaves this phone."
    const val SWITCH = "Run my automations"
    const val EMPTY = "No automations yet. Say one in the chat."
    const val WAITING = "Waiting for your approval"
    const val APPROVE_HERE = "Approve here (this is the place)"
    const val APPROVE_SAVED = "Approve, using my saved spot"
    const val DELETE = "Delete"
    const val APPROVED = "Approved. It is on."
    const val APPROVED_REMINDER = "Approved. It is kept below with your place reminders."
    const val REMINDERS_HEADING = "Your place reminders"
    const val FINDING = "Finding where you are…"
    const val INCOGNITO = "This is an Incognito chat, so the automation was not saved."
    const val TOO_LONG = "That is too long for an automation, so nothing was saved. Keep it shorter."
    const val FULL = "You have the most automations this phone keeps. Delete one first."
    const val NONE = "There are no automations on this phone."
    const val SAID_ON = "Automations are on."
    const val SAID_OFF = "Automations are off. None will run until you turn them on again. They are kept."
    const val NOTICE_LOCKED = "An automation ran"
    const val RUN_TITLE_TIMER = "Your timer is done"

    fun drafted(a: PhoneAutomation): String =
        "Here is the automation: ${PhoneAutomations.summary(a)}\n\n" +
            "It is not on yet. To approve it, open the More menu, then Local AI. Either tap " +
            "\"$APPROVE_HERE\" while you are there, or use a spot you already saved for that place. " +
            "It counts as there within about ${a.radiusM} metres."

    fun already(a: PhoneAutomation): String =
        "You already have that one" + (if (a.approved) "." else ", waiting for your approval.")

    fun stateLine(on: Boolean): String = if (on) SAID_ON else SAID_OFF

    fun listed(list: List<PhoneAutomation>, reminders: List<PlaceReminder>, on: Boolean): String {
        val lines = list.map {
            "- " + PhoneAutomations.summary(it) + if (it.approved) "" else " Waiting for your approval."
        } + reminders.map { "- " + PlaceReminders.summary(it) }
        if (lines.isEmpty()) return NONE
        val head = if (on || list.isEmpty()) "Your automations on this phone:"
        else "Your automations on this phone (switched off; place reminders still go off):"
        return head + "\n" + lines.joinToString("\n")
    }

    fun deleted(gone: List<PhoneAutomation>, reminders: List<PlaceReminder>, place: String): String {
        val count = gone.size + reminders.size
        return when {
            count == 0 -> "There is no automation for $place on this phone."
            count > 1 -> "Deleted $count automations for ${PhoneAutomations.spoken(place)}."
            gone.size == 1 -> "Deleted: ${PhoneAutomations.summary(gone[0])}"
            else -> "Deleted: ${PlaceReminders.summary(reminders[0])}"
        }
    }

    fun ranTitle(a: PhoneAutomation): String =
        (if (a.onArrive) "You're at " else "You left ") + PhoneAutomations.spoken(a.place)

    fun ranBody(a: PhoneAutomation): String = when (a.kind) {
        PhoneAutomation.Kind.TIMER -> "Started a timer for ${PhoneTools.durationWords(a.seconds)}."
        PhoneAutomation.Kind.NOTE -> "Saved the note: ${a.text}"
        PhoneAutomation.Kind.REMIND -> a.text
    }

    fun timerDone(seconds: Int, label: String): String =
        "Your timer for ${PhoneTools.durationWords(seconds)} is done." + (if (label.isBlank()) "" else " ($label)")
}
