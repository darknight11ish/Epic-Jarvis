package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.longOrNull

/**
 * The Notes editor, from the phone - the desktop's four routes
 * (`.dsh-scratch/NOTES-EDITOR-2026-10-31/CONTRACT.md`; the backend half is
 * `jarvis_notes_edit.py`):
 *
 * - `GET /api/notes/list?q=` - every `.md`/`.txt` note in the owner's Obsidian
 *   vault: path, title, size and mtime, newest first, at most 2,000 rows and
 *   `truncated: true` when there were more. Never note text.
 * - `GET /api/notes/read?path=` - one note's text, its sha256, size and mtime.
 * - `POST /api/notes/save` - the text, the path, and the sha256 the edit
 *   started from. The desktop raises ONE existing approval card
 *   (`edit_vault_note`, tier `ask`) and answers `waiting`; the write happens
 *   only after the owner approves it. A denied card writes nothing; a hash
 *   that no longer matches answers `conflict` and writes nothing.
 * - `GET /api/notes/save?id=` - how that save ended: `waiting`, `saved`,
 *   `denied` or `failed`, with the desktop's own plain sentence.
 *
 * The phone NEVER approves anything itself (`CLAUDE.md` rule 4): this object
 * only reads the desktop's answers and says them. Every sentence shown comes
 * from the PC's answer where the PC gave one; the fallbacks here follow the
 * shape note filing and the wiki builder already use ([Approvals.WHERE] for a
 * waiting card).
 *
 * Pure, no Android: `NotesContractTest`.
 */
object Notes {
    const val LIST_PATH = "/api/notes/list"
    const val READ_PATH = "/api/notes/read"
    const val SAVE_PATH = "/api/notes/save"

    /**
     * Rename and move ONE note, with its links kept (JARVIS-API section 170.10,
     * the PC's `jarvis_notes_edit.py`). Each raises the PC's ONE
     * `edit_vault_note` card and answers `waiting` with a job id; the change
     * route says how it ended. Added to the phone on 2026-12-01 (parity: the
     * desktop's Notes plate had both since 2026-10-31).
     */
    const val RENAME_PATH = "/api/notes/rename"
    const val MOVE_PATH = "/api/notes/move"
    const val CHANGE_PATH = "/api/notes/change"

    /** The PC's own limit on a new note name (section 170.10). */
    const val MAX_NAME = 120

    /** Ask about a save every two seconds - the note-filing card's own rate. */
    const val POLL_MS = 2_000L

    /** A little over the PC gate's own 180-second approval timeout. */
    const val GIVE_UP_MS = 200_000L

    /** Over this a note is refused with 413, by the contract. */
    const val MAX_BYTES = 2L * 1024L * 1024L

    /** The most rows an answer may carry before it says `truncated`. */
    const val MAX_LISTED = 2_000

    /** The search text is bounded; longer than this is cut, not sent whole. */
    const val MAX_QUERY = 200

    /** Why Save is greyed while the link is stale (the same rule as [Wiki.STALE]). */
    const val STALE =
        "Not connected to the desktop, so saving waits until the link is back. " +
            "You can read what is already open; nothing is written."

    /** One row of the list. [mtime] is the PC's epoch seconds, as the contract sends it. */
    data class Note(val path: String, val title: String, val size: Long, val mtime: Double)

    /** `GET /api/notes/list`'s answer. */
    data class View(
        /** The vault folder, for display only - the phone never builds a path from it. */
        val root: String,
        val count: Int,
        val notes: List<Note>,
        val truncated: Boolean,
    )

    /** `GET /api/notes/read`'s answer. */
    data class Text(val path: String, val text: String, val sha256: String, val size: Long, val mtime: Double)

    /**
     * What to show for one save answer. [final] means no more polling; [saved]
     * is only true when the desktop said the note really was written;
     * [conflict] means nothing was written and the note changed under the edit.
     */
    data class Said(
        val text: String,
        val final: Boolean,
        val saved: Boolean,
        val conflict: Boolean = false,
        /** The note's sha256 after a save (or its current one after a conflict). */
        val sha256: String? = null,
    )

    private fun JsonObject.str(key: String): String? =
        (this[key] as? JsonPrimitive)?.contentOrNull?.trim()?.takeIf { it.isNotEmpty() }

    private fun JsonObject.long(key: String): Long =
        (this[key] as? JsonPrimitive)?.longOrNull ?: (this[key] as? JsonPrimitive)?.doubleOrNull?.toLong() ?: 0L

    private fun JsonObject.double(key: String): Double =
        (this[key] as? JsonPrimitive)?.doubleOrNull ?: 0.0

    /** `/api/notes/list`, with the search text when there is one. */
    fun listPath(query: String): String {
        val q = query.trim().take(MAX_QUERY)
        if (q.isEmpty()) return LIST_PATH
        return LIST_PATH + "?q=" + java.net.URLEncoder.encode(q, "UTF-8")
    }

    /** `/api/notes/read` for one vault-relative path. */
    fun readPath(path: String): String =
        READ_PATH + "?path=" + java.net.URLEncoder.encode(path, "UTF-8")

    /** `/api/notes/save` for one job id - the same route, no body. */
    fun statusPath(id: String): String =
        SAVE_PATH + "?id=" + java.net.URLEncoder.encode(id, "UTF-8")

    /**
     * The save body: the path, the whole text, and the hash the edit started
     * from. Null only when no path was named - an EMPTY note is a real note
     * and must be savable, so an empty [text] is not refused here.
     */
    fun saveBody(path: String, text: String, expectedSha256: String): String? {
        val p = path.trim()
        if (p.isEmpty()) return null
        val pathJson = JarvisApi.quote(p)
        val textJson = JarvisApi.quote(text)
        val shaJson = JarvisApi.quote(expectedSha256.trim())
        return """{"path":$pathJson,"text":$textJson,"expected_sha256":$shaJson}"""
    }

    /** `/api/notes/change` for one rename/move job id. */
    fun changeStatusPath(id: String): String =
        CHANGE_PATH + "?id=" + java.net.URLEncoder.encode(id, "UTF-8")

    /**
     * Why a new name cannot be sent, in words - or null when it may be. The PC
     * checks all of this again; this only saves a card that would be refused.
     */
    fun nameProblem(name: String): String? {
        val n = name.trim()
        return when {
            n.isEmpty() -> "Type the new name first."
            n.length > MAX_NAME -> "That name is longer than $MAX_NAME characters."
            n.startsWith(".") -> "A note name cannot start with a dot."
            n.any { it in "/\\:*?\"<>|" } || n.contains("..") ->
                "A note name cannot contain / \\ : * ? \" < > | or two dots."
            else -> null
        }
    }

    /** The rename body: the note's path and its new name (no folder, no extension needed). */
    fun renameBody(path: String, title: String): String? {
        val p = path.trim()
        val t = title.trim()
        if (p.isEmpty() || nameProblem(t) != null) return null
        return """{"path":${JarvisApi.quote(p)},"title":${JarvisApi.quote(t)}}"""
    }

    /**
     * The move body. [createFolder] is sent as exactly true only when the owner
     * ticked it - the PC never makes a folder otherwise.
     */
    fun moveBody(path: String, folder: String, createFolder: Boolean): String? {
        val p = path.trim()
        val f = folder.trim().trim('/')
        if (p.isEmpty() || f.isEmpty() || f.contains("..")) return null
        val create = if (createFolder) "true" else "false"
        return "{\"path\":" + JarvisApi.quote(p) + ",\"folder\":" + JarvisApi.quote(f) +
            ",\"create_folder\":" + create + "}"
    }

    /**
     * The folders a list answer PROVES exist: every parent folder of a listed
     * note, sorted, the vault's top level left out. The phone never invents one.
     */
    fun foldersOf(notes: List<Note>): List<String> =
        notes.mapNotNull { n ->
            val p = n.path.replace('\\', '/')
            p.substringBeforeLast('/', "").takeIf { it.isNotEmpty() }
        }.flatMap { f ->
            val parts = f.split('/')
            (1..parts.size).map { parts.take(it).joinToString("/") }
        }.distinct().sorted()

    /**
     * What to show for one rename/move answer - the POST's first answer or a
     * `GET /api/notes/change?id=` poll. The PC's own `message` wins, as in
     * [describe]; the fixed lines name a rename/move, not a save.
     */
    fun describeChange(answer: JsonObject): Said {
        val said = answer.str("message")
        val error = answer.str("error")?.let(::asSentence)
        return when (answer.str("state")) {
            "waiting" -> Said(
                said ?: "Waiting for your approval. ${Approvals.WHERE} Nothing changes until you do.",
                final = false,
                saved = false,
            )
            "saved" -> Said(said ?: "Done. Links to it were kept working.", final = true, saved = true)
            "denied" -> Said(
                said ?: "The card was denied, so nothing was renamed or moved.",
                final = true,
                saved = false,
            )
            else -> Said(
                error ?: said ?: "Not changed. The note is where it was.",
                final = true,
                saved = false,
            )
        }
    }

    /** The new path a finished rename/move answered, when it said one. */
    fun changedTo(answer: JsonObject): String? = answer.str("target")

    /** Reads the list answer. A note without a path is skipped, never invented. */
    fun view(answer: JsonObject): View {
        val notes = (answer["notes"] as? JsonArray).orEmpty().mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            val path = o.str("path") ?: return@mapNotNull null
            Note(
                path = path,
                title = o.str("title") ?: titleOf(path),
                size = o.long("size"),
                mtime = o.double("mtime"),
            )
        }
        return View(
            root = answer.str("root").orEmpty(),
            // `count` is the number the answer carries; the array is what is
            // drawn, so a missing count falls back to the rows really sent.
            count = (answer["count"] as? JsonPrimitive)?.intOrNull ?: notes.size,
            notes = notes,
            truncated = (answer["truncated"] as? JsonPrimitive)?.booleanOrNull == true,
        )
    }

    /** Reads one note's answer, or null when it did not carry the three things a note needs. */
    fun readNote(answer: JsonObject): Text? {
        val path = answer.str("path") ?: return null
        val text = (answer["text"] as? JsonPrimitive)?.contentOrNull ?: return null
        val sha = answer.str("sha256") ?: return null
        return Text(
            path = path,
            text = text,
            sha256 = sha,
            size = answer.long("size"),
            mtime = answer.double("mtime"),
        )
    }

    /** A path's name, extension dropped, as the last-resort title. */
    fun titleOf(path: String): String =
        path.substringAfterLast('/').substringAfterLast('\\').removeSuffix(".md").removeSuffix(".txt")

    /** "812 B" / "12 KB" for a list row; never a false precision. */
    fun sizeLabel(bytes: Long): String = when {
        bytes < 0 -> ""
        bytes < 1024 -> "$bytes B"
        bytes < 1024 * 1024 -> "${bytes / 1024} KB"
        else -> "${bytes / (1024 * 1024)} MB"
    }

    /** The desktop's `error` strings are lower-case fragments; shown as a sentence. */
    private fun asSentence(s: String): String =
        s.replaceFirstChar { it.uppercase() }.let { if (it.last() in ".!?") it else "$it." }

    fun jobId(answer: JsonObject): String? = answer.str("id")

    /**
     * What to show for one save answer - the POST's first answer, or any
     * `GET /api/notes/save?id=` poll. The PC's own `message` wins; without one
     * its `error` fragment is shown as a sentence; only then a fixed line.
     *
     * The `waiting` fallback says the card is on the PC or Home, exactly where
     * the phone raises every other card ([Approvals.WHERE]); the design's
     * minute-level countdown lives on that card's own UI, not in this line.
     */
    fun describe(answer: JsonObject): Said {
        val said = answer.str("message")
        val error = answer.str("error")?.let(::asSentence)
        val sha = answer.str("sha256") ?: answer.str("current_sha256")
        return when (answer.str("state")) {
            "waiting" -> Said(
                said ?: "Waiting for your approval to save this note. ${Approvals.WHERE} Nothing is written until you do.",
                final = false,
                saved = false,
            )
            "saved" -> Said(said ?: "Saved.", final = true, saved = true, sha256 = sha)
            "denied" -> Said(
                said ?: "The card was denied, so this note was not saved. It is unchanged.",
                final = true,
                saved = false,
            )
            "failed" -> Said(
                said ?: error ?: "Not saved. The note is unchanged.",
                final = true,
                saved = false,
            )
            "conflict" -> Said(
                said ?: "This note changed on your PC since you opened it, so nothing was written. " +
                    "Reload it to get the newer version.",
                final = true,
                saved = false,
                conflict = true,
                sha256 = sha,
            )
            null -> {
                // A refusal answered before any job started (`{"ok": false,
                // "error": ...}`) has no state - shown as its sentence, final.
                if (error != null) {
                    Said(error, final = true, saved = false)
                } else {
                    Said(
                        "The desktop answered, but did not say whether the note was saved. Check it on your PC.",
                        final = true,
                        saved = false,
                    )
                }
            }
            else -> Said(
                error ?: said ?: "The desktop answered, but did not say whether the note was saved. Check it on your PC.",
                final = true,
                saved = false,
            )
        }
    }

    /**
     * Said when the phone stopped following a save that was still waiting. It
     * is not a failure: the card can still be approved on the PC, and the
     * note's own text decides nothing.
     */
    const val GAVE_UP =
        "Still waiting for your approval to save this note. " + Approvals.WHERE + " Nothing is written until you do."

    /** A failed request, in words. `null` means use the generic sentence. */
    fun failure(e: ApiError): String? = when (e) {
        ApiError.NotFound ->
            "This desktop has no notes editor yet - its backend needs the notes-edit plugin " +
                "(run apply-patches.ps1 on the PC). Nothing was changed."
        ApiError.NotAvailable ->
            "Your PC has no Obsidian vault set up yet, so the notes editor has nothing to show. " +
                "Set [notes.obsidian] vault_directory in jarvis-framework.toml (docs/INSTALL.md, Notes)."
        else -> null
    }
}
