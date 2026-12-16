package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.longOrNull
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonObject

/**
 * Atlas's trash bin (2026-12-13) - the phone's half of the Trash block the desktop
 * draws in Settings (`jarvis-desktop/src/trash-settings.js`). One route,
 * `GET`/`POST /api/trash` (`backend/jarvis_trash.py`).
 *
 * The owner's ask: anything Atlas deletes, notes or files, waits in the trash
 * first and is kept for a set time - 30 days unless he changes it, for everything,
 * for one type of item, or for one item. The phone holds none of it: it READS the
 * list and the keep times, and sends ONE change at a time. Restoring and a LONGER
 * keep time happen at once on the PC. Deleting for good, emptying and a SHORTER
 * keep time make the PC raise ONE approval card listing what would be deleted, and
 * nothing happens without a person's yes - so this never says "deleted" because of
 * a tap; every sentence is the PC's own.
 */
object TrashSettings {
    const val PATH = "/api/trash"

    /** A keep time as the PC says it: a whole number of days, or "forever". */
    sealed interface Keep {
        data class Days(val days: Int) : Keep
        data object Forever : Keep
    }

    /** One item in the trash, as the PC lists it. */
    data class Item(
        val id: String,
        val name: String,
        val typeWords: String,
        val sizeWords: String,
        val ageDays: Int,
        /** Where it came from, in the PC's words ("your Obsidian vault: Shopping.md"). */
        val from: String,
        /** When it goes, in the PC's words, or why it never goes on its own. */
        val said: String,
        /** Only what Atlas put there has a timer, so only that can be given its own keep time. */
        val byAtlas: Boolean,
        /** Its own keep time, or null when it follows its type. */
        val keep: Keep?,
    ) {
        val ageWords: String
            get() = when (ageDays) {
                0 -> "deleted today"
                1 -> "1 day old"
                else -> "$ageDays days old"
            }
    }

    /** One type's keep time: null when it follows the default. */
    data class TypeKeep(val type: String, val words: String, val keep: Keep?)

    data class View(
        val count: Int,
        val sizeWords: String,
        val items: List<Item>,
        val truncated: Boolean,
        val defaultKeep: Keep,
        val types: List<TypeKeep>,
        /** A trash card is waiting for a person's yes on the PC. */
        val waiting: Boolean,
        /** The PC's sentence when the vault could not be read, or empty. */
        val vaultProblem: String,
    )

    private fun JsonObject.text(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull?.trim()?.takeIf { it.isNotEmpty() }

    private fun JsonObject.flag(key: String): Boolean =
        (this[key] as? JsonPrimitive)?.booleanOrNull == true

    private fun JsonObject.int(key: String): Int? =
        (this[key] as? JsonPrimitive)?.takeIf { !it.isString }?.longOrNull?.toInt()

    /** A keep value from the PC; null for "follows the default/type" or anything unreadable. */
    fun keepOf(raw: Any?): Keep? {
        val p = raw as? JsonPrimitive ?: return null
        if (p.isString) return if (p.content == "forever") Keep.Forever else null
        val n = p.intOrNull ?: return null
        return if (n in MIN_DAYS..MAX_DAYS) Keep.Days(n) else null
    }

    /** The list, or null when the answer holds no `items` list (never drawn as "the trash is empty"). */
    fun read(answer: JsonObject?): View? {
        val list = (answer?.get("items") as? JsonArray) ?: return null
        val items = list.mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            val id = o.text("id") ?: return@mapNotNull null
            Item(
                id = id,
                name = o.text("name") ?: id,
                typeWords = o.text("type_words") ?: "Other files",
                sizeWords = o.text("size_words").orEmpty(),
                ageDays = o.int("age_days") ?: 0,
                from = o.text("from").orEmpty(),
                said = o.text("said").orEmpty(),
                byAtlas = o.flag("by_atlas"),
                keep = keepOf(o["keep"]),
            )
        }
        val keep = answer["keep"] as? JsonObject
        val types = (keep?.get("types") as? JsonArray)?.mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            val t = o.text("type") ?: return@mapNotNull null
            TypeKeep(t, o.text("words") ?: t, keepOf(o["keep"]))
        }.orEmpty()
        return View(
            count = answer.int("count") ?: items.size,
            sizeWords = answer.text("size_words").orEmpty(),
            items = items,
            truncated = answer.flag("truncated"),
            defaultKeep = keepOf(keep?.get("default")) ?: Keep.Days(DEFAULT_DAYS),
            types = types,
            waiting = answer.flag("waiting"),
            vaultProblem = answer.text("vault").orEmpty(),
        )
    }

    const val DEFAULT_DAYS = 30
    const val MIN_DAYS = 1
    const val MAX_DAYS = 3650

    /** The keep times the phone offers (a narrow screen: five, plus the one in force). */
    val CHOICES: List<Keep> = listOf(Keep.Days(7), Keep.Days(30), Keep.Days(90), Keep.Days(365), Keep.Forever)

    /** [CHOICES], with [current] added in its place when it is not one of them. */
    fun choicesWith(current: Keep?): List<Keep> {
        if (current == null || current in CHOICES) return CHOICES
        val days = (CHOICES.filterIsInstance<Keep.Days>() + (current as Keep.Days)).sortedBy { it.days }
        return days + Keep.Forever
    }

    fun words(keep: Keep?): String = when (keep) {
        null -> "Same as default"
        Keep.Forever -> "Forever"
        is Keep.Days -> when {
            keep.days == 365 -> "1 year"
            keep.days % 365 == 0 -> "${keep.days / 365} years"
            keep.days == 7 -> "1 week"
            keep.days == 1 -> "1 day"
            else -> "${keep.days} days"
        }
    }

    private fun kotlinx.serialization.json.JsonObjectBuilder.putKeep(key: String, keep: Keep?) {
        when (keep) {
            null -> put(key, "default")
            Keep.Forever -> put(key, "forever")
            is Keep.Days -> put(key, keep.days)
        }
    }

    /** `{"do": "restore", "id": ...}`. Happens at once; never overwrites a file. */
    fun restoreBody(id: String): String = buildJsonObject {
        put("do", "restore")
        put("id", id)
    }.toString()

    /** `{"do": "delete", "ids": [...]}`. The PC raises ONE card listing every item. */
    fun deleteBody(ids: List<String>): String = buildJsonObject {
        put("do", "delete")
        put("ids", buildJsonArray { ids.forEach { add(JsonPrimitive(it)) } })
    }.toString()

    /** `{"do": "empty"}`. The PC raises ONE card listing every item. */
    fun emptyBody(): String = buildJsonObject { put("do", "empty") }.toString()

    /** One item's keep time; null means "same as its type". Shorter raises a card. */
    fun keepItemBody(id: String, keep: Keep?): String = buildJsonObject {
        put("do", "keep")
        put("id", id)
        putKeep("keep", keep)
    }.toString()

    /** The default keep time. Shorter raises a card. */
    fun defaultBody(keep: Keep): String = buildJsonObject {
        put("do", "settings")
        putKeep("default", keep)
    }.toString()

    /** One type's keep time; null means "same as the default". Shorter raises a card. */
    fun typeBody(type: String, keep: Keep?): String = buildJsonObject {
        put("do", "settings")
        putJsonObject("types") { putKeep(type, keep) }
    }.toString()

    const val ASK_NOTE =
        "Restoring, or keeping things longer, happens at once. Deleting for good, emptying the trash or keeping things for less time asks you first on a card, and nothing goes without your yes."

    /** What to say after a change. */
    fun said(o: DesktopWrite.Outcome): String = when (o) {
        is DesktopWrite.Outcome.Done -> o.said ?: "Done."
        is DesktopWrite.Outcome.Waiting ->
            "Waiting for your approval. ${Approvals.WHERE} Nothing is deleted or shortened unless you say yes."
        is DesktopWrite.Outcome.Refused -> "Nothing changed. ${o.why}"
    }

    fun failure(e: ApiError): String? = when (e) {
        ApiError.NotFound, ApiError.NotAvailable ->
            "Your PC's Atlas has no trash bin to show here yet (no /api/trash there)."
        else -> null
    }
}
