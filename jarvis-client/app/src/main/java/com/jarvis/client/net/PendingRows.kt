package com.jarvis.client.net

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.doubleOrNull

/**
 * What one read of `/api/pending` produced: the rows this phone could read,
 * and how many it could not.
 *
 * [skipped] is not an error to hide. A row that could not be read is still a
 * decision waiting on the desktop, so the runtime says so in words rather
 * than showing a shorter list as if it were the whole queue.
 */
data class PendingRead(val items: List<PendingItem>, val skipped: Int)

/**
 * Reads `/api/pending` rows ONE AT A TIME.
 *
 * The list used to be decoded in one go, so a single row in a shape this phone
 * did not expect - `detail` as an object where it expected a string, `raised`
 * as `true` or as a JSON string - failed the WHOLE read. Every refresh then
 * failed, the stream went stale, and the phone sat on "Could not re-read what
 * is waiting" with no way out while the desktop was fine. The backend's own
 * fixtures disagree about those shapes (`detail` is a dict in
 * backend/test_gate_egress.py and a JSON string in
 * backend/test_extraction_wiring.py), and the gate that produces them lives
 * on the owner's PC, not in this repo - so this side accepts every shape it
 * knows of, and skips-and-counts a row it still cannot read.
 */
internal fun decodePendingRows(
    rows: List<JsonElement>,
    nowMs: Long = System.currentTimeMillis(),
): PendingRead {
    val items = ArrayList<PendingItem>(rows.size)
    var skipped = 0
    for (row in rows) {
        val item = runCatching {
            normalisePendingRow(row, nowMs)
                ?.let { JarvisJson.decodeFromJsonElement(PendingItem.serializer(), it) }
        }.getOrNull()
        if (item == null) skipped++ else items += item
    }
    return PendingRead(items, skipped)
}

private val PrettyJson = Json { prettyPrint = true }

/** Keys of a `detail` object that hold the text a person should read, in order. */
private val DETAIL_TEXT_KEYS = listOf("diff", "command", "cmd", "preview", "content", "body", "text", "summary")

/**
 * The words the PC's replaces guard puts on a row that replaces or deletes what
 * is already there (`jarvis_gate.pending()` -> `replaces_words_for`). All three
 * are declared non-nullable in [PendingItem], and the PC sends `null` for the
 * FIRST one on every card that replaces nothing - see [normalisePendingRow].
 */
private val REPLACES_TEXT_KEYS = listOf("replaces_kind", "replaces_heading", "replaces_note")

/** The notice's sentences, all non-nullable [Notice] strings. */
private val NOTICE_TEXT_KEYS = listOf("title", "body", "summary", "full")

/** The raise's declared [Raised] strings - never its "count_today". */
private val RAISED_TEXT_KEYS = listOf("code", "text", "quote", "context", "source", "from_tier", "to_tier")

/** A [ProposalOption]'s declared strings. */
private val OPTION_TEXT_KEYS = listOf("id", "label", "summary", "weight")

/**
 * A boolean read the safe way: a real boolean primitive, else null. JSON `null`
 * and strings/numbers are all "not a boolean", never a coercion.
 */
private fun boolOf(el: JsonElement?): Boolean? {
    val p = el as? JsonPrimitive ?: return null
    return if (p is JsonNull) null else p.booleanOrNull
}

/**
 * A `risk` object with every declared non-nullable field made decodable, each
 * default chosen toward caution: unknown reversibility is treated as "no" and
 * unknown reach as "outbound" (both make the card look worse, never better),
 * and an unreadable swipe is refused. Unknown extra keys are kept for the
 * model's own `ignoreUnknownKeys`.
 */
private fun riskSanitised(r: JsonObject): JsonObject {
    val out = r.toMutableMap()
    if ("reversible" in out && textOf(out["reversible"]) == null) out["reversible"] = JsonPrimitive("no")
    if ("reach" in out && textOf(out["reach"]) == null) out["reach"] = JsonPrimitive("outbound")
    if ("swipe_ok" in out && boolOf(out["swipe_ok"]) == null) out["swipe_ok"] = JsonPrimitive(false)
    if ("why" in out && textOf(out["why"]) == null) out["why"] = JsonPrimitive("")
    if ("classified" in out && boolOf(out["classified"]) == null) out["classified"] = JsonPrimitive(false)
    return JsonObject(out)
}

/**
 * A `notice` object with its non-nullable fields made decodable. An unreadable
 * weight becomes "heavy" - the cautious one: Approve waits and the card may
 * interrupt. An unreadable deny keeps Deny allowed, and an unreadable approve
 * never turns Approve on. Absent keys stay absent, so an older desktop's card
 * keeps exactly the behaviour its model documents.
 */
private fun noticeSanitised(n: JsonObject): JsonObject {
    val out = n.toMutableMap()
    for (key in NOTICE_TEXT_KEYS) {
        if (key in out && textOf(out[key]) == null) out[key] = JsonPrimitive("")
    }
    if (out["weight"] is JsonNull) out["weight"] = JsonPrimitive("heavy")
    if ("deny_ok" in out && boolOf(out["deny_ok"]) == null) out["deny_ok"] = JsonPrimitive(true)
    if ("approve_ok" in out && boolOf(out["approve_ok"]) == null) out["approve_ok"] = JsonPrimitive(false)
    return JsonObject(out)
}

/**
 * A `raised` object with its declared strings and count made decodable. The
 * raise itself is already present here (that is what refuses the swipes); a
 * null inside it must not take that away.
 */
private fun raisedSanitised(r: JsonObject): JsonObject {
    val out = r.toMutableMap()
    for (key in RAISED_TEXT_KEYS) {
        if (key in out && textOf(out[key]) == null) out[key] = JsonPrimitive("")
    }
    if ("count_today" in out) {
        val n = (out["count_today"] as? JsonPrimitive)?.takeIf { !it.isString }?.doubleOrNull
        if (n == null) out["count_today"] = JsonPrimitive(0)
    }
    return JsonObject(out)
}

/** One [ProposalOption] with its declared strings made decodable. */
private fun optionSanitised(o: JsonObject): JsonObject {
    val out = o.toMutableMap()
    for (key in OPTION_TEXT_KEYS) {
        if (key in out && textOf(out[key]) == null) out[key] = JsonPrimitive("")
    }
    return JsonObject(out)
}

/**
 * One wire row, rewritten into the shape [PendingItem] decodes. Null when the
 * row has no usable id - an item that cannot be named cannot be decided.
 *
 * What it settles, each the way the desktop's `normaliseApproval`
 * (jarvis-desktop/src/jarvis-link.js) already does or safer:
 *
 * - `id`: a string, or a number turned into one.
 * - `title`: what Atlas wants to do, from `notice.title` (built by the
 *   PC from its own tables, backend/jarvis_card_words.py) or else the PC's
 *   fallback built from the action's name ([CardWords.fallbackTitle]). The server sends
 *   no `title`; this used to default to "Approval required" on every card and
 *   on the fingerprint prompt, so the phone never said what it was asking.
 *   Never from `prompt` or `detail`: the title is also a notification's title.
 * - `summary`: what the card shows under the title - the readable part of
 *   `detail` (a command, a diff, a plan's text), else `prompt`. It can carry
 *   text somebody else wrote, so ApprovalNotifier and the widget never use it.
 * - `detail`: a string or an object, shown under "Show detail" as text -
 *   dropped when it would only repeat `summary`.
 * - `raised`: an object, or `true`, or a JSON string of an object. Anything
 *   truthy that is not an object becomes an empty raise, never "not raised":
 *   the raise is what takes an item out of every quick gesture, so an
 *   unreadable one must fail toward caution.
 * - `risk`, `notice`, `options`: kept only in the shape they are declared in.
 * - `expires_at_ms`: kept if sent (the old WebSocket server), else computed
 *   from `expires_in` (seconds left, sent by `show-card-timer.patch` since
 *   2026-10-30 for a routine card whose REQUEST is still waiting) against
 *   this phone's clock at the moment of the read - so the two machines'
 *   clocks never have to agree. No `expires_in` means no timer at all, never a
 *   zero: a ceremony card and a request that has already ended send none.
 */
internal fun normalisePendingRow(row: JsonElement, nowMs: Long): JsonObject? {
    val obj = row as? JsonObject ?: return null
    val id = idOf(obj["id"]) ?: return null
    val out = obj.toMutableMap()
    out["id"] = JsonPrimitive(id)

    val action = textOf(obj["action"])
    if (action == null) out.remove("action") else out["action"] = JsonPrimitive(action)
    out["tier"] = JsonPrimitive(textOf(obj["tier"]) ?: "ask")

    // --- the replaces guard: the PC sends an explicit null for a card that
    // replaces nothing. jarvis_gate.pending() sets
    // `replaces_kind = replaces_words_for(action, detail).get("kind")`, and
    // that returns {} for an ordinary card, so the wire carries
    // `"replaces_kind": null` on EVERY ordinary card while PendingItem
    // declares the three fields non-nullable. JarvisJson does not coerce
    // input values, so the explicit null made the whole decode throw and the
    // runtime counted the row as unreadable: "N waiting approval could not be
    // read on this phone" for every ordinary card (measured 2026-10-27).
    // A missing or empty kind means exactly what the null meant: this card
    // replaces nothing, so say that with the shape the model declares.
    for (key in REPLACES_TEXT_KEYS) {
        if (textOf(out[key]) == null) out[key] = JsonPrimitive("")
    }
    // `replaces` itself: absent means an older desktop that has no guard (an
    // ordinary card, exactly as its model documents); an explicit null or a
    // value that is not a boolean means the guard was sent and could not be
    // read - keep the two-press ask rather than silently dropping it.
    if ("replaces" in out && boolOf(out["replaces"]) == null) out["replaces"] = JsonPrimitive(true)

    // The line for after Approve, and the PC's own "cut" mark. A null must not
    // fail the row; a mark that cannot be read counts as cut.
    if ("undo_note" in out && textOf(out["undo_note"]) == null) out["undo_note"] = JsonPrimitive("")
    if ("cut" in out) {
        out["cut"] = JsonPrimitive(out["cut"] !is JsonNull && boolOf(out["cut"]) != false)
    }

    // --- detail and summary
    val rawDetail = obj["detail"]
    // The words a signed approval is made over (SignedApproval): from the raw
    // wire detail, before it is rewritten below. Always set here, so a row
    // that carries a "sign_text" of its own is overwritten.
    out["sign_text"] = JsonPrimitive(SignedApproval.wordsTextOf(rawDetail))
    // Parts of this card this app cannot show (VersionMatch): the PC is newer.
    // Always set or removed here, so a row cannot bring its own.
    val unknown = VersionMatch.unknownCardFields(obj)
    if (unknown.isEmpty()) out.remove("unknown_fields")
    else out["unknown_fields"] = JsonArray(unknown.map { JsonPrimitive(it) })
    // The picture of a filled-in form, from the raw detail (FormReview). Always
    // set or removed here, so a row cannot bring its own "form_picture".
    val formPicture = FormReview.pictureIdOf(rawDetail)
    if (formPicture == null) out.remove("form_picture") else out["form_picture"] = JsonPrimitive(formPicture)
    val detailObj: JsonObject? = when (rawDetail) {
        is JsonObject -> rawDetail
        is JsonPrimitive -> if (rawDetail.isString) parseObject(rawDetail.content) else null
        else -> null
    }
    // Lights, plugs and fans only (SecurityRules.isCardOnly): from the raw
    // detail, and always set or removed here.
    if (action == "home_control" && detailObj?.let { boolOf(it["everyday"]) } == true) {
        out["everyday"] = JsonPrimitive(true)
    } else {
        out.remove("everyday")
    }
    val detailText: String? = when {
        detailObj != null -> PrettyJson.encodeToString(JsonObject.serializer(), detailObj)
        rawDetail is JsonPrimitive && rawDetail !is JsonNull -> rawDetail.content.takeIf { it.isNotBlank() }
        rawDetail is JsonArray -> PrettyJson.encodeToString(JsonArray.serializer(), rawDetail)
        else -> null
    }
    val previewKey = detailObj?.let { d -> DETAIL_TEXT_KEYS.firstOrNull { textOf(d[it]) != null } }
    val preview: String? = when {
        detailObj != null -> previewKey?.let { textOf(detailObj[it]) }
        else -> detailText
    }
    val summary = textOf(obj["summary"]) ?: preview ?: textOf(obj["prompt"]) ?: ""
    out["summary"] = JsonPrimitive(summary)
    // THE DETAIL IS NEVER DROPPED (2026-11-18, measured on the owner's phone).
    //
    // `summary` above is this phone's OWN reading of the detail, and this file
    // used to delete `detail` whenever that reading repeated it - "show detail
    // only when it adds something to what the card already shows". That was
    // true when the card drew `item.summary` under the title. It has NOT been
    // true since approval cards read short (c08d768a1, 2026-10-10): the card
    // draws the PC's `notice.summary` (a phrase built from the action NAME,
    // never from the payload) and `notice.full`, and the derived `summary` is
    // read by the widget and the notification but NEVER by the card. So for
    // every row whose readable text was carried by `detail` - a command, a
    // plan, `{"text": "…"}`, or the ONE-key object a cloud settings card sends
    // - the deletion removed the only words naming the actual change.
    //
    // What that looked like in the owner's hand (2026-11-18): a waiting
    // `change_own_config` card about his cloud settings drew no detail at all
    // and still drew a normal Approve, while the sibling cloud card (a detail
    // with two extra keys, so its text was not a "repeat") drew its own. A card
    // nobody can read must not be approvable - `CardDetail` draws that rule on
    // the screen - but the first fix is to stop dropping the detail the backend
    // sent: the whole point of the card is to say what would change.
    //
    // A row that repeats itself (a command that is also the fallback summary)
    // now draws that text once in the folded line and again when the card is
    // opened. That is a deliberate trade: the words are exactly what is being
    // agreed to, and losing them is the blank cheque.
    if (detailText == null) out.remove("detail") else out["detail"] = JsonPrimitive(detailText)
    // A tag-suggestion card (TagSuggest): keep the PC's hidden version beside
    // the whole one, and never show the raw detail (it holds both texts, and the
    // whole one has the chat's title). Which text shows is decided at draw time.
    if (action == TagSuggest.CARD_ACTION) {
        out["summary_hidden"] = JsonPrimitive(detailObj?.let { textOf(it["text_hidden"]) } ?: "")
        out.remove("detail")
    }

    // --- the shapes that must be objects or arrays, or not be there at all.
    // Each object is also made decodable: a null inside a declared non-nullable
    // field of Risk/Notice/Raised/ProposalOption would fail the WHOLE row the
    // same way replaces_kind did (measured 2026-10-27), so the declared fields
    // are settled here with cautious values.
    val risk = obj["risk"] as? JsonObject
    if (risk == null) out.remove("risk") else out["risk"] = riskSanitised(risk)
    val notice = (obj["notice"] as? JsonObject)?.let { noticeSanitised(it) }
    if (notice == null) out.remove("notice") else out["notice"] = notice
    val options = obj["options"] as? JsonArray
    if (options == null) {
        out.remove("options")
    } else {
        out["options"] = JsonArray(options.filterIsInstance<JsonObject>().map { optionSanitised(it) })
    }

    // --- title: never from row prose
    val title = notice?.let { textOf(it["title"]) } ?: titleForAction(action)
    out["title"] = JsonPrimitive(title)

    val task = textOf(obj["task"]) ?: textOf(obj["task_id"]) ?: textOf(obj["source"]) ?: notice?.let { textOf(it["task"]) }
    if (task != null) out["task"] = JsonPrimitive(task) else out.remove("task")

    // --- raised: fail toward caution
    val raised = raisedOf(obj["raised"])?.let { raisedSanitised(it) }
    if (raised == null) out.remove("raised") else out["raised"] = raised

    // --- expiry
    val expiresAtMs = (obj["expires_at_ms"] as? JsonPrimitive)?.takeIf { !it.isString }?.doubleOrNull
    val expiresIn = (obj["expires_in"] as? JsonPrimitive)?.takeIf { !it.isString }?.doubleOrNull
    when {
        expiresAtMs != null && expiresAtMs.isFinite() -> out["expires_at_ms"] = JsonPrimitive(expiresAtMs.toLong())
        expiresIn != null && expiresIn.isFinite() && expiresIn >= 0 && expiresIn <= MAX_EXPIRES_IN_S ->
            out["expires_at_ms"] = JsonPrimitive(nowMs + (expiresIn * 1000).toLong())
        else -> out.remove("expires_at_ms")
    }
    return JsonObject(out)
}

/**
 * Anything longer than a day is not a gate timeout this phone should count
 * down from - the shipped one is 180 s - so it is read as "not known".
 */
private const val MAX_EXPIRES_IN_S = 24 * 3600.0

/**
 * The title of a row with no notice: the PC's own fallback, built from the
 * action's name ([CardWords.fallbackTitle]) - the same words the desktop
 * shows for the same row.
 */
internal fun titleForAction(action: String?): String = CardWords.fallbackTitle(action)

// internal, not private: [normaliseGateHistoryRow] (GateHistory.kt) reads the
// same wire shapes for the SAME endpoint's `history` array and must agree
// with this file on what an id or a plain string is, rather than keep a
// second copy that could drift from it.
internal fun idOf(el: JsonElement?): String? {
    val p = el as? JsonPrimitive ?: return null
    if (p is JsonNull) return null
    if (p.isString) return p.content.trim().takeIf { it.isNotEmpty() }
    // A number. A whole one is written without a fraction, so id 12 is "12".
    val d = p.doubleOrNull ?: return null
    return if (d.isFinite() && d == Math.floor(d) && Math.abs(d) < 1e15) d.toLong().toString() else p.content
}

internal fun textOf(el: JsonElement?): String? =
    (el as? JsonPrimitive)?.takeIf { it.isString }?.content?.takeIf { it.isNotBlank() }

private fun parseObject(text: String): JsonObject? =
    runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }.getOrNull()

/** An empty raise: the chip's own default wording, and every quick gesture refused. */
private val GENERIC_RAISE = JsonObject(mapOf("code" to JsonPrimitive("rushed")))

private fun raisedOf(el: JsonElement?): JsonObject? = when (el) {
    null, JsonNull -> null
    // Any object, even an empty one - the same as the desktop's
    // normaliseApproval. Toward caution: an empty raise still refuses swipes.
    is JsonObject -> el
    is JsonArray -> if (el.isEmpty()) null else GENERIC_RAISE
    is JsonPrimitive -> when {
        el.isString -> {
            val t = el.content.trim()
            when {
                t.isEmpty() || t.equals("false", true) || t.equals("null", true) ||
                    t == "0" -> null
                // Parsed, never shown as text: an unknown string here may be
                // the very words that tried to rush the reader.
                else -> parseObject(t) ?: GENERIC_RAISE
            }
        }
        el.booleanOrNull != null -> if (el.booleanOrNull == true) GENERIC_RAISE else null
        else -> if ((el.doubleOrNull ?: 0.0) != 0.0) GENERIC_RAISE else null
    }
}
