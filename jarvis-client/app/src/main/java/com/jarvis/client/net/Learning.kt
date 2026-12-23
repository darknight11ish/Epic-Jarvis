package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.longOrNull
import kotlinx.serialization.json.put

/*
 * The phone's half of the 2026-09-23 learning work - the pure rules only,
 * kept apart from Compose and OkHttp so the JVM unit tests can reach them.
 *
 *  - "That was right / that was wrong" on an answer (`feedback.patch`,
 *    items 1 and 8 of docs/LEARNING-RESEARCH-2026-09-23.md).
 *  - What a memory review card says and which answers it offers
 *    (`memory-intake.patch` items 2, 5 and 9, and feedback's
 *    "stop using this fact?" card).
 *
 * backend/README.md and docs/JARVIS-API.md are the contract. Every field
 * name below was read from `backend/jarvis_feedback.py`,
 * `backend/feedback.patch`, `backend/memory-intake.patch` and
 * `backend/jarvis_intake.py`, not guessed.
 */

/** The owner's mark on ONE answer. `wire` is exactly what the backend accepts. */
enum class AnswerMark(val wire: String) {
    RIGHT("right"),
    WRONG("wrong"),

    /** No mark, or a mark taken back. The backend supports sending this. */
    NONE("none"),
}

/**
 * What the answer's mark buttons show. Null on Home means "no buttons at
 * all": the answer carried no `turn_id` (an older backend, or recording
 * failed), so there is nothing the desktop could file a mark against.
 */
data class AnswerFeedback(
    /** The answer these buttons belong to. The tap sends THIS id, not whatever is newest. */
    val turnId: String,
    val mark: AnswerMark = AnswerMark.NONE,
    /** A mark is on its way to the desktop. Both buttons wait for it. */
    val busy: Boolean = false,
    /**
     * The desktop said it cannot take marks for this answer (the feedback
     * module is missing, or it does not know this answer). The buttons are
     * replaced by one quiet line rather than an error.
     */
    val unavailable: Boolean = false,
)

/** The runtime's record of the mark on one answer, keyed by that answer's id. */
data class AnswerMarkState(
    val turnId: String,
    val mark: AnswerMark = AnswerMark.NONE,
    val busy: Boolean = false,
    val unavailable: Boolean = false,
)

object Feedback {
    /** The response header an answer's id rides out in (`feedback.patch`). */
    const val ROUTE_HEADER = "X-Jarvis-Route"

    const val MARK_PATH = "/api/feedback/mark"

    /** `uuid.uuid4().hex` - the backend refuses anything else (`jarvis_feedback._TURN`). */
    private val TURN_ID = Regex("^[0-9a-f]{32}$")

    fun isTurnId(s: String?): Boolean = s != null && TURN_ID.matches(s)

    /**
     * The answer's `turn_id` from its `X-Jarvis-Route` header, or null.
     *
     * The header is a JSON object (`degrade-filter.patch` builds it with
     * `json.dumps`). Null for a missing header, one that is not an object, a
     * missing or non-string `turn_id`, or one that is not exactly 32
     * lowercase hex characters - the backend would refuse to mark it, so a
     * button for it would only ever fail.
     */
    fun turnIdFromRouteHeader(header: String?): String? {
        if (header.isNullOrBlank()) return null
        val obj = runCatching { JarvisJson.parseToJsonElement(header.trim()) as? JsonObject }
            .getOrNull() ?: return null
        val prim = obj["turn_id"] as? JsonPrimitive ?: return null
        if (prim is JsonNull || !prim.isString) return null
        return prim.content.takeIf { isTurnId(it) }
    }

    /**
     * The body for `POST /api/feedback/mark`: one id, one mark. There is no
     * list form on purpose - the backend refuses one, and a "mark all" would
     * move every counter at once on one tap. Null for an id the backend
     * would refuse anyway, so nothing is sent.
     *
     * RIGHT/WRONG v2 (Wave 10, 2026-11-08). A "wrong" mark can also carry the
     * owner's reason and their own correction words (the Lead's fixed
     * contract, `net/Feedback.kt`): `reason` is one of
     * `wrong_fact|outdated|misunderstood|too_long|too_sensitive`, or "" when
     * the owner picked none, and `correction` is one line of at most
     * [WrongFeedback.MAX_CORRECTION] characters. **With no reason and no
     * correction the body is the OLD body, byte for byte** - an owner who
     * just taps "Just mark it wrong", and every existing caller, sends
     * exactly what it always sent. The new fields are built with
     * `buildJsonObject`, so the correction's own quotes and backslashes can
     * never break out of their string.
     */
    fun markBody(
        turnId: String,
        mark: AnswerMark,
        reason: FeedbackReason? = null,
        correction: String = "",
    ): String? {
        if (!isTurnId(turnId)) return null
        // One line, at the cap, with no stray ends: a correction of spaces
        // only is "nothing said", so it must not grow the old body the PC's
        // old shape does not know.
        val words = WrongFeedback.cap(correction).trim()
        if (reason == null && words.isEmpty()) {
            return """{"turn_id":"$turnId","mark":"${mark.wire}"}"""
        }
        return buildJsonObject {
            put("turn_id", turnId)
            put("mark", mark.wire)
            put("reason", reason?.wire ?: "")
            put("correction", words)
        }.toString()
    }

    /**
     * The PC's receipt for one mark, read off the route's answer tolerantly.
     *
     * The response keeps `ok` and adds `said` (a string - the PC's own
     * sentence, shown to the owner word for word) and `card_raised` (a bool -
     * ONE card is waiting on the PC; the phone never answers it). A missing
     * or non-string `said` is "" (an older PC) and a missing or non-boolean
     * `card_raised` is false: nothing here invents a claim.
     */
    fun receipt(body: JsonObject?): MarkReceipt {
        if (body == null) return MarkReceipt()
        val said = (body["said"] as? JsonPrimitive)
            ?.takeIf { it.isString }
            ?.content
            ?.trim()
            .orEmpty()
        val raised = (body["card_raised"] as? JsonPrimitive)
            ?.takeIf { !it.isString }
            ?.booleanOrNull == true
        return MarkReceipt(said, raised)
    }

    /**
     * `GET /api/feedback/mark?turn_id=` (Wave 10 contract v2, Q2.1): the PC's
     * saved mark plus its reason and correction. Null for an id the PC would
     * refuse, so nothing is sent.
     */
    fun markStatePath(turnId: String): String? =
        if (!isTurnId(turnId)) null else "$MARK_PATH?turn_id=$turnId"

    /**
     * The GET's answer, read tolerantly: the mark and the saved why, with no
     * field invented. A missing/garbled mark is [AnswerMark.NONE]; an
     * unknown reason word is null (never a guessed chip) and a missing
     * correction is "". Only a body with no usable `turn_id` returns null -
     * the caller asked about a real answer, so it uses its own id then.
     */
    fun markState(body: JsonObject?): AnswerMarkDetails? {
        if (body == null) return null
        val turnId = (body["turn_id"] as? JsonPrimitive)
            ?.takeIf { it.isString }
            ?.content
            ?.takeIf { isTurnId(it) }
            ?: return null
        val mark = AnswerMark.values().firstOrNull { candidate ->
            candidate.wire == (body["mark"] as? JsonPrimitive)?.takeIf { it.isString }?.content
        } ?: AnswerMark.NONE
        val reason = FeedbackReason.values().firstOrNull { candidate ->
            candidate.wire == (body["reason"] as? JsonPrimitive)?.takeIf { it.isString }?.content
        }
        val correction = (body["correction"] as? JsonPrimitive)
            ?.takeIf { it.isString }
            ?.content
            ?.takeIf { it.isNotBlank() }
            ?: ""
        return AnswerMarkDetails(turnId, mark, reason, correction)
    }

    /**
     * What a tap sends. Tapping the mark already chosen takes it back
     * ("none"); tapping the other one replaces it. One mark per answer,
     * always changeable.
     */
    fun nextMark(current: AnswerMark, tapped: AnswerMark): AnswerMark =
        if (tapped == AnswerMark.NONE || tapped == current) AnswerMark.NONE else tapped

    /**
     * What Home shows for the answer whose id is [turnId], given the
     * runtime's [state]. Null - no buttons - when the answer has no id. A
     * state recorded for a DIFFERENT answer is ignored, so an old mark is
     * never shown beside a new answer.
     */
    fun viewFor(turnId: String?, state: AnswerMarkState?): AnswerFeedback? {
        if (turnId == null || !isTurnId(turnId)) return null
        val mine = state?.takeIf { it.turnId == turnId } ?: return AnswerFeedback(turnId)
        return AnswerFeedback(turnId, mark = mine.mark, busy = mine.busy, unavailable = mine.unavailable)
    }
}

/** Which of the three kinds of review card a row is. */
enum class MemoryCardKind {
    /** Something new to remember. Keep or Discard. */
    NEW_FACT,

    /** "Are these the same?" about two names. No fact changes either way. */
    MERGE,

    /** A new fact that would replace (retire) an old one. */
    CORRECTION,

    /**
     * "Stop using this fact?" - raised by `jarvis_feedback` when a fact keeps
     * turning up in answers marked wrong. ACCEPTING it retires the fact;
     * discarding it keeps the fact. So its buttons must never read Keep /
     * Discard, which would say the opposite of what they do.
     */
    RETIRE,
}

/** One memory review card, worked out from one `/api/memory/pending` row. */
data class MemoryCardView(
    /** The PROPOSAL id. Null: the card can be shown but not answered. */
    val id: Long?,
    val kind: MemoryCardKind,
    /** The fact the card is about: the new fact, or, on a RETIRE card, the fact in question. */
    val fact: String,
    /** CORRECTION: the old fact that Keep would retire. */
    val replaces: String?,
    /** RETIRE: the backend's own sentence on why it is asking. */
    val reason: String?,
    /** The label on the button that sends `accept: true`. */
    val acceptLabel: String,
    /** The label on the button that sends `accept: false`. */
    val discardLabel: String,
    /** One plain line under the buttons about what they do, or null. */
    val explainer: String?,
    /** Offer the third answer, "Both are true" (`POST /api/memory/keep_both`). */
    val bothAreTrue: Boolean,
    /** Planted-instruction warnings, one plain sentence each. Empty: none. */
    val warnings: List<String>,
    /**
     * False when the backend said it could NOT run the planted-instruction
     * check - not the same as "clean". Null when the backend does not report
     * it at all (a backend without memory-intake), which says nothing.
     */
    val checked: Boolean?,
    /** The owner's own words from a "Remember:" message. */
    val ownWords: Boolean,
    /** Where it came from, for the small "from ..." line, or null to show none. */
    val sourceLine: String?,
    /**
     * Why automatic learning did not save this without asking
     * (docs/JARVIS-API.md section 19): the row's `auto_reason`, as one quiet
     * line - "Not saved automatically: from pasted text". Null when the PC
     * said nothing (absent or "").
     */
    val autoReasonLine: String? = null,
    /**
     * The PC's "it sounds older than what Jarvis knows" warning (memory idea
     * 4), which it adds to `auto_reason`: on a line of its own, with plain
     * dates ("1 January 2026") - the memory review's I9. Null when there is
     * none. [MemoryWords.cardLines], the desktop's words.
     */
    val olderNewsLine: String? = null,
)

object MemoryCards {
    /** `jarvis_extract.RETIRE_SOURCE`. */
    const val RETIRE_SOURCE = "feedback_retire"

    /**
     * `jarvis_feedback.CARD_ACTION_CORRECTION`. A wrong_fact / outdated mark
     * that carried the owner's own correction words queues this ORDINARY
     * proposal: `text` is the correction, `replaces_id`/`replaces_text` the
     * fact it updates. Accepting it UPDATES that fact; discarding it leaves
     * the fact exactly as it is. (Wave 10 Q2.2.)
     */
    const val CORRECTION_SOURCE = "feedback_correction"

    /** `jarvis_extract.MERGE_SOURCE`: "are these the same?" (the desktop's words). */
    const val MERGE_SOURCE = "entity_merge"
    const val MERGE_ACCEPT = "Yes, the same"
    const val MERGE_DISCARD = "No, keep them apart"
    const val MERGE_EXPLAINER =
        "Saying yes joins them. No fact is changed, added or forgotten either way."

    /** `source` of a card queued from a "Remember:" message. */
    const val REMEMBER_SOURCE = "remember"

    /**
     * The review queue, asking for "stop using this fact?" cards too.
     *
     * The backend hides those cards from any client that does not ask with
     * `retire_cards=1` (exactly "1"), so an app still labelling every card
     * Keep / Discard can never retire a fact with a button that says Keep.
     * This app labels them for what they do - see [from] - so it asks.
     *
     * `sleep_offer=1` asks for the daily overnight-tidy card, which this app
     * shows (BrainScreen's SleepOfferCard). The desktop hands that card out
     * once a day, to the first read that asks for it; the desktop's HUD page
     * never asks, so it no longer uses the day's card up before the phone or
     * the Brain window can show it.
     */
    const val PENDING_PATH = "/api/memory/pending?retire_cards=1&sleep_offer=1&merge_cards=1"

    const val KEEP_BOTH_PATH = "/api/memory/keep_both"

    /** The heading on a RETIRE card, and the start of the backend's own reason text. */
    const val RETIRE_QUESTION = "Stop using this fact?"

    // THE FOUR LABELS THE OWNER RULED FOR WAVE 10 (Q2.2). These are the ONE
    // source of truth: the screen draws `MemoryCardView.acceptLabel` /
    // `discardLabel`, which come from these constants and nowhere else.
    const val FEEDBACK_RETIRE_ACCEPT = "Forget that fact"
    const val FEEDBACK_RETIRE_DISCARD = "Keep using it"
    const val FEEDBACK_CORRECTION_ACCEPT = "Update the fact"
    const val FEEDBACK_CORRECTION_DISCARD = "Keep it as it is"
    const val RETIRE_EXPLAINER =
        "Stopping it does not delete it. The fact stays in the history - Atlas just stops using it."
    const val BOTH_ARE_TRUE = "Both are true"
    const val CORRECTION_EXPLAINER =
        "Keep swaps the old fact for this one. The old one stays in the history."
    /** On a card from the owner's own correction words: accept UPDATES the fact. */
    const val FEEDBACK_CORRECTION_EXPLAINER =
        "Update replaces the remembered fact with your words. Keep it as it is leaves " +
            "the fact untouched. The old one stays in the history either way."
    const val CORRECTION_EXPLAINER_BOTH =
        "Keep swaps the old fact for this one. Both are true keeps both."
    const val PLANTED_HEADLINE =
        "Careful: this may be an instruction someone slipped in, not a fact about you."
    const val PLANTED_ADVICE = "If you did not say this, discard it."
    const val NOT_CHECKED =
        "Jarvis could not check this card for slipped-in instructions."

    /** `{"id": <proposal id>}` - one id, one decision, like /api/memory/decide. */
    fun keepBothBody(id: Long): String = """{"id":$id}"""

    /**
     * How many waiting cards Brain draws before "Show all". A long queue used
     * to push everything below it far down the screen (the app audit of
     * 2026-11-30). Folding changes nothing about the cards: each is still
     * decided one at a time, and no button answers several.
     */
    const val SHOW_FIRST = 3

    fun <T> shown(cards: List<T>, all: Boolean): List<T> =
        if (all) cards else cards.take(SHOW_FIRST)

    /** The button under the cards, or null when they are all drawn anyway. */
    fun moreLabel(total: Int, all: Boolean): String? = when {
        total <= SHOW_FIRST -> null
        all -> "Show fewer"
        else -> "Show all $total waiting"
    }

    /** The start of the line under a card that automatic learning left for a yes. */
    const val AUTO_REASON_PREFIX = MemoryWords.REASON_PREFIX

    /**
     * `auto_reason` off a pending row, as the card's line, or null. The PC's
     * words are shown as they are, trimmed and without a trailing full stop
     * so the line reads as one phrase. Only a string counts. The PC's
     * older-news warning is not part of it: see [olderNewsLine].
     */
    fun autoReasonLine(row: JsonObject): String? = MemoryWords.cardLines(row).reason

    /** The older-news warning off a pending row, on its own line, or null. */
    fun olderNewsLine(row: JsonObject): String? = MemoryWords.cardLines(row).older

    fun from(row: JsonObject): MemoryCardView {
        val id = row.str("id")?.toLongOrNull()
        val source = row.str("source")
        val text = row.str("text")
        // A card is a correction only when it names the stored fact it would
        // retire BY ID. `replaces` alone is the model's own description of
        // that fact, and `jarvis_extract._accept()` retires only by the id
        // recorded when the card was queued - so a card with words but no id
        // retires nothing, and must not claim it would.
        val replacesText = row.str("replaces_text") ?: row.str("replaces")
        val hasTarget = row.str("replaces_id")?.let { it != "0" } == true
        // THE TWO MACHINE SOURCES HAVE THEIR OWN FOUR LABELS (Wave 10 Q2.2):
        // `feedback_retire` FORGETS the fact, `feedback_correction` UPDATES it
        // with the owner's words. Every other card keeps its existing labels
        // exactly. One source: the constants in [MemoryCards].
        val fromFeedbackCorrection = source == CORRECTION_SOURCE
        val fromFeedbackRetire = source == RETIRE_SOURCE
        if (source == MERGE_SOURCE) {
            return MemoryCardView(
                id = id,
                kind = MemoryCardKind.MERGE,
                fact = text ?: "(no text)",
                replaces = null,
                reason = null,
                acceptLabel = MERGE_ACCEPT,
                discardLabel = MERGE_DISCARD,
                explainer = MERGE_EXPLAINER,
                bothAreTrue = false,
                warnings = emptyList(),
                checked = null,
                ownWords = false,
                sourceLine = null,
            )
        }
        val kind = when {
            fromFeedbackRetire -> MemoryCardKind.RETIRE
            hasTarget || fromFeedbackCorrection -> MemoryCardKind.CORRECTION
            else -> MemoryCardKind.NEW_FACT
        }
        // Belt and braces: the backend already sends keep_both_ok=false on a
        // retire card (test_learning_integration.py), and refuses the route
        // for one with a 409. The phone refuses to OFFER it as well, and
        // offers it only on a card it can actually answer.
        // One card, one decision (Q2, the Lead's ruling): a card raised from
        // a mark is never offered a third answer beside its one decision.
        val bothOk = row.bool("keep_both_ok") == true &&
            kind == MemoryCardKind.CORRECTION && id != null &&
            !fromFeedbackCorrection && !fromFeedbackRetire
        val warnings = (row["flags"] as? JsonArray).orEmpty().mapNotNull { el ->
            when (el) {
                is JsonObject -> el.str("why") ?: el.str("code")?.let { "Flagged: $it" }
                is JsonPrimitive -> el.takeIf { it !is JsonNull }?.content?.takeIf { it.isNotBlank() }
                else -> null
            }
        }.distinct()
        val ownWords = row.bool("verbatim") == true || source == REMEMBER_SOURCE
        val autoReason = autoReasonLine(row)
        val olderNews = olderNewsLine(row)
        return when (kind) {
            MemoryCardKind.RETIRE -> MemoryCardView(
                id = id,
                kind = kind,
                fact = replacesText ?: "(the desktop did not say which fact)",
                replaces = null,
                // The card is headed "Stop using this fact?" already, so the
                // backend's sentence loses its own copy of that question.
                reason = text?.removePrefix(RETIRE_QUESTION)?.trim()?.takeIf { it.isNotEmpty() },
                acceptLabel = FEEDBACK_RETIRE_ACCEPT,
                discardLabel = FEEDBACK_RETIRE_DISCARD,
                explainer = RETIRE_EXPLAINER,
                bothAreTrue = false,
                warnings = warnings,
                checked = row.bool("flags_checked"),
                ownWords = false,
                sourceLine = null,
                autoReasonLine = autoReason,
                olderNewsLine = olderNews,
            )
            else -> MemoryCardView(
                id = id,
                kind = kind,
                fact = text ?: "(no text)",
                replaces = if (kind == MemoryCardKind.CORRECTION) {
                    replacesText ?: "(the desktop did not say which fact)"
                } else {
                    null
                },
                reason = null,
                // "This might be about Work, which you set to not learn." (docs/
                // JARVIS-API.md section 107): the card's two buttons are the answers
                // "Save under Unsorted" and "Skip it" - the same accept and decline.
                // A card from the owner's own correction words says Update / Keep
                // it as it is instead (Q2.2): its words ARE the replacement fact.
                acceptLabel = when {
                    fromFeedbackCorrection -> FEEDBACK_CORRECTION_ACCEPT
                    else -> Topics.askLabels(row)?.first ?: "Keep"
                },
                discardLabel = when {
                    fromFeedbackCorrection -> FEEDBACK_CORRECTION_DISCARD
                    else -> Topics.askLabels(row)?.second ?: "Discard"
                },
                explainer = when {
                    kind != MemoryCardKind.CORRECTION -> null
                    fromFeedbackCorrection -> FEEDBACK_CORRECTION_EXPLAINER
                    bothOk -> CORRECTION_EXPLAINER_BOTH
                    else -> CORRECTION_EXPLAINER
                },
                bothAreTrue = bothOk,
                warnings = warnings,
                checked = row.bool("flags_checked"),
                ownWords = ownWords,
                // "your own words" says it better than "from remember". The two
                // machine sources are not shown as provenance words: the card
                // itself says what it is (Update / Forget), and the owner never
                // reads "feedback correction" on a screen.
                sourceLine = source?.takeIf { !ownWords && !fromFeedbackCorrection }?.let {
                    "from ${it.replace('_', ' ')}"
                },
                autoReasonLine = autoReason,
                olderNewsLine = olderNews,
            )
        }
    }

    /**
     * Plain lines from the queue's `setup` block worth showing under the
     * cards: why the last "Remember:" was NOT queued (a queued one is already
     * a card, labelled "your own words"), or that it was saved automatically
     * (`auto_saved`, automatic learning: no card, so this note is the only
     * place that says where it went), and how many repeat cards were
     * dropped. All are the backend's own sentences, shown as they are.
     */
    fun setupNotes(payload: JsonObject?): List<String> {
        val setup = payload?.get("setup") as? JsonObject ?: return emptyList()
        val out = mutableListOf<String>()
        (setup["remember_last"] as? JsonObject)?.let { last ->
            val note = last.str("note")
            if (note != null && (last.bool("queued") == false || last.bool("auto_saved") == true)) {
                out += "Your last \"Remember:\" message: $note"
            }
        }
        // The desktop labels this line "Repeated cards dropped" (the memory
        // review's I8), and so does the phone.
        setup.str("near_duplicates_note")?.let { out += "${MemoryWords.REPEATS}: $it" }
        return out
    }

    private fun JsonObject.str(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it !is JsonNull }?.content?.takeIf { it.isNotBlank() }

    private fun JsonObject.bool(key: String): Boolean? =
        (this[key] as? JsonPrimitive)?.takeIf { it !is JsonNull }?.booleanOrNull
}

/**
 * "What did Jarvis know on this date?" - the one rule both apps use to turn
 * a typed `YYYY-MM-DD` into the moment sent as `/api/memory/facts?known_at=`.
 *
 * The LAST second of that day (23:59:59) in the phone's own time zone, so the
 * typed day includes everything learned on it. This used to be local
 * MIDNIGHT - the start of the day - while the desktop used the end, so the
 * same date left out a whole day of facts on the phone only, and a comment
 * here claimed the two matched. The desktop's `asOfSeconds` (brain.js) is
 * the same rule, and backend/test_memory_honesty.py runs it against the
 * numbers MemoryDatesTest pins, so the two cannot drift apart again.
 *
 * Null for a date that cannot be asked: not `YYYY-MM-DD`, not a real date
 * (31 February), before [EARLIEST_YEAR], or after [today]. The desktop's
 * server answers a moment it cannot use with TODAY's facts and no
 * `known_at`, which the screen would then have shown as the past.
 */
object MemoryDates {
    /** The server ignores moments before September 2001; no Jarvis existed then. */
    const val EARLIEST_YEAR = 2002

    private val SHAPE = Regex("""\d{4}-\d{2}-\d{2}""")

    fun knownAt(text: String, zone: java.time.ZoneId, today: java.time.LocalDate): Long? {
        val typed = text.trim()
        if (!SHAPE.matches(typed)) return null
        // ISO_LOCAL_DATE is strict: 2026-02-31 does not parse, it is not rolled into March.
        val date = runCatching { java.time.LocalDate.parse(typed) }.getOrNull() ?: return null
        if (date.year < EARLIEST_YEAR || date.isAfter(today)) return null
        return date.atTime(23, 59, 59).atZone(zone).toEpochSecond()
    }
}

/**
 * The answer to `/api/memory/facts?known_at=`, as the list of facts it is.
 *
 * `bitemporal.patch` sends `{"available", "facts": [{"id", "text", …,
 * "current"}], "known_at", "note", "learning", "pending"}`. The as-of plate
 * used to put that object through the Brain screen's generic `flatten()`,
 * which turns an array of objects into its length - so the owner asked
 * "what did you know on this date?" and was shown "Facts: 2" and nothing
 * else. This reads the list itself.
 *
 * `current` is the backend's own verdict AS OF THAT MOMENT, not as of now:
 * true when the fact had no end date yet then (or one still in its future),
 * false when Jarvis already knew then that it had stopped being true. Absent
 * (an older backend) gives no tag rather than a guess.
 */
object MemoryAsOf {

    /**
     * [erasedAt] is set when the owner used "Erase the words" on it (the
     * owner's decision, 2026-09-24; [MemoryErase]): its words are gone from
     * the PC, [text] is then empty, and the plate shows
     * [MemoryErase.erasedLine] instead - never the marker the PC keeps.
     */
    data class Fact(val text: String, val trueThen: Boolean?, val erasedAt: Double? = null)

    data class Answer(
        val facts: List<Fact>,
        /** The desktop's own one-line explanation, when it sends one. */
        val note: String?,
    )

    const val TRUE_THEN = MemoryWords.TRUE_THEN
    const val NO_LONGER_TRUE = MemoryWords.NO_LONGER_TRUE

    /** Null when there is no `facts` list at all - a shape this cannot read. */
    fun parse(body: JsonObject): Answer? {
        val list = body["facts"] as? JsonArray ?: return null
        val facts = list.mapNotNull { el ->
            val f = el as? JsonObject ?: return@mapNotNull null
            val current = (f["current"] as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull
            // An erased fact: its words are gone, and what the PC sends in
            // their place is not shown as if it were words.
            MemoryErase.erasedAt(f)?.let { return@mapNotNull Fact("", current, it) }
            val text = (f["text"] as? JsonPrimitive)?.takeIf { it.isString }?.content
                ?.trim()?.takeIf { it.isNotEmpty() } ?: return@mapNotNull null
            Fact(text, current)
        }
        val note = (body["note"] as? JsonPrimitive)?.takeIf { it.isString }?.content
            ?.trim()?.takeIf { it.isNotEmpty() }
        return Answer(facts, note)
    }

    /**
     * One fact as the AS-OF read sends it, WITH its id and its saved time.
     *
     * [Fact] above is the as-of plate's own row and deliberately drops the id.
     * The phone's Galaxy (A1, 2026-10-21) needs the id to count how many of a
     * name's facts were active on a date and to show the retired ones apart, so
     * this second reader keeps it. Same response, same drop rules, one more
     * field: an erased fact keeps its id and its flag and no words, and
     * `current` is the backend's verdict AS OF THAT MOMENT (absent on an older
     * backend). Null when there is no `facts` list at all.
     */
    data class RawFact(
        val id: Long,
        val text: String,
        val trueThen: Boolean?,
        val erasedAt: Double? = null,
        val created: Double? = null,
    )

    fun parseRows(body: JsonObject): List<RawFact>? {
        val list = body["facts"] as? JsonArray ?: return null
        val out = ArrayList<RawFact>(list.size)
        for (el in list) {
            val f = el as? JsonObject ?: continue
            val id = (f["id"] as? JsonPrimitive)?.takeIf { !it.isString }?.longOrNull
            if (id == null || id <= 0L) continue
            val current = (f["current"] as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull
            val created = (f["created"] as? JsonPrimitive)?.takeIf { !it.isString }?.doubleOrNull
            val erased = MemoryErase.erasedAt(f)
            val text = (f["text"] as? JsonPrimitive)?.takeIf { it.isString }?.content?.trim()
            if (erased == null && text.isNullOrEmpty()) continue
            out.add(RawFact(id, if (erased != null) "" else text!!, current, erased, created))
        }
        return out
    }

    /** The tag beside one fact, or null when the desktop did not say. */
    fun tag(fact: Fact): String? = when (fact.trueThen) {
        true -> TRUE_THEN
        false -> NO_LONGER_TRUE
        null -> null
    }
}
