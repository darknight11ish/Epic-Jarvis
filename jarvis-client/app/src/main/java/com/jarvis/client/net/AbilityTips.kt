package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put

/**
 * Gentle ability tips (the phone's half; the desktop's is `ability-tips.js`).
 *
 * The owner's choice, 2026-12-11: "Tip only when it fits what I'm doing". Atlas
 * shows ONE short tip about something it can do, only when the words you just
 * sent are close to that ability, at most one a day, and never the same tip
 * twice. "Got it" and "Not for me" are remembered on THIS phone only, and a
 * Settings switch turns tips off.
 *
 * NOTHING HERE TOUCHES THE NETWORK OR THE PC. The catalogue is
 * `features/ability-tips.json`, copied verbatim into this app's assets (and the
 * desktop's) and held equal by `AbilityTipsTest`. What is kept is tip ids and a
 * day - never a word you typed. Pure, so it runs on the JVM with no Android.
 */
object AbilityTips {

    /** The asset the phone reads. */
    const val ASSET = "ability-tips.json"

    /** At most this many tips are shown on one local day. */
    const val MAX_PER_DAY = 1

    const val GOT_IT = "Got it"
    const val NOT_FOR_ME = "Not for me"
    const val KICKER = "A thing Atlas can do"
    const val SETTINGS_TITLE = "Gentle tips"
    const val SETTINGS_SWITCH = "Show a short tip now and then"
    const val SETTINGS_DETAIL =
        "On: when what you just asked is close to something else Atlas can do, " +
            "it may show ONE short tip, at most once a day, and never the same tip " +
            "twice. Off: no tips. Your answers (Got it, Not for me) are kept on this " +
            "phone only, and no word you type is stored."
    const val SETTINGS_RESET = "Show tips from the start again"

    data class Tip(
        val id: String,
        val feature: String,
        val title: String,
        val text: String,
        val tryIt: String,
        val words: List<String>,
    )

    data class State(
        val enabled: Boolean = true,
        val seen: List<String> = emptyList(),
        val gotIt: List<String> = emptyList(),
        val notForMe: List<String> = emptyList(),
        val lastDay: String = "",
    )

    /** Reads the catalogue. Strict: a tip with a hole in it throws rather than being drawn. */
    fun read(text: String): List<Tip> {
        val root = JarvisJson.parseToJsonElement(text).jsonObject
        return root.getValue("tips").jsonArray.map { e ->
            val o = e.jsonObject
            fun s(k: String) = o.getValue(k).jsonPrimitive.content
            Tip(
                id = s("id"), feature = s("feature"), title = s("title"), text = s("text"),
                tryIt = s("try"),
                words = o.getValue("words").jsonArray.map { it.jsonPrimitive.content.lowercase() },
            )
        }
    }

    private fun ids(a: Any?): List<String> =
        ((a as? JsonArray) ?: JsonArray(emptyList())).mapNotNull { (it as? JsonPrimitive)?.contentOrNull }
            .take(500)

    /** A damaged or missing stored value reads as a fresh state, never an error. */
    fun parseState(raw: String?): State = runCatching {
        if (raw.isNullOrBlank()) return State()
        val o = JarvisJson.parseToJsonElement(raw) as? JsonObject ?: return State()
        State(
            enabled = (o["enabled"] as? JsonPrimitive)?.booleanOrNull != false,
            seen = ids(o["seen"]), gotIt = ids(o["gotIt"]), notForMe = ids(o["notForMe"]),
            lastDay = (o["lastDay"] as? JsonPrimitive)?.contentOrNull.orEmpty().take(10),
        )
    }.getOrDefault(State())

    fun stateToJson(s: State): String = buildJsonObject {
        put("enabled", s.enabled)
        put("seen", JsonArray(s.seen.map { JsonPrimitive(it) }))
        put("gotIt", JsonArray(s.gotIt.map { JsonPrimitive(it) }))
        put("notForMe", JsonArray(s.notForMe.map { JsonPrimitive(it) }))
        put("lastDay", s.lastDay)
    }.toString()

    /** Lower-case whole words (letters and digits) from what the owner wrote. */
    fun wordsOf(text: String?): Set<String> =
        Regex("[a-z0-9]+").findAll(text.orEmpty().lowercase()).map { it.value }.toSet()

    fun score(tip: Tip, said: Set<String>): Int = tip.words.count { it in said }

    /**
     * The tip to show now, or null. Tips off -> none; one already shown today
     * -> none; otherwise the best-matching tip never shown before (ties go to
     * the earlier one in the file). No match -> none.
     */
    fun pick(tips: List<Tip>, state: State, said: String?, today: String): Tip? {
        if (!state.enabled || state.lastDay == today) return null
        val heard = wordsOf(said)
        var best: Tip? = null
        var bestScore = 0
        for (t in tips) {
            if (t.id in state.seen) continue
            val sc = score(t, heard)
            if (sc > bestScore) { best = t; bestScore = sc }
        }
        return best
    }

    fun markShown(s: State, id: String, today: String): State =
        s.copy(seen = if (id in s.seen) s.seen else s.seen + id, lastDay = today)

    fun answer(s: State, id: String, notForMe: Boolean): State = when {
        notForMe && id !in s.notForMe -> s.copy(notForMe = s.notForMe + id)
        !notForMe && id !in s.gotIt -> s.copy(gotIt = s.gotIt + id)
        else -> s
    }

    fun setEnabled(s: State, on: Boolean): State = s.copy(enabled = on)

    fun startOver(s: State): State = State(enabled = s.enabled)

    fun progressLine(tips: List<Tip>, s: State): String =
        if (tips.isEmpty()) "" else "${minOf(s.seen.size, tips.size)} of ${tips.size} tips shown so far."
}
