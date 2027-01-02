package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.longOrNull
import kotlinx.serialization.json.put
import java.net.URLEncoder
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale

/**
 * Chat history on the PC - the phone's side of docs/JARVIS-API.md section
 * 18 ("Chat history", added 2026-09-24).
 *
 * The owner decided (CLAUDE.md, 2026-09-24) that chat history, voice
 * included, is kept ON THE PC by default, encrypted, with a switch to turn
 * it off. Turning it back on asks first, with an approval card; turning it
 * off is immediate - the same shape as the learning switch ([MemoryCounts]).
 *
 * THE PHONE STORES NO HISTORY. Everything on the History screen is read from
 * the PC when it is opened and dropped when it is left, like every other
 * list on Brain. Nothing here is written to the phone's disk.
 *
 * The routes, all with the pairing token like every other:
 * - `GET /api/history?limit=30&before=<updated>` - the switch, why nothing is
 *   being kept (if so), how long it is kept, and conversations newest first.
 * - `GET /api/history/conversation?id=` - one conversation, read-only.
 * - `POST /api/conversations/clear {"id"}` - ONE conversation, and the PC
 *   always asks first: 202/`waiting` means ONE approval card
 *   (`conversation_clear`, tier `ask`) naming that conversation is up and
 *   NOTHING has been deleted yet ([deleteReply], [DELETE_WAITING]). This is
 *   the route History's Delete posts to (docs/JARVIS-API.md 184.6, F6
 *   2026-11-03; DEF-047). The older uncarded delete route is the desktop's
 *   and is never called from here. There is no "delete all" route and no
 *   list form, on purpose - clearing is one exact item, one card, one answer.
 * - `POST /api/history/archive {"id", "archived"}` - one conversation out of
 *   the live list and back (reversible, no confirm, no card).
 * - `POST /api/history/settings` - `{"enabled"}` or `{"keep_days"}`.
 *
 * Pure Kotlin, no Android types, so `ChatLogTest` runs it on a plain JVM.
 */
object ChatLog {
    const val LIST_PATH = "/api/history"
    const val CONVERSATION_PATH = "/api/history/conversation"
    /**
     * `POST /api/conversations/clear` `{"id": "<conversation id>"}` - the
     * carded route (docs/JARVIS-API.md 184.6; `jarvis_self_portrait.clear_request`).
     * Exactly one id and nothing else: there is no bulk form and no cardless
     * form. Phase one raises ONE `conversation_clear` approval card (tier
     * `ask`) and answers 202 with `waiting: true`; nothing is deleted until a
     * person approves it, and the id is re-read before deleting. [deleteReply]
     * reads every answer this route gives.
     */
    const val CLEAR_PATH = "/api/conversations/clear"
    const val SETTINGS_PATH = "/api/history/settings"

    /**
     * `POST /api/history/archive` `{"id": "<conversation id>", "archived":
     * true|false}` (the archive half of the owner's request of 2026-10-29:
     * "make sure i can archive and delete chats (with a confirm step)").
     * Archiving moves a chat out of the live list and into the Archived view;
     * unarchiving brings it back. It is REVERSIBLE, so there is no confirm and
     * no approval card - unlike Delete, whose confirm stays exactly as it was.
     *
     * Only the chat's id and the wanted state go over the wire, never a word of
     * the chat. A row of the list carries `"archived": true|false`; the list
     * itself takes `?archived=1` to ask for the archived ones only (the live
     * list, the default, never includes them).
     */
    const val ARCHIVE_PATH = "/api/history/archive"

    /** Renaming ONE chat (2026-12-12; JARVIS-API section 18.9). */
    const val RENAME_PATH = "/api/conversations/rename"

    /** Merging chats, and undoing a merge (2026-12-12; JARVIS-API section 18.10). */
    const val MERGE_PATH = "/api/conversations/merge"
    const val UNMERGE_PATH = "/api/conversations/unmerge"

    /** Recently deleted, and bringing one back (2026-12-13, the undo window; JARVIS-API section 18.11). */
    const val DELETED_PATH = "/api/conversations/deleted"
    const val RESTORE_PATH = "/api/conversations/restore"

    /**
     * `POST /api/history/pin` `{"id": "<conversation id>", "pinned": true|false}`
     * (the owner's ask of 2026-10-27; the shared contract). Metadata only -
     * it changes no word of the chat and raises no approval card. Rows of the
     * list carry `"pinned": true|false` beside their `tag_id`.
     */
    const val PIN_PATH = "/api/history/pin"

    /** The gate action the PC raises the ON card under. */
    const val ENABLE_ACTION = "history_enable"

    /** Conversations per page. The PC takes 1-100 and defaults to 30. */
    const val PAGE = 30

    /** The only `keep_days` values the PC accepts: 0 is "until I delete them". */
    val KEEP_DAYS = listOf(0, 30, 90, 365)

    // ----------------------------------------------------------- words ---

    const val SWITCH = "Keep chat history on this PC"
    const val UNDER =
        "Your chats, including what you say to Atlas by voice, are kept on this PC, " +
            "encrypted. Nothing is sent anywhere."
    const val OFF_SAID =
        "Chat history is off. Nothing new is kept. What is already kept stays until you delete it."
    const val KEEP_TITLE = "Delete conversations older than"
    const val WAITING = "Waiting for your approval to turn chat history on. ${Approvals.WHERE}"
    const val EMPTY = "No conversations are kept on your PC."
    /** Under Delete, in both apps: deleting a chat is not forgetting (ease-of-use audit #7) -
     *  said when there is nothing to offer (section 79, below). Since the chat audit
     *  (2026-09-28) it points to "Forget a time frame", not to forgetting one by one. */
    const val DELETE_KEEPS_FACTS =
        "Deleting a chat does not forget facts Atlas learned from it. To forget what Atlas learned " +
            "over some days, use Forget a time frame. Copies in older backups stay until they age out."
    const val DELETE_CONFIRM =
        "Delete this conversation from your PC? Nothing is deleted until you approve the card " +
            "that asks first. This cannot be undone. $DELETE_KEEPS_FACTS"
    /**
     * The search box (the owner's answer of 2026-09-27: "shown on screen
     * only; nothing saved, nothing handed to the AI"). Since 2026-09-28
     * (docs/JARVIS-API.md section 71) two letters or more ask the PC to
     * search what was SAID ([searchPath]); one letter, or a PC that cannot
     * search the words, narrows the loaded list by title ([filtered]). The
     * desktop says the same (history-view.js).
     */
    const val SEARCH_PLACEHOLDER = "Search what was said…"
    /** The box's name for TalkBack (the chat audit, 2026-09-28: it had none) - the desktop's aria-label. */
    const val SEARCH_LABEL = "Search what was said in your chats"
    const val NO_MATCH = "No conversations match that search."
    /** Titles only, with older pages not loaded yet - the desktop's words. */
    const val NO_MATCH_MORE =
        "No loaded conversations match that search. \"Load older\" may bring in more to search."
    const val SEARCH_NOTE =
        "Searched on your PC, in your kept chats only. Nothing is saved and nothing is sent to the AI."
    const val SEARCHING = "Searching…"
    const val SEARCH_NONE = "No kept conversation has all of those words."
    /** A PC without the search: the box narrows titles, and says so. */
    const val SEARCH_OLD =
        "This PC's Atlas can only search titles. To search what was said, update it by running " +
            "apply-patches.ps1 on the PC."
    /** The shortest search sent to the PC. */
    const val SEARCH_MIN = 2
    /** The longest: the PC's own `SEARCH_MAX_CHARS`. Nothing longer is sent. */
    const val SEARCH_MAX_CHARS = 100

    const val FIND_PLACEHOLDER = "Find in this chat…"
    const val FIND_NONE = "Not in this chat."

    // ----------------------------------------------------------- paths ---

    /**
     * One page, newest first. [before] is the `updated` time of the oldest row
     * already shown; [kind], one of [KINDS] ("Live only" and the other
     * filters, the chat audit 2026-09-28) - anything else is not sent.
     * [archived] true asks for the archived chats ONLY (`&archived=1`, the
     * archive half of the owner's request of 2026-10-29); false is the live
     * list, and it never includes them.
     */
    fun listPath(
        before: Long? = null,
        limit: Int = PAGE,
        kind: String? = null,
        tag: String? = null,
        archived: Boolean = false,
    ): String =
        "$LIST_PATH?limit=${limit.coerceIn(1, 100)}" + (before?.let { "&before=$it" } ?: "") +
            (kind?.takeIf { it in KINDS }?.let { "&kind=$it" } ?: "") +
            // `tag=<id>` or `tag=none` (section 10); anything else is not sent.
            (tag?.takeIf { it == "none" || (it.isNotEmpty() && it.length <= 9 && it.all { c -> c in '0'..'9' } && it.toInt() > 0) }
                ?.let { "&tag=$it" } ?: "") +
            (if (archived) "&archived=1" else "")

    fun conversationPath(id: String): String = "$CONVERSATION_PATH?id=${URLEncoder.encode(id, "UTF-8")}"

    const val SEARCH_PATH = "/api/history/search"

    /**
     * `GET /api/history/search?q=` for these words (section 71), or null
     * when there is nothing worth sending: fewer than [SEARCH_MIN] letters
     * or more than [SEARCH_MAX_CHARS] once the spaces are tidied. The words
     * are URL-encoded, so nothing typed can add a second parameter.
     */
    fun searchPath(query: String, limit: Int = 20, kind: String? = null): String? {
        val words = query.trim().split(Regex("\\s+")).filter { it.isNotEmpty() }.joinToString(" ")
        if (words.length < SEARCH_MIN || words.length > SEARCH_MAX_CHARS) return null
        // The kind chosen in "Show" narrows the search too, so "Live only" and
        // a typed search combine (the second chat audit, 2026-09-28, finding 8).
        return "$SEARCH_PATH?q=${URLEncoder.encode(words, "UTF-8")}&limit=${limit.coerceIn(1, 50)}" +
            (kind?.takeIf { it in KINDS }?.let { "&kind=$it" } ?: "")
    }

    fun deleteBody(id: String, forget: List<Long> = emptyList()): String = buildJsonObject {
        put("id", id)
        // The ticked facts go WITH the delete: the PC names them on its one card
        // and forgets them after the same yes, not before.
        if (forget.isNotEmpty()) put("forget", JsonArray(forget.map { JsonPrimitive(it) }))
    }.toString()

    fun enabledBody(on: Boolean): String = "{\"enabled\":$on}"

    /** Null for a value the PC does not accept - nothing is sent. */
    fun keepDaysBody(days: Int): String? = if (days in KEEP_DAYS) "{\"keep_days\":$days}" else null

    // -------------------------------------------------------- reading ---

    /** The settings half of `GET /api/history`. A field the PC did not send is null. */
    data class Status(
        val enabled: Boolean?,
        val recording: Boolean?,
        val whyNot: String?,
        val waiting: Boolean,
        val keepDays: Int?,
        val encrypted: Boolean?,
        /** The undo window for deleting a chat: 0 (off), 10 or 60; null from an older PC. */
        val undoMinutes: Int? = null,
    )

    /** One row of the list. */
    data class Summary(
        val id: String,
        val title: String,
        val started: Long?,
        val updated: Long?,
        val turns: Int?,
        val device: String?,
        val hasVoice: Boolean,
        /** A turn in it read text from outside (a tool ran): from that turn on. */
        val tainted: Boolean,
        /** What kind of conversation it is ([KINDS]); an older PC's rows are "chat". */
        val kind: String = "chat",
        /** The tag it is filed under (docs/CHAT-TAGS-DESIGN.md section 10), or null: untagged, or an older PC. */
        val tagId: Int? = null,
        /**
         * Whether it is pinned to the top (the owner's ask of 2026-10-27).
         * False from an older PC that sends no `pinned` - nothing is guessed.
         */
        val pinned: Boolean = false,
        /**
         * When it was pinned, in the list's own unix seconds (`pinned_at`,
         * docs/JARVIS-API.md section 18.3), or null for a chat that was never
         * pinned and for an older PC that sends no `pinned_at`. The Pinned
         * group is ordered by this, newest pin first - [HistoryView]'s job.
         */
        val pinnedAt: Long? = null,
        /**
         * Whether it is archived (the archive half of the owner's request of
         * 2026-10-29): out of the live list, in the Archived view, and back
         * again with Unarchive. False from an older PC that sends no
         * `archived` - nothing is guessed, and [inView] then keeps such a row
         * out of the archived view rather than showing a live chat in it.
         */
        val archived: Boolean = false,
        /**
         * Made by a merge (2026-12-12): its menu offers Undo merge. False from
         * an older PC that sends no `merged`.
         */
        val merged: Boolean = false,
    )

    /** One page: the settings, its rows, and whether there may be older ones. */
    data class Page(val status: Status, val conversations: List<Summary>, val mayHaveOlder: Boolean)

    /** One message of an opened conversation. */
    data class Turn(
        val role: String,
        val text: String,
        val at: Long?,
        val provenance: String?,
        val readOutside: Boolean,
        /** False on a user turn whose answer the PC did not keep (a cloud answer, or one that did not finish). */
        val answerKept: Boolean = true,
        /**
         * The turn's number in its chat, as the PC counts it (`idx`, JARVIS-API
         * section 110): what "Fork from here" sends as `upto`. Null from an
         * older PC, or a value that is not a whole number 0 or more - such a
         * turn gets no fork button.
         */
        val idx: Int? = null,
    )

    data class Transcript(
        val id: String,
        val title: String,
        val tainted: Boolean,
        val turns: List<Turn>,
        /** What kind of conversation it is ([KINDS]). */
        val kind: String = "chat",
        /** Whether "Continue this chat" may carry it on ([CONTINUABLE]), and why not. */
        val continuable: Boolean = true,
        val continueWhy: String? = null,
        /**
         * Whether the PC is keeping NEW messages right now (`history` on the
         * conversation: `enabled` / `recording`, the same words the list uses),
         * or null from a PC that does not say - "Continue this chat" warns
         * from it ([ChatHistory.continuedHistoryLine], the owner, 2026-09-29).
         */
        val keeping: Keeping? = null,
        /** The tag it is filed under, or null (section 10 of docs/CHAT-TAGS-DESIGN.md). */
        val tagId: Int? = null,
        /**
         * Whether "Fork from here" is offered (`forkable`, JARVIS-API section
         * 110). False from an older PC that says nothing: no fork buttons.
         */
        val forkable: Boolean = false,
        /**
         * Why it cannot be forked, shown where the button would be: the PC's
         * `fork_why`, else [ChatFork.NO]. Null when it can be forked, and
         * null from an older PC that sends no `forkable` at all (it says
         * nothing rather than a reason it does not have).
         */
        val forkWhy: String? = null,
        /** The chat this one was branched from, or null (section 18.12). */
        val branchFrom: String? = null,
        val branchTitle: String = "",
        /** Messages this branch has that the original does not. */
        val branchNew: Int = 0,
        /** Messages the last merge-back added here; 0 when there is none to undo. */
        val mergedBack: Int = 0,
        /**
         * "New section here" (JARVIS-API section 106): the turn numbers (`idx`)
         * a divider sits ABOVE. Empty from an older PC.
         */
        val marks: Set<Int> = emptySet(),
        /**
         * Whether the owner's messages get the "New section here" button
         * (`markable`). False from an older PC that says nothing: no buttons.
         */
        val markable: Boolean = false,
        /** Why not, when the PC says (`mark_why`); shown only as an error's sentence, never drawn. */
        val markWhy: String? = null,
    )

    /** `history.enabled` / `history.recording` on a conversation; each null when not clearly a yes or a no. */
    data class Keeping(val enabled: Boolean?, val recording: Boolean?)

    private fun JsonObject.prim(key: String): JsonPrimitive? = this[key] as? JsonPrimitive

    private fun JsonObject.str(key: String): String? =
        prim(key)?.takeIf { it.isString }?.contentOrNull?.trim()?.takeIf { it.isNotEmpty() }

    private fun JsonObject.flag(key: String): Boolean? = prim(key)?.takeIf { !it.isString }?.booleanOrNull

    private fun JsonObject.whole(key: String): Long? = prim(key)?.takeIf { !it.isString }?.longOrNull

    fun status(body: JsonObject): Status = Status(
        enabled = body.flag("enabled"),
        recording = body.flag("recording"),
        whyNot = body.str("why_not"),
        waiting = body.flag("waiting") == true,
        keepDays = body.whole("keep_days")?.toInt(),
        encrypted = body.flag("encrypted"),
        undoMinutes = body.whole("undo_minutes")?.toInt()?.takeIf { it in UNDO_MINUTES },
    )

    /**
     * `GET /api/history`. A row with no id cannot be opened or deleted, so it
     * is left out. [asked] is the `limit` that was sent: a full page means
     * there may be older conversations.
     */
    fun page(body: JsonObject, asked: Int = PAGE): Page {
        val rows = (body["conversations"] as? JsonArray).orEmpty().mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            val id = o.str("id") ?: return@mapNotNull null
            Summary(
                id = id,
                title = o.str("title") ?: UNTITLED,
                started = o.whole("started"),
                updated = o.whole("updated"),
                turns = o.whole("turns")?.toInt(),
                device = o.str("device"),
                hasVoice = o.flag("has_voice") == true,
                tainted = o.flag("tainted") == true,
                kind = kindOf(o.str("kind")),
                tagId = o.whole("tag_id")?.toInt(),
                pinned = o.flag("pinned") == true,
                pinnedAt = o.whole("pinned_at"),
                // The archive half of the owner's request of 2026-10-29: a
                // missing field is not archived (an older PC).
                archived = o.flag("archived") == true,
                merged = o.flag("merged") == true,
            )
        }
        val raw = (body["conversations"] as? JsonArray)?.size ?: 0
        return Page(status(body), rows, mayHaveOlder = raw >= asked)
    }

    /** `GET /api/history/conversation`, or null when it is not one. */
    fun transcript(body: JsonObject): Transcript? {
        val id = body.str("id") ?: return null
        val turns = (body["turns"] as? JsonArray).orEmpty().mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            val role = o.str("role") ?: return@mapNotNull null
            Turn(
                role = role,
                text = (o["text"] as? JsonPrimitive)?.contentOrNull.orEmpty().let { t ->
                    // Atlas Live's side-talk marker in a chat kept before side
                    // remarks stopped being kept at all (the owner's answer of
                    // 2026-09-28): "(not for Atlas)", never the raw marker.
                    if (role == "assistant" && com.jarvis.client.voice.LiveRules.isSideTalk(t)) {
                        com.jarvis.client.voice.LiveRules.SEEN.getValue("not_for_me")
                    } else {
                        t
                    }
                },
                at = o.whole("at"),
                provenance = o.str("provenance"),
                readOutside = o.flag("read_outside") == true,
                // Only "false" from the PC says so; an older PC sends nothing.
                answerKept = o.flag("answer_kept") != false,
                idx = o.whole("idx")?.takeIf { it in 0..Int.MAX_VALUE.toLong() }?.toInt(),
            )
        }
        val kind = kindOf(body.str("kind"))
        // An older PC sends no `continuable`: what it kept is a chat, unless a
        // row says it is a support or chatbot record.
        val others = turns.any { it.role == "support" || it.role == "chatbot" }
        val continuable = body.flag("continuable") ?: (kind in CONTINUABLE && !others)
        // An older PC sends no `forkable`: no fork buttons and no reason line.
        val forkFlag = body.flag("forkable")
        // Branch chats (JARVIS-API section 18.12).
        val branch = body["branch_of"] as? JsonObject
        return Transcript(
            id, body.str("title") ?: UNTITLED, body.flag("tainted") == true, turns,
            kind = kind,
            continuable = continuable,
            continueWhy = if (continuable) null else body.str("continue_why") ?: CONTINUE_WHY[kind]
                ?: CONTINUE_WHY.getValue("support"),
            keeping = (body["history"] as? JsonObject)?.let { Keeping(it.flag("enabled"), it.flag("recording")) },
            tagId = body.whole("tag_id")?.toInt(),
            forkable = forkFlag == true,
            forkWhy = if (forkFlag == false) body.str("fork_why") ?: ChatFork.NO else null,
            marks = ChatMark.marksOf(body["marks"]),
            markable = body.flag("markable") == true,
            markWhy = body.str("mark_why"),
            branchFrom = branch?.str("id"),
            branchTitle = branch?.str("title") ?: UNTITLED,
            branchNew = branch?.whole("new")?.toInt() ?: 0,
            mergedBack = body.whole("merged_back")?.toInt() ?: 0,
        )
    }

    const val UNTITLED = "Untitled conversation"

    /** [more] after [shown], without a row twice: two rows can share one `updated` second. */
    fun append(shown: List<Summary>, more: List<Summary>): List<Summary> {
        val seen = shown.mapTo(HashSet()) { it.id }
        return shown + more.filter { seen.add(it.id) }
    }

    /** What "Load older" asks for: rows updated before the oldest one shown. */
    fun olderThan(shown: List<Summary>): Long? = shown.mapNotNull { it.updated }.minOrNull()

    /**
     * The search box: [shown] narrowed to rows whose title has [needle],
     * case-insensitively. Pure, client-side, over the list already loaded -
     * no new route, nothing saved, nothing handed to the AI (the owner's
     * answer of 2026-09-27). A blank [needle] returns [shown] unchanged.
     */
    fun filtered(shown: List<Summary>, needle: String): List<Summary> {
        val n = needle.trim()
        if (n.isEmpty()) return shown
        return shown.filter { it.title.contains(n, ignoreCase = true) }
    }

    // ----------------------------------------- search and find (s. 71) ---

    /** One piece of a snippet: plain words, or a matched word. */
    data class Part(val text: String, val hit: Boolean)

    /** A short piece of the message a search word was found in. */
    data class Snippet(
        /** "user", "assistant", or "title" when only the title matched. */
        val role: String,
        val cutBefore: Boolean,
        val cutAfter: Boolean,
        val parts: List<Part>,
    )

    /** One conversation the PC found, with where. */
    data class Found(val row: Summary, val hits: Int, val snippet: Snippet)

    /**
     * `GET /api/history/search`'s answer. [queryOk] false is a search the
     * PC would not run, with its sentence in [why]. [more]: there were more
     * matches than shown. [partial]: the PC stopped early to stay quick.
     */
    data class Search(
        val queryOk: Boolean,
        val why: String?,
        val whyNot: String?,
        val found: List<Found>,
        val more: Boolean,
        val partial: Boolean,
        val searched: Int,
    )

    /** `GET /api/history/search`. A row with no id cannot be opened, so it is left out. */
    fun search(body: JsonObject): Search {
        val found = (body["conversations"] as? JsonArray).orEmpty().mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            val id = o.str("id") ?: return@mapNotNull null
            val s = o["snippet"] as? JsonObject
            val parts = (s?.get("parts") as? JsonArray).orEmpty().mapNotNull { p ->
                val po = p as? JsonObject ?: return@mapNotNull null
                val text = (po["text"] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull
                    ?: return@mapNotNull null
                Part(text, po.flag("hit") == true)
            }
            Found(
                row = Summary(
                    id = id,
                    title = o.str("title") ?: UNTITLED,
                    started = o.whole("started"),
                    updated = o.whole("updated"),
                    turns = o.whole("turns")?.toInt(),
                    device = o.str("device"),
                    hasVoice = o.flag("has_voice") == true,
                    tainted = o.flag("tainted") == true,
                    kind = kindOf(o.str("kind")),
                    tagId = o.whole("tag_id")?.toInt(),
                    pinned = o.flag("pinned") == true,
                    pinnedAt = o.whole("pinned_at"),
                    archived = o.flag("archived") == true,
                    merged = o.flag("merged") == true,
                ),
                hits = o.whole("hits")?.toInt() ?: 0,
                snippet = Snippet(
                    role = s?.str("role")?.takeIf { it in setOf("user", "assistant", "title") } ?: "user",
                    cutBefore = s?.flag("before") == true,
                    cutAfter = s?.flag("after") == true,
                    parts = parts,
                ),
            )
        }
        return Search(
            queryOk = body.flag("query_ok") != false,
            why = body.str("why"),
            whyNot = body.str("why_not"),
            found = found,
            more = body.flag("more") == true,
            partial = body.flag("partial") == true,
            searched = body.whole("searched")?.toInt() ?: 0,
        )
    }

    /** A PC without the search route: a 404, or a 501 from an older module. */
    fun searchMissing(e: ApiError): Boolean =
        e == ApiError.NotFound || (e is ApiError.Server && e.code == 501)

    /** "found in 3 messages", or null. */
    fun hitsLine(n: Int): String? = if (n <= 0) null else "found in $n ${if (n == 1) "message" else "messages"}"

    /** Who said the snippet's words, before them. */
    fun snippetWho(s: Snippet): String = when (s.role) {
        "assistant" -> "Atlas: "
        "title" -> ""
        else -> "You: "
    }

    /** The last line under the results. */
    fun searchMoreLine(s: Search): String? = when {
        s.more -> "Showing the newest matches only. Add another word to narrow it down."
        s.partial -> "Stopped after the newest ${s.searched} conversations to stay quick. " +
            "Add another word to narrow it down."
        else -> null
    }

    /** One place a find word is in an open conversation: which turn, and where in its text. */
    data class Match(val turn: Int, val start: Int, val end: Int)

    /**
     * "Find in this chat": every place any of [needle]'s words is in [turns],
     * in reading order, case ignored. Done on the phone, over the conversation
     * already open - the PC is not asked. The words are words, not a pattern.
     */
    fun findMatches(turns: List<Turn>, needle: String): List<Match> {
        val words = needle.trim().split(Regex("\\s+")).filter { it.isNotEmpty() }.sortedByDescending { it.length }
        if (words.isEmpty()) return emptyList()
        val rx = Regex(words.joinToString("|") { Regex.escape(it) }, RegexOption.IGNORE_CASE)
        val out = mutableListOf<Match>()
        turns.forEachIndexed { i, t ->
            rx.findAll(t.text).forEach { m ->
                if (m.range.last >= m.range.first) out += Match(i, m.range.first, m.range.last + 1)
            }
        }
        return out
    }

    /** "3 of 7", "1 match", or [FIND_NONE]. */
    fun findCount(current: Int, total: Int): String = when (total) {
        0 -> FIND_NONE
        1 -> "1 match"
        else -> "${current + 1} of $total"
    }

    // --------------------------------------------------------- switch ---

    /** What the switch shows. */
    enum class Switch { ON, OFF, WAITING, UNKNOWN }

    /** Is the ON card in the approval queue? */
    fun cardWaiting(actions: List<String?>): Boolean = actions.any { it == ENABLE_ACTION }

    /**
     * ON only when the PC says it is on. Waiting while the ON card is in the
     * queue or the PC says it is waiting - never "on" before a real approval.
     */
    fun switchState(status: Status?, cardInQueue: Boolean): Switch = when {
        status?.enabled == true -> Switch.ON
        cardInQueue || status?.waiting == true -> Switch.WAITING
        status?.enabled == false -> Switch.OFF
        else -> Switch.UNKNOWN
    }

    /** The line under the switch. [why_not] is said plainly whenever nothing is being kept. */
    fun stateLine(switch: Switch, status: Status?): String = when (switch) {
        Switch.ON -> if (status?.recording == false) {
            "On, but nothing new is being kept right now. " +
                (status.whyNot?.let { DesktopWrite.asSentence(it) } ?: "Your PC did not say why.")
        } else {
            "On. New chats are kept on your PC, encrypted."
        }
        Switch.OFF -> "Off. Nothing new is kept. What is already kept stays until you delete it." +
            " Turning it on asks you first, with an approval card."
        Switch.WAITING -> WAITING
        Switch.UNKNOWN -> "Couldn't tell whether chat history is on."
    }

    /** What to say after the switch was pressed, from the PC's answer. */
    fun enableSaid(on: Boolean, outcome: DesktopWrite.Outcome): String = when (outcome) {
        is DesktopWrite.Outcome.Waiting -> WAITING
        is DesktopWrite.Outcome.Refused -> "Not changed. ${outcome.why}"
        is DesktopWrite.Outcome.Done -> outcome.said?.let { DesktopWrite.asSentence(it) }
            ?: if (on) "Chat history is on." else OFF_SAID
    }

    // ----------------------------------------------------------- pin ---
    //
    // The owner's ask of 2026-10-27: pin a chat to the top of History. The
    // shared contract is POST /api/history/pin {"id", "pinned"} -> 200
    // {"ok": true, "id", "pinned"}, 404 for a chat the PC does not know, 400
    // for a body it cannot read. Metadata only: no card, no word of the chat
    // is sent, and the row only changes after the PC says yes.

    /** The PC does not have that chat any more (contract 404). */
    const val PIN_GONE = "That chat is gone - it may have been deleted."

    /**
     * A bodyless 404: an older PC whose Atlas has no pin route, or a chat it
     * does not know. The tags' own 404 is read the same way (the route is the
     * thing missing), and this sentence says the useful thing to do.
     */
    const val PIN_OLD_PC =
        "This PC's Atlas cannot pin chats yet. Update it by running apply-patches.ps1 on the PC."

    /** A refusal the PC gave no plain sentence for (contract 400, or anything else). */
    const val PIN_REFUSED = "The pin was not changed. Your PC did not accept it."

    /** What a pin request came to: [ok] is the only thing that may move a row. */
    data class Pin(
        val ok: Boolean,
        val pinned: Boolean? = null,
        /** The PC's own pin moment, unix seconds; null when it did not echo one. */
        val pinnedAt: Long? = null,
        val said: String? = null,
    )

    /** The contract's body, exactly `{"id": "...", "pinned": true|false}`. */
    fun pinBody(id: String, pinned: Boolean): String = buildJsonObject {
        put("id", id)
        put("pinned", pinned)
    }.toString()

    /**
     * A `POST /api/history/pin` answer. Only a 2xx whose body does not say
     * `ok: false` is a yes; [Pin.pinned] is the PC's own value when it sends
     * one, else null for the caller's request to stand in. A 404 is
     * [PIN_GONE]; on any other refusal the PC's own `message` wins, else
     * [PIN_REFUSED].
     */
    fun pinAnswer(code: Int, body: JsonObject?): Pin {
        val message = body?.str("message")
        if (code in 200..299 && body?.flag("ok") != false) {
            return Pin(true, body?.flag("pinned"), body?.whole("pinned_at"))
        }
        val error = body?.str("error")
        return when {
            code == 404 || error == "not_found" || error == "unknown_id" -> Pin(false, said = PIN_GONE)
            message != null -> Pin(false, said = "The pin was not changed. " + DesktopWrite.asSentence(message))
            else -> Pin(false, said = PIN_REFUSED)
        }
    }

    // -------------------------------------------------------- archive ---
    //
    // The archive half of the owner's request of 2026-10-29 ("make sure i can
    // archive and delete chats"). A chat moved out of the live list and back
    // again: REVERSIBLE, so no confirm and no approval card - only Delete,
    // which cannot be undone, keeps its confirm. The contract is
    // POST /api/history/archive {"id", "archived"} -> 200
    // {"ok": true, "id", "archived"}, 404 for a chat the PC does not know, 400
    // for a body it cannot read. The row stays exactly where it is until the
    // PC answers yes (see HistoryScreen's archiveChat).

    /** The menu word on a live row, and the one on an archived row. */
    const val ARCHIVE = "Archive"
    const val UNARCHIVE = "Unarchive"

    /** The view chip's word: one tap shows what has been archived. */
    const val ARCHIVED = "Archived"

    /** The chip's name for TalkBack. */
    const val ARCHIVE_FILTER_TITLE = "Show archived chats"

    /** The archived view's own empty lines, so "no chats" never reads as "no chats at all". */
    const val ARCHIVED_EMPTY = "No archived conversations."
    const val ARCHIVED_NONE_FILTER = "No archived conversations match that filter."

    /** The PC does not have that chat any more (contract 404). */
    const val ARCHIVE_GONE = "That chat is gone - it may have been deleted."

    /**
     * A bodyless 404: an older PC whose Atlas has no archive route (the same
     * reading the pin route gets), or a chat it does not know. Says what to do.
     */
    const val ARCHIVE_OLD_PC =
        "This PC's Atlas cannot archive chats yet. Update it by running apply-patches.ps1 on the PC."

    /** A refusal the PC gave no plain sentence for (contract 400, or anything else). */
    const val ARCHIVE_REFUSED = "The archive change was not made. Your PC did not accept it."

    /** What is said after the PC says yes. */
    const val ARCHIVED_SAID = "Archived. It is out of the main list."
    const val UNARCHIVED_SAID = "Unarchived. It is back in the list."

    fun archiveSaid(archived: Boolean): String = if (archived) ARCHIVED_SAID else UNARCHIVED_SAID

    /** What an archive request came to: [ok] is the only thing that may move a row. */
    data class Archive(
        val ok: Boolean,
        val archived: Boolean? = null,
        val said: String? = null,
    )

    /** The contract's body, exactly `{"id": "...", "archived": true|false}`. */
    fun archiveBody(id: String, archived: Boolean): String = buildJsonObject {
        put("id", id)
        put("archived", archived)
    }.toString()

    /**
     * A `POST /api/history/archive` answer. Only a 2xx whose body does not say
     * `ok: false` is a yes; [Archive.archived] is the PC's own value when it
     * sends one, else null for the caller's request to stand in. A 404 is
     * [ARCHIVE_GONE]; on any other refusal the PC's own `message` wins, else
     * [ARCHIVE_REFUSED].
     */
    fun archiveAnswer(code: Int, body: JsonObject?): Archive {
        val message = body?.str("message")
        if (code in 200..299 && body?.flag("ok") != false) {
            return Archive(true, body?.flag("archived"))
        }
        val error = body?.str("error")
        return when {
            code == 404 || error == "not_found" || error == "unknown_id" ->
                Archive(false, said = ARCHIVE_GONE)
            message != null ->
                Archive(false, said = "The archive change was not made. " + DesktopWrite.asSentence(message))
            else -> Archive(false, said = ARCHIVE_REFUSED)
        }
    }

    /**
     * Whether [row] belongs in the list being shown: the live list, or the
     * archived one (the owner's request of 2026-10-29). The PC already sends
     * only the rows the view asked for; this is the client half, so an older
     * PC that ignores `archived=1` can never show a live chat in the archived
     * view (it shows [ARCHIVED_EMPTY] instead).
     */
    fun inView(row: Summary, archivedView: Boolean): Boolean = row.archived == archivedView

    /** [rows] narrowed to the view being shown - see [inView]. */
    fun inView(rows: List<Summary>, archivedView: Boolean): List<Summary> =
        rows.filter { inView(it, archivedView) }

    // --------------------------------------------------------- rename ---
    //
    // A chat's own name, in the owner's words (2026-12-12, the owner: "dozens
    // upon dozens of conversations"). A title used to be the first words said,
    // forever. POST /api/conversations/rename {"id", "title"} -> 200
    // {"ok": true, "id", "title", "was", "changed"}. It changes only the name,
    // never a message and never where the chat sits in the list, so it asks no
    // question; the answer says the old name, so it can be put back. The PC
    // refuses a crisis chat's title (409), the crisis title for any other chat
    // (400), and every rename while the private lists are hidden (423).

    /** The menu word, the dialog's title and its field's label. */
    const val RENAME = "Rename"
    const val RENAME_TITLE = "Rename this chat"
    const val RENAME_LABEL = "New name"
    const val RENAME_SAVE = "Save"

    /** The most characters a title may have: the PC's own limit. */
    const val TITLE_MAX = 80

    /** Said when a title could never be one (also the PC's own sentence). */
    const val RENAME_BAD = "A title is 1 to 80 characters on one line."

    /** A bodyless 404: an older PC with no rename route. */
    const val RENAME_OLD_PC =
        "This PC's Atlas cannot rename chats yet. Update it by running apply-patches.ps1 on the PC."

    /** A refusal the PC gave no plain sentence for. */
    const val RENAME_REFUSED = "The chat was not renamed. Your PC did not accept it."

    /** What a rename came to: [ok] is the only thing that may change a row. */
    data class Rename(
        val ok: Boolean,
        val title: String? = null,
        val was: String? = null,
        val said: String? = null,
    )

    /** What is said after the PC says yes - with the old name, so it can be put back. */
    fun renameSaid(title: String, was: String?): String =
        if (!was.isNullOrEmpty() && was != title) "Renamed to \"$title\". It was \"$was\"."
        else "Renamed to \"$title\"."

    /**
     * A title as it is sent: spaces folded and trimmed. Null when it cannot be
     * one - empty, more than [TITLE_MAX] characters, on two lines, or holding
     * a control character. The PC checks it again.
     */
    fun cleanTitle(value: String?): String? {
        if (value == null || value.contains('\n') || value.contains('\r')) return null
        val t = value.trim().split(Regex("\\s+")).filter { it.isNotEmpty() }.joinToString(" ")
        if (t.isEmpty() || t.codePointCount(0, t.length) > TITLE_MAX) return null
        if (t.any { it.isISOControl() }) return null
        return t
    }

    /** The contract's body, exactly `{"id": "...", "title": "..."}`. */
    fun renameBody(id: String, title: String): String = buildJsonObject {
        put("id", id)
        put("title", title)
    }.toString()

    /**
     * A `POST /api/conversations/rename` answer. Only a 2xx whose body says
     * `ok` and carries the title is a yes. On a refusal the PC's own `message`
     * wins (it is always a plain sentence for this route), else
     * [RENAME_REFUSED].
     */
    fun renameAnswer(code: Int, body: JsonObject?): Rename {
        val title = body?.str("title")
        if (code in 200..299 && body?.flag("ok") == true && title != null) {
            return Rename(true, title = title, was = body?.str("was"))
        }
        val message = body?.str("message")
        return when {
            message != null -> Rename(false, said = DesktopWrite.asSentence(message))
            code == 404 -> Rename(false, said = RENAME_OLD_PC)
            else -> Rename(false, said = RENAME_REFUSED)
        }
    }

    // ---------------------------------------------------------- merge ---
    //
    // Merging chats (2026-12-12, the owner: "consolidate or merge them ... so
    // they don't pile up but don't get erased accidently"). Two chats become
    // ONE new chat holding every message; both originals are ARCHIVED, never
    // deleted, and Undo merge puts them back. POST /api/conversations/merge
    // {"ids": [a, b]} -> 200 {"ok", "id", "title", "turns", "merged",
    // "archived"}; POST /api/conversations/unmerge {"id"} -> 200 {"ok", "id",
    // "restored"}. Undo is refused once the merged chat has new messages.

    const val MERGE = "Merge with…"
    const val UNMERGE = "Undo merge"
    const val MERGE_TITLE = "Merge this chat with"
    const val MERGE_GO = "Merge"
    const val MERGE_NONE = "There is no other chat to merge this one with."

    /** How many other chats the merge box offers: the most recent ones. */
    const val MERGE_CHOICES = 8

    /** Can this chat be merged? Only the owner's own chats and Live sessions, never the crisis title. */
    fun canMerge(row: Summary): Boolean =
        (row.kind == "chat" || row.kind == "live") && !row.archived && row.title != "A difficult moment"

    /** The other chats [row] can be merged with: the most recent first, at most [MERGE_CHOICES]. */
    fun mergeChoices(row: Summary, rows: List<Summary>): List<Summary> =
        rows.filter { it.id != row.id && canMerge(it) }
            .sortedByDescending { it.updated ?: 0L }
            .take(MERGE_CHOICES)

    /** The one question before a merge: what happens, and that nothing is lost. */
    fun mergeQuestion(title: String, other: String): String =
        "Merge \"$title\" and \"$other\" into one new chat? " +
            "Both are archived, not deleted, and Undo merge puts them back."

    fun mergeSaid(title: String?): String =
        "Merged into \"${title.orEmpty()}\". The original chats are under Archived."

    const val UNMERGE_SAID = "Merge undone. The original chats are back where they were."
    const val MERGE_OLD_PC =
        "This PC's Atlas cannot merge chats yet. Update it by running apply-patches.ps1 on the PC."
    const val MERGE_REFUSED = "Nothing was merged. Your PC did not accept it."
    const val UNMERGE_REFUSED = "The merge was not undone. Your PC did not accept it."

    /** What a merge or an undo came to: [ok] is the only thing that may change the list. */
    data class Merge(val ok: Boolean, val id: String? = null, val title: String? = null, val said: String? = null)

    /** The merge body, exactly `{"ids": [a, b]}`. */
    fun mergeBody(id: String, other: String): String = buildJsonObject {
        put("ids", JsonArray(listOf(JsonPrimitive(id), JsonPrimitive(other))))
    }.toString()

    /** The undo body, exactly `{"id": "..."}`. */
    fun unmergeBody(id: String): String = buildJsonObject { put("id", id) }.toString()

    /**
     * A merge's or an undo's answer. Only a 2xx whose body says `ok` and names
     * the chat is a yes; a refusal is the PC's own sentence, else [refused].
     */
    fun mergeAnswer(code: Int, body: JsonObject?, refused: String = MERGE_REFUSED): Merge {
        val id = body?.str("id")
        if (code in 200..299 && body?.flag("ok") == true && id != null) {
            return Merge(true, id = id, title = body?.str("title"))
        }
        val message = body?.str("message")
        return when {
            message != null -> Merge(false, said = DesktopWrite.asSentence(message))
            code == 404 -> Merge(false, said = MERGE_OLD_PC)
            else -> Merge(false, said = refused)
        }
    }

    // ---------------------------------------------------- undo window ---
    //
    // The undo window for deleting a chat (the owner's pick of 2026-12-13: a
    // setting, 10 minutes, 1 hour or off, starting at 10 minutes). A deleted
    // chat waits in Recently deleted for that long, then is gone for good.
    // `{"undo_minutes": 0|10|60}` on POST /api/history/settings, at once and
    // with no card: it never sends a chat anywhere. GET
    // /api/conversations/deleted lists what can still be brought back, and
    // POST /api/conversations/restore {"id"} brings one back exactly as it was.

    /** The only `undo_minutes` values the PC accepts, in the order they are offered. */
    val UNDO_MINUTES = listOf(10, 60, 0)
    const val UNDO_DEFAULT = 10
    const val UNDO_TITLE = "Undo window for deleting a chat"
    const val RECENTLY_DELETED = "Recently deleted"
    const val RESTORE = "Restore"

    /** The same words as the desktop's choice list. */
    fun undoLabel(minutes: Int): String = when (minutes) {
        0 -> "Off (delete at once)"
        60 -> "1 hour"
        else -> "$minutes minutes"
    }

    /** Null for a value the PC does not accept - nothing is sent. */
    fun undoMinutesBody(minutes: Int): String? =
        if (minutes in UNDO_MINUTES) "{\"undo_minutes\":$minutes}" else null

    /** Making the window shorter, or off, deletes for good what already waits, so it asks first. */
    fun undoNeedsConfirm(from: Int?, to: Int): Boolean =
        (to == 0 && from != 0) || (from == 60 && to == 10)

    fun undoConfirm(to: Int): String = if (to == 0) {
        "Turn off the undo window? Deleting a chat will be final at once, and any chat in " +
            "Recently deleted now is deleted for good. This cannot be undone."
    } else {
        "Make the undo window ${undoLabel(to)}? A chat deleted longer ago than that is deleted " +
            "for good now. This cannot be undone."
    }

    /** What to say after the change: the PC's own sentence, else a plain one. */
    fun undoSaid(minutes: Int, body: JsonObject?): String {
        body?.str("message")?.let { return DesktopWrite.asSentence(it) }
        return if (minutes == 0) {
            "Done. Deleting a chat is now final at once."
        } else {
            "Done. A deleted chat now waits in Recently deleted for ${undoSpan(minutes)}."
        }
    }

    private fun undoSpan(minutes: Int): String = if (minutes == 60) "an hour" else "$minutes minutes"

    /**
     * The delete confirm's words for this window. With the window off (or an
     * older PC that did not say) it is [DELETE_CONFIRM] word for word.
     */
    fun deleteConfirmFor(minutes: Int?): String {
        val m = minutes ?: 0
        return if (m == 10 || m == 60) {
            DELETE_CONFIRM.replace(
                "This cannot be undone.",
                "For ${undoSpan(m)} you can bring it back from Recently deleted; after that " +
                    "it is gone for good.",
            )
        } else {
            DELETE_CONFIRM
        }
    }

    /** One chat in Recently deleted. */
    data class Deleted(val id: String, val title: String, val deleted: Long?, val secondsLeft: Long)

    /** `GET /api/conversations/deleted`'s list, newest first; a row with no id is left out. */
    fun deletedList(body: JsonObject): List<Deleted> =
        (body["conversations"] as? JsonArray).orEmpty().mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            val id = o.str("id") ?: return@mapNotNull null
            Deleted(id, o.str("title") ?: UNTITLED, o.whole("deleted"), o.whole("seconds_left") ?: 0L)
        }

    /** How long a chat in Recently deleted has left, in plain words (the desktop's words). */
    fun timeLeft(seconds: Long): String {
        val s = seconds.coerceAtLeast(0L)
        if (s < 60) return "less than a minute left"
        val m = (s + 59) / 60
        return if (m == 1L) "1 minute left" else "$m minutes left"
    }

    /** What Recently deleted says when it is empty, by the window. */
    fun deletedEmpty(minutes: Int?): String =
        if (minutes == 0) {
            "The undo window is off, so a deleted chat is gone at once. You can turn it on in " +
                "History settings."
        } else {
            "No chats were deleted recently."
        }

    /** A bodyless 404: an older PC with no Recently deleted. */
    const val RESTORE_OLD_PC =
        "This PC's Atlas cannot bring back a deleted chat yet. Update it by running " +
            "apply-patches.ps1 on the PC."

    const val RESTORE_REFUSED = "The chat was not brought back. Your PC did not accept it."

    /** What a restore came to: [ok] is the only thing that may put a row back. */
    data class Restore(val ok: Boolean, val title: String? = null, val said: String)

    /** The contract's body, exactly `{"id": "..."}`. */
    fun restoreBody(id: String): String = buildJsonObject { put("id", id) }.toString()

    fun restoreAnswer(code: Int, body: JsonObject?): Restore {
        val title = body?.str("title")
        if (code in 200..299 && body?.flag("ok") == true) {
            return Restore(true, title, "Restored \"${title ?: UNTITLED}\". It is back in your chats.")
        }
        val message = body?.str("message")
        return when {
            message != null -> Restore(false, said = DesktopWrite.asSentence(message))
            code == 404 -> Restore(false, said = RESTORE_OLD_PC)
            else -> Restore(false, said = RESTORE_REFUSED)
        }
    }

    // --------------------------------------------------------- delete ---

    /**
     * What every delete dialog says stays (the second chat audit, 2026-09-28) -
     * the desktop's words. Declared here because [DELETE_WAITING] (the carded
     * delete, F6) says the same sentence, and a const cannot refer forward in
     * Kotlin: one string, so the phone's confirm, the PC's card and the
     * desktop's dialog cannot drift apart.
     */
    const val DELETE_STAYS = "Facts Atlas learned stay. Copies in older backups stay until they age out."

    /** Said when the PC answers 404: it is gone either way. */
    const val ALREADY_GONE = "It was not on your PC any more."

    /**
     * Said while the PC is asking first about ONE conversation (F6, 2026-11-03:
     * "Conversation clear is two-phase and per item").
     *
     * Delete became two-phase: the phone asks the PC to clear ONE named
     * conversation (its exact id, never a list and never "all"), and the PC
     * raises ONE approval card naming that conversation, saying it cannot be
     * undone and that the facts Atlas learned from it are KEPT. Nothing is
     * deleted until the owner answers the card. The phone must therefore never
     * read a "waiting" answer as "deleted" - the row stays, and this is what it
     * says - and it is held on a stale link like every other destructive write.
     *
     * [DELETE_STAYS] is the sentence every delete dialog already says stays
     * (it is the second half of [DELETE_CONFIRM]), so the phone and the PC's
     * card cannot disagree about what is kept.
     */
    const val DELETE_WAITING =
        "Waiting for your approval to delete this conversation. ${Approvals.WHERE} " +
            "Nothing is deleted until you do, and $DELETE_STAYS"

    /**
     * [DELETE_WAITING] when the owner also ticked "delete the facts this chat
     * taught". Those facts are NOT forgotten while the delete waits: a waiting
     * answer must not be read as "deleted" (that was the whole defect the
     * two-phase change closes), so they are left alone and the owner is told
     * where to forget them instead of a Forget that would have acted on a chat
     * still on the PC.
     */
    const val DELETE_WAITING_TICKED =
        "Waiting for your approval to delete this conversation. ${Approvals.WHERE} " +
            "Nothing is deleted or forgotten until you do. The facts you ticked are forgotten " +
            "with the chat."

    /**
     * Said when the card about one conversation has left the queue and the
     * list, read again from the PC, still holds it: the answer was no (or the
     * delete failed), and nothing was removed on the phone either.
     */
    const val CARD_ANSWERED_KEPT =
        "Not deleted. The card was answered and this conversation is still on your PC."

    /**
     * Said when the card about one conversation has been answered and the list,
     * read again from the PC, no longer holds it. The reading list is the
     * proof; the phone never says this before the PC's own list says so.
     */
    const val CARD_ANSWERED_GONE = "Deleted from your PC. $DELETE_STAYS"

    /**
     * [CARD_ANSWERED_GONE] when the owner had also ticked facts to forget. The
     * PC's card says those facts are kept, and this phone does not forget them
     * behind its back, so the sentence says what really happened and where the
     * forgetting is done.
     */
    const val CARD_ANSWERED_GONE_TICKED =
        "Deleted from your PC. Your PC forgets the facts you ticked with it; Memory shows what " +
            "is left."

    /**
     * A 404 with no `ok` in the body: this PC's Atlas has no carded clear
     * route yet (an older backend). NOTHING was deleted, and the phone does
     * not fall back to the uncarded route - rule 4, the app never
     * auto-approves anything.
     */
    const val CLEAR_OLD_PC =
        "Nothing was deleted: your PC's Atlas is older than this app, so it cannot ask first. " +
            "Update the backend on the PC with apply-patches.ps1, then try Delete again."

    /**
     * What `POST /api/conversations/clear` answered: whether the conversation
     * is gone from the PC now, whether the PC is asking first about it, and
     * the sentence to show. [waiting] and [gone] are never both true.
     */
    data class Delete(val gone: Boolean, val waiting: Boolean, val said: String)

    /**
     * Reads one delete answer ([Delete]) from the carded route
     * (`jarvis_self_portrait.clear_request`).
     *
     * The shapes it accepts, in order:
     * - 404: gone either way (the route re-read the id and it is not there).
     *   Checked before the body because a newer PC may explain a 404 in
     *   `ok: false`.
     * - `ok: false`: the PC said no, in its own words - a `400` (not exactly
     *   `{"id"}`), `409` (another clear card is already waiting), `423` (App
     *   lock or the memory lists are hidden), `503` (no chat history, the gate
     *   failed, or the card could not be raised) - and nothing was deleted.
     * - a waiting answer - 202, `waiting: true` or `asking: true`, the three
     *   spellings this backend's two-phase routes use: the card is up and
     *   nothing has been deleted yet ([DELETE_WAITING]).
     * - any other 2xx: the PC says it deleted it, with its `message` when it
     *   sent one. The carded route has no such answer today; the branch is
     *   kept so an unknown success can never be read as a refusal.
     * - anything else: not deleted, and why in words from the PC when it says.
     *
     * A 404 with NO `ok` body never reaches here: it is a PC without the route
     * ([CLEAR_OLD_PC]), and the runtime reads it as such.
     *
     * Pure, so `ConversationClearTest` drives every shape on a plain JVM.
     */
    fun deleteReply(code: Int, body: JsonObject?): Delete {
        if (code == 404) return Delete(gone = true, waiting = false, said = ALREADY_GONE)
        val error = body?.str("error") ?: body?.str("reason")
        if (body?.flag("ok") == false) {
            return Delete(
                gone = false,
                waiting = false,
                said = "Not deleted. " +
                    (error?.let { DesktopWrite.asSentence(it) } ?: "Your PC said no, without a reason."),
            )
        }
        if (code == 202 || body?.flag("waiting") == true || body?.flag("asking") == true) {
            return Delete(gone = false, waiting = true, said = DELETE_WAITING)
        }
        return when {
            code in 200..299 -> Delete(
                gone = true,
                waiting = false,
                said = body?.str("message")?.let { DesktopWrite.asSentence(it) } ?: "Deleted from your PC.",
            )
            code == 401 || code == 403 ->
                Delete(false, false, "Not deleted. Your PC refused the pairing token.")
            else -> Delete(
                gone = false,
                waiting = false,
                said = "Not deleted. Your PC answered $code." +
                    (error?.let { " " + DesktopWrite.asSentence(it) } ?: ""),
            )
        }
    }

    /**
     * After a 2xx from a delete route: whether it is gone, and what to say.
     * `ok: false` is the PC saying no, in its own words.
     *
     * Kept for the calls that only have the body (the old cardless shape);
     * [deleteReply] is what the runtime uses, because it also reads the status
     * code and so can see a 202 waiting answer that must NOT count as deleted.
     */
    fun deleteSaid(body: JsonObject): Pair<Boolean, String> =
        deleteReply(200, body).let { it.gone to it.said }

    // ------------------------------------------------------ keep days ---

    fun keepLabel(days: Int): String = when (days) {
        0 -> "Never"
        365 -> "1 year"
        else -> "$days days"
    }

    /**
     * Whether choosing [to] deletes something now, and so asks first: any
     * limit, when there was none or a longer one. Going back to "Never", or to
     * a longer limit, deletes nothing.
     */
    fun keepNeedsConfirm(from: Int?, to: Int): Boolean =
        to != 0 && (from == null || from == 0 || to < from)

    fun keepConfirm(to: Int): String =
        "Delete every conversation older than ${keepLabel(to).lowercase(Locale.US)} from your PC now, " +
            "and from then on? This cannot be undone. $DELETE_STAYS"

    /**
     * What to say after a `keep_days` change. The PC's own sentence first;
     * else its count of deleted conversations, when it sends one as
     * `deleted`; else a plain "done".
     */
    fun keepSaid(days: Int, body: JsonObject?): String {
        body?.str("message")?.let { return DesktopWrite.asSentence(it) }
        val deleted = body?.whole("deleted")
        val kept = if (days == 0) {
            "Conversations are kept until you delete them."
        } else {
            "Conversations older than ${keepLabel(days).lowercase(Locale.US)} are deleted."
        }
        return when (deleted) {
            null -> "Done. $kept"
            0L -> "Done. $kept None were old enough to delete now."
            1L -> "Done. $kept 1 conversation was deleted now."
            else -> "Done. $kept $deleted conversations were deleted now."
        }
    }

    // --------------------------------------------------------- showing ---

    private val TIME = DateTimeFormatter.ofPattern("HH:mm")
    // With the weekday, so "Tuesday's chat" can be found (ease-of-use audit #7).
    private val DAY = DateTimeFormatter.ofPattern("EEE d MMM", Locale.US)
    private val DAY_YEAR = DateTimeFormatter.ofPattern("EEE d MMM yyyy", Locale.US)

    /** "Today 14:05", "Yesterday 09:12", "Sat 12 Sep 18:30", "Fri 3 Jan 2025". */
    fun whenLine(epochSeconds: Long?, zone: ZoneId, today: LocalDate): String {
        if (epochSeconds == null) return "When unknown"
        val at = Instant.ofEpochSecond(epochSeconds).atZone(zone)
        val day = at.toLocalDate()
        val clock = TIME.format(at)
        return when {
            day == today -> "Today $clock"
            day == today.minusDays(1) -> "Yesterday $clock"
            day.year == today.year -> "${DAY.format(at)} $clock"
            else -> DAY_YEAR.format(at)
        }
    }

    /** The small line under a row's title: when, where, and its marks, in words - a
     *  Live session's length and start first ("Live · 12 min · Today 14:05"). */
    fun rowLine(row: Summary, zone: ZoneId, today: LocalDate): String = listOfNotNull(
        if (row.kind == "live") {
            liveLine(row.started, row.updated, zone, today)
        } else {
            whenLine(row.updated ?: row.started, zone, today)
        },
        deviceWord(row.device),
        row.turns?.let { messagesWords(it) },
    ).joinToString(" · ")

    // ------------------------------------------- the chat audit (2026-09-28) ---
    //
    // The owner's decisions "History marks Live sessions" and "Chats, after
    // the chat audit" (CLAUDE.md). The words are the desktop's
    // (history-view.js, chat-history.js), word for word: both apps' tests
    // read tools/gen_history_cases.py's contract/history-cases.json.

    /** The kinds of conversation the PC keeps (`jarvis_chat_log.KINDS`). */
    val KINDS = listOf("chat", "live", "support", "chatbot", "compare")

    /** The kinds "Continue this chat" may carry on (`jarvis_chat_log.CONTINUABLE`). */
    val CONTINUABLE = listOf("chat", "live")

    fun kindOf(raw: String?): String = if (raw in KINDS) raw!! else "chat"

    /** The tag on a row of a kind that is not an ordinary chat. A Live session's is its line. */
    val KIND_TAG = mapOf(
        "chat" to "", "live" to "Live", "support" to "Support chat",
        "chatbot" to "Chat with an AI", "compare" to "Comparison",
    )

    val KIND_TITLE = mapOf(
        "chat" to "",
        "live" to "An Atlas Live session: its words and times, never the sound.",
        "support" to "The record of a customer-support chat Atlas had for you. Read-only.",
        "chatbot" to "A conversation Atlas had with another AI for you. Its replies are outside text: " +
            "never learned from, never read aloud. Read-only.",
        "compare" to "Several AIs asked the same question, and the summary. Their replies are outside " +
            "text: never learned from, never read aloud. Read-only.",
    )

    const val FILTER_LABEL = "Show"

    /** "Show": "" is every kind. */
    val FILTERS = listOf(
        "" to "All chats", "chat" to "Just chats", "live" to "Live only",
        "support" to "Support chats", "chatbot" to "Chats with other AIs", "compare" to "Comparisons",
    )

    const val FILTER_NONE = "No conversations of that kind are kept."

    // ---- One filter row, and the one Filters sheet behind it (the owner's
    // choice of 2026-10-30: "Tuck the rare ones behind one Filters button").
    //
    // History used to draw three chip rows: the kinds, the tags and Untagged,
    // and the same tags again in a second wrapping line. Now the tags stay on
    // one scrolling row and EVERYTHING rare - the kinds, the Archived view,
    // the full tag list, the Tags editor and "Forget a time frame…" - lives in
    // one sheet opened by the button at the end of that row. The filters
    // themselves are unchanged and still combine exactly as they did; only
    // where they are drawn moved.

    /** The button at the end of History's one filter row, and the sheet's title. */
    const val FILTERS_TITLE = "Filters"

    /** One line under the sheet's title: it narrows, and it combines, as before. */
    const val FILTERS_SUBTITLE = "Narrow the list. These combine, exactly as they always did."

    /** The sheet's heading over the conversation kinds. */
    const val FILTERS_KIND = "Conversation type"

    /** The sheet's heading over the tags (the owner's projects) and Untagged. */
    const val FILTERS_PROJECTS = "Projects and tags"

    /**
     * How many of the sheet's filters are on: the conversation kind, the tag
     * (or Untagged) and the Archived view. The button's dot is this zero/not
     * zero, and TalkBack is told the number. A view choice only - nothing is
     * sent and nothing is stored by asking.
     */
    fun filtersActive(kind: String, tag: String, archived: Boolean): Int =
        (if (kind.isNotEmpty()) 1 else 0) +
            (if (tag.isNotEmpty()) 1 else 0) +
            (if (archived) 1 else 0)

    /** "Filters", or "Filters, 2 chosen" - the button's name for TalkBack. */
    fun filtersTitle(active: Int): String =
        if (active == 0) FILTERS_TITLE else "$FILTERS_TITLE, $active chosen"

    /** Who wrote each line of a kept chatbot conversation or comparison (role "chatbot"). */
    val CHATBOT_WHO = mapOf(
        "chatbot_jarvis" to "Sent by Atlas",
        "chatbot_reply" to "The other AI (outside text)",
        "chatbot_note" to "Note",
        "chatbot_summary" to "Summary (outside text)",
    )

    fun chatbotWho(provenance: String?): String =
        CHATBOT_WHO[provenance] ?: CHATBOT_WHO.getValue("chatbot_note")

    const val CONTINUE = "Continue this chat"
    const val CONTINUE_TITLE = "Carry on this conversation on Home."

    /** The same, when the owner is also ticking facts to forget. */
    const val DELETE_STAYS_TICKED =
        "Facts you did not tick stay. Copies in older backups stay until they age out."

    /** The note under an opened record of outside words, when it is not an ordinary chat. */
    const val TAINT_SUPPORT =
        "This record holds the company's words, which are outside text: Atlas never learns from " +
            "them or acts on them."
    const val TAINT_CHATBOT =
        "This record holds another AI's replies, which are outside text: Atlas never learns from " +
            "them or acts on them."
    /**
     * Said on an opened chat that is the one Home is in (the second chat
     * audit, phone C5): Delete and Continue act on the chat on screen there.
     */
    const val HOME_CHAT_LINE =
        "This is the chat you are in on Home. Deleting it starts a new conversation there."

    /** The "History is on/off" line's button at the top: opens the settings at the bottom. */
    const val STATUS_CHANGE = "Change"
    const val STATUS_CHANGE_TITLE = "Change chat history settings."
    const val SETTINGS_SHOW_TITLE = "Show chat history settings"
    const val SETTINGS_HIDE_TITLE = "Hide chat history settings"

    /** Which note goes above an opened record that read outside text, by its kind. */
    fun taintNote(kind: String): String = when (kind) {
        "support" -> TAINT_SUPPORT
        "chatbot", "compare" -> TAINT_CHATBOT
        else -> TAINT_LINE
    }

    /**
     * Which turns carry "read outside text": the ANSWER that read it, not the
     * owner's own question beside "You" (the second chat audit, the desktop's
     * C1 - the same rule): each user turn that read outside text marks the
     * answer after it, or itself when there is none.
     */
    fun outsideMarks(turns: List<Turn>): Set<Int> {
        val out = mutableSetOf<Int>()
        turns.forEachIndexed { i, t ->
            if (t.role == "user" && t.readOutside) {
                out += if (turns.getOrNull(i + 1)?.role == "assistant") i + 1 else i
            }
        }
        return out
    }

    const val OPEN_IN_HISTORY = "Open in History"
    const val OPEN_IN_HISTORY_TITLE = "Read it, or delete it, in History."

    /**
     * Home's one-tap way into History (the owner's request of 2026-10-29: "i
     * want the chat history accessible directly from the jarvis hud on desktop,
     * and one click from the android jarvis app"). It sits on Home's status
     * line - the one row no size, menu or setting hides - and it says nothing
     * about any chat, so it stays while the memory lists are hidden too;
     * History itself hides its list until Show is confirmed.
     */
    const val HOME_ENTRY = "History"
    const val HOME_ENTRY_TITLE = "Chat history, kept on your PC"

    /** What an opened chat says about the facts it taught (section 79): read only. */
    fun chatFactsTaught(n: Int): String = when {
        n <= 0 -> "Atlas is not using any fact it learned from this chat."
        n == 1 -> "Atlas learned 1 fact from this chat, and still uses it:"
        else -> "Atlas learned $n facts from this chat, and still uses them:"
    }

    fun chatFactsTaughtHidden(n: Int): String =
        "Atlas learned $n ${if (n == 1) "fact" else "facts"} from this chat. " +
            "Your memory lists are hidden, so they are not shown here."

    /** Why a kind cannot be continued - jarvis_chat_log.CONTINUE_WHY, for an older PC. */
    val CONTINUE_WHY = mapOf(
        "support" to "A customer-support record can't be continued: it is the company's words and " +
            "what was sent in your name, kept as your record.",
        "chatbot" to "A chat with another AI can't be continued here: its replies are outside text, " +
            "not a conversation with Atlas.",
        "compare" to "A comparison can't be continued here: its replies are outside text, not a " +
            "conversation with Atlas.",
    )

    const val COPY = "Copy"
    const val COPY_TITLE = "Copy this answer."

    /** The whole chat on the clipboard - the desktop's "Copy transcript" words and shape. */
    const val COPY_ALL = "Copy transcript"
    const val COPIED_ALL = "Copied"

    fun transcriptText(turns: List<Turn>): String =
        turns.filter { it.text.isNotBlank() }.joinToString("\n\n") { turn ->
            val who = when (turn.role) {
                "user" -> "You"
                "assistant" -> "Atlas"
                "" -> "Turn"
                else -> turn.role.replaceFirstChar { it.uppercase() }
            }
            "$who: ${turn.text}"
        }
    const val COPIED = "Copied."
    const val FORGET_RANGE_LINK = "Forget a time frame…"
    const val FORGET_RANGE_LINK_TITLE = "Forget what Atlas learned, and delete chats, from some days."
    const val DELETE_SUPPORT =
        "This is the record of a customer-support chat - what the company said and what was sent in " +
            "your name. Delete it anyway?"
    const val KEEP_SUPPORT_NOTE =
        "Customer-support chat records are not deleted by this - delete one yourself in History if " +
            "you want it gone."
    const val NO_TITLE = "(no title)"
    const val HISTORY_SETTINGS = "History settings"
    const val HISTORY_SETTINGS_TITLE = "Keep chat history on this PC, and how long."

    /** "1 message", "12 messages" - never "turns". */
    fun messagesWords(n: Int): String = if (n == 1) "1 message" else "${n.coerceAtLeast(0)} messages"

    /** A Live session's line: "Live · 12 min · Today 14:05". */
    fun liveLine(started: Long?, updated: Long?, zone: ZoneId, today: LocalDate): String {
        val secs = if (started != null && updated != null) (updated - started).coerceAtLeast(0) else 0
        val length = if (secs < 60) "under 1 min" else "${Math.round(secs / 60.0)} min"
        return "Live · $length · ${whenLine(started ?: updated, zone, today)}"
    }

    private val HEADING = Regex("(?m)^\\s{0,3}#{1,6}\\s+")
    private val BULLET = Regex("(?m)^(\\s*)[-*+]\\s+")
    private val BOLD = Regex("\\*\\*(.+?)\\*\\*", RegexOption.DOT_MATCHES_ALL)
    private val BOLD_U = Regex("__(.+?)__", RegexOption.DOT_MATCHES_ALL)
    private val ITALIC = Regex("(?<![\\w*])\\*(?!\\s)(.+?)(?<!\\s)\\*(?![\\w*])")
    private val CODE = Regex("`([^`\\n]+)`")
    private val FENCE = Regex("(?m)^\\s*```[^\\n]*$\\n?")

    /**
     * An answer as plain text for History: headings, bold, italics, code
     * marks and list markers taken off (a bullet becomes "• "), so an old
     * answer does not show "**" and "#" (the chat audit, 2026-09-28). The
     * desktop draws the same answer with its markdown renderer instead.
     */
    fun plainAnswer(text: String): String {
        var out = text
        out = HEADING.replace(out, "")
        out = BULLET.replace(out) { m -> m.groupValues[1] + "• " }
        out = BOLD.replace(out) { it.groupValues[1] }
        out = BOLD_U.replace(out) { it.groupValues[1] }
        out = ITALIC.replace(out) { it.groupValues[1] }
        out = CODE.replace(out) { it.groupValues[1] }
        out = FENCE.replace(out, "")
        return out
    }

    // ------------------------------------- which chat a fact came from ---

    const val FACT_CHAT_PATH = "/api/memory/fact-chat"

    fun factChatPath(id: Long): String? = if (id > 0) "$FACT_CHAT_PATH?id=$id" else null

    /** The chat a fact came from: its id, title, last change and kind. */
    data class FactChat(val id: String, val title: String?, val updated: Long?, val kind: String = "chat")

    /**
     * `GET /api/memory/fact-chat`: [Pair.first] false from a PC that cannot
     * say; [Pair.second] the chat, or null when none is on record.
     */
    fun factChat(body: JsonObject): Pair<Boolean, FactChat?> {
        val c = body["conversation"] as? JsonObject ?: return true to null
        val id = c.str("id") ?: return true to null
        return true to FactChat(id, c.str("title"), c.whole("updated"), kindOf(c.str("kind")))
    }

    /**
     * Which app a conversation was had in. The same words as the desktop's
     * History (one wording for both apps, fit audit 2026-09-24); a device
     * the PC did not name - or an older PC that sends none - is "unknown",
     * never left out.
     */
    fun deviceWord(device: String?): String = when (device) {
        "phone" -> "phone"
        "desktop" -> "PC"
        "hud" -> "HUD"
        else -> "unknown"
    }

    /**
     * The quiet mark on a user turn whose words were not the owner's own
     * typing or voice, or null for those two. Anything else - "unknown", a
     * tag this phone does not know, or no tag at all - is "not known where
     * from": never silence, because silence would read as "you typed it".
     * The same words as the desktop's History.
     */
    /**
     * Who wrote each line of a customer-support chat's record (role
     * "support"; "Chat with customer support for me"). The desktop's words
     * too (history-view.js SUPPORT_WHO).
     */
    val SUPPORT_WHO = mapOf(
        "support_company" to "The company (outside text)",
        "support_jarvis" to "Sent by Atlas in your name",
        "support_owner" to "You",
        "support_note" to "Note",
    )

    fun supportWho(provenance: String?): String =
        SUPPORT_WHO[provenance] ?: SUPPORT_WHO.getValue("support_note")

    fun provenanceMark(provenance: String?): String? = when (provenance) {
        Provenance.TYPED, Provenance.VOICE -> null
        Provenance.SHARED -> "shared from another app"
        Provenance.PASTED -> "pasted"
        "clipboard" -> "from clipboard"
        Provenance.PICTURE_CAPTION -> "sent with a picture"
        Provenance.SUGGESTION -> "written by the prompt coach"
        "voice_unverified" -> "said aloud, but not confirmed by this PC"
        else -> UNKNOWN_MARK
    }

    /**
     * Under a question whose answer the PC did not keep (`answer_kept: false`):
     * a cloud model's answer, or one that did not finish. The PC does not say
     * which, so neither does this. The same sentence as the desktop's.
     */
    const val NOT_KEPT_LINE = "Atlas's answer to this was not kept: it came from a cloud model, or it did not finish."

    const val UNKNOWN_MARK = "not known where from"
    const val VOICE_MARK = "voice"
    const val TAINT_MARK = "read outside text"

    /** Said once above a tainted transcript. The same sentence as the desktop's. */
    const val TAINT_LINE =
        "In this conversation Atlas read text that did not come from you - a web page, a file, " +
            "an email or another tool's output - from the marked message on."

    // ------------------------------------------- facts this chat taught ---
    //
    // Deleting a chat offers to forget the facts it taught (docs/JARVIS-API.md
    // section 79, the owner's choice of 2026-09-28). The desktop's
    // history-view.js says the same words (tests/history.mjs checks). NONE is
    // ticked to start with - deleting a chat never widens into forgetting by
    // itself - and each ticked fact is then forgotten through the ordinary
    // Forget, ONE fact per call (JarvisRuntime.forgetAutoFact). There is no
    // list form of Forget.

    const val FACTS_PATH = "/api/memory/conversation-facts"

    /** One fact the chat taught: its id and its words, as the PC keeps them. */
    data class TaughtFact(val id: Long, val text: String)

    /**
     * The PC's answer, read. [available] false: an older PC that cannot say
     * (404/501) - Delete then asks exactly as it always did. [hiddenCount]:
     * facts the PC held back while the memory lists are hidden.
     */
    data class Taught(val available: Boolean, val facts: List<TaughtFact>, val hiddenCount: Int = 0)

    private val CONVERSATION_ID = Regex("[A-Za-z0-9_-]{8,64}")

    /** `GET /api/memory/conversation-facts?conversation_id=`, or null for anything
     *  that is not a conversation id (JARVIS-API 18.1) - nothing is sent. */
    fun factsPath(conversationId: String): String? =
        if (CONVERSATION_ID.matches(conversationId)) "$FACTS_PATH?conversation_id=$conversationId" else null

    /** The facts in a 2xx answer - each a whole-number id above 0 with words. */
    fun taught(body: JsonObject): Taught {
        val facts = (body["facts"] as? JsonArray).orEmpty().mapNotNull { v ->
            val o = v as? JsonObject ?: return@mapNotNull null
            val id = o.whole("id") ?: return@mapNotNull null
            val words = o.str("text")?.trim().orEmpty()
            if (id <= 0 || words.isEmpty()) null else TaughtFact(id, words)
        }
        val hidden = if (body.flag("hidden") == true) (body.whole("hidden_count") ?: 0L).toInt() else 0
        return Taught(available = true, facts = facts, hiddenCount = hidden.coerceAtLeast(0))
    }

    /** Above the list, with how many facts the chat taught. */
    fun chatFactsIntro(n: Int): String = if (n == 1) {
        "Atlas learned 1 fact from this chat. It is kept unless you tick it - a ticked fact is forgotten, like Forget in the Brain."
    } else {
        "Atlas learned $n facts from this chat. They are kept unless you tick them - each ticked fact is forgotten, like Forget in the Brain."
    }

    /** While the memory lists are hidden: not shown, and kept. */
    fun chatFactsHiddenLine(n: Int): String =
        "Atlas learned $n ${if (n == 1) "fact" else "facts"} from this chat. " +
            "Your memory lists are hidden, so they are kept. To forget any, show the memory lists first."

    /** The Delete button's words, with how many ticked facts go with it. */
    fun deleteChatButton(n: Int): String =
        if (n <= 0) "Delete the chat" else "Delete the chat and forget $n ${if (n == 1) "fact" else "facts"}"

    /** The "are you sure?" line above Yes, with how many ticked facts go. */
    fun deleteAndForgetConfirm(n: Int): String = if (n <= 0) {
        "Delete this conversation from your PC? This cannot be undone. $DELETE_STAYS"
    } else {
        "Delete this conversation and forget $n ${if (n == 1) "fact" else "facts"}? The chat cannot be " +
            "brought back. A forgotten fact is not used again; it stays in Atlas's history until you erase its words. " +
            DELETE_STAYS_TICKED
    }

    /** What happened, in one sentence: [chatSaid] is the delete's own sentence. */
    fun deleteDoneWords(chatSaid: String, forgot: Int, failed: Int): String {
        val done = if (forgot > 0) " Forgot $forgot ${if (forgot == 1) "fact" else "facts"}." else ""
        val bad = if (failed > 0) {
            " $failed ${if (failed == 1) "fact" else "facts"} could not be forgotten - try Forget on " +
                "${if (failed == 1) "it" else "them"} in the Brain."
        } else ""
        return chatSaid + done + bad
    }

    /** Why the phone could not do something with History - in the PC's words when there are some. */
    fun failure(e: ApiError): String? = when (e) {
        ApiError.NotFound -> "That is not on your PC any more, or this PC's Atlas has no chat history yet."
        ApiError.NotAvailable -> "Chat history is not running on your PC right now."
        else -> null
    }
}
