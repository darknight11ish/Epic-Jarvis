package com.jarvis.client.net

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.intOrNull

/**
 * "Backups" on the phone: the state of the folder on your PC, and the one
 * control that makes a new backup (the owner's decision of 2026-09-27 for the
 * feature; his question of 2026-10-10 - "a Back up now button on the phone" -
 * answered for real on 2026-10-13; docs/JARVIS-API.md section 45;
 * ui/screens/BackupPlate.kt draws this).
 *
 * WHAT THE PHONE DOES, AND WHERE EVERY PART OF IT HAPPENS. The archive lives
 * on the PC, always: the phone has no view of the PC's disk, so there is
 * nothing here that could hold one. The phone asks (`prepare`), the PC mints
 * this run's one-time recovery code and writes NOTHING yet, the phone shows
 * the code and waits for the owner to say he has kept it, and only then does
 * the phone's finish press (`commit`) make the PC write the file. From
 * 2026-10-24 that press is ONE TAP and is enough - no step on the PC - and the
 * PC binds it to the phone that minted the run (or to itself, when the owner
 * types the code there): another paired device holding the same code is
 * refused. The write still physically happens on the PC, and the residual risk
 * (the "I saved it" tick is a promise by this app, not by the PC) is written
 * down in docs/ARCHITECTURE.md section 8.
 *
 * WHY IT IS TWO CALLS AND NOT ONE, which is the whole safety of the feature.
 * Every backup is locked with its OWN one-time code, the code is stored
 * nowhere, and making a new backup DELETES the oldest of the five kept
 * (`jarvis_backup.KEEP`). So a run whose code never reached the owner would
 * not merely add a file nobody can open - it would push out an older backup
 * whose own code still works. A run that is not finished therefore writes no
 * file at all, and the five already in the folder are untouched. See
 * `jarvis_backup.PREPARE_ROUTE` for the same reasoning on the PC's side.
 *
 * WHAT IS SHOWN, AND WHAT IS NOT. [Status] is read from `GET
 * /api/backup/status`, which answers any paired device: when the last backup
 * was, which folder (its LAST segment - never the whole path, which names the
 * owner's Windows account), how many are kept, and whether the newest file is
 * complete and well formed. It carries no recovery code and never can.
 *
 * THE ONE HONEST LIMIT, drawn on the screen in [CHECK_LIMIT] and never left to
 * be inferred: nothing on the phone can prove a backup OPENS. Only the code
 * opens one and codes are only ever typed on the PC, so a pass here means "the
 * file is complete and well formed", which is the difference between a backup
 * and a copy that was cut short - not "this backup works".
 *
 * THE CODE IS NEVER PERSISTED. It lives in the screen's own state for as long
 * as the run is open, is shown exactly once, and is dropped when the run is
 * finished or the screen is left. It is never written to SharedPreferences,
 * never logged, and never sent anywhere but back to the PC that minted it.
 * [commitBody]'s own comment says why the hyphens come off on the way back.
 *
 * ONE RECOVERY CODE (2026-12-29, `jarvis_backup_auto.py`). Once the owner has
 * set up one code on the PC, every backup opens with that code, so there is
 * nothing to show and nothing to confirm: the same `prepare` call then WRITES
 * the backup and answers with the result ([Asked.Done]). Everything above about
 * two calls is still true for a PC with no such code, or an older PC. What the
 * PC says about it arrives as [OneCode]; setting any of it up stays on the PC.
 *
 * Pure Kotlin, no Android types, so it runs on a plain JVM.
 */
object Backup {
    const val PATH = "/api/backup"
    /** The state of the folder. Read-only, any paired device. */
    const val STATUS_PATH = "/api/backup/status"
    /**
     * Ask for a backup. Any paired device. WRITES NOTHING, unless one recovery
     * code is set up on the PC - then this one call makes the backup.
     */
    const val PREPARE_PATH = "/api/backup/prepare"
    /**
     * Say the code is kept. THIS is the call that writes the file - on the PC.
     * Since the owner's 2026-10-24 decision the phone's finish press may make
     * it; the PC accepts it from the device that MINTED the run or from the PC
     * itself, and refuses any other paired device that holds the same code.
     * The write still happens on the PC's disk by the PC's backend.
     */
    const val COMMIT_PATH = "/api/backup/commit"

    const val TITLE = "Backups"

    /** What this screen is for, said before anything else. */
    const val DETAIL =
        "Your backups live on your PC, in a folder you chose there. This screen shows what " +
            "is in it and asks your PC to make a new one. The file is written on the PC, " +
            "never here."

    /**
     * The recovery code, said BEFORE the owner asks for a backup. Shown again,
     * word for word, beside the code itself.
     */
    const val CODE_WARNING =
        "Every backup is locked with its own recovery code, and Atlas keeps no copy of it. " +
            "Write the code down or save it somewhere safe - if it is lost, that backup can " +
            "never be opened again, and there is no other way in."

    /** Drawn in place of [CODE_WARNING] once one recovery code is set up. */
    const val ONE_CODE_NOTE =
        "Every new backup opens with the one recovery code you set up on your PC. Atlas keeps " +
            "no copy of it, so keep it somewhere safe."

    /** This PC can use one code for every backup, but none is set up yet. */
    const val ONE_CODE_NOT_SET =
        "You can set up one recovery code for every backup on your PC, in Settings, Backups. " +
            "After that this button needs no code."

    /** Where the choices shown on this screen are changed. */
    const val CHANGE_ON_PC = "To change these, use Settings, Backups on your PC."

    /** A backup landed and the PC sent no sentence of its own. */
    const val ONE_CODE_DONE = "Your PC made the backup."

    /**
     * The ask was sent and no answer came back. With one code set up that ask
     * writes the file, so "nothing has changed" could be false.
     */
    const val NO_ANSWER =
        "Your PC did not answer in time, so Atlas cannot say whether the backup was made. " +
            "Tap Refresh in a minute to see."

    /** Drawn under the code, before the run can be finished. */
    const val CODE_NOW =
        "This is the only time this code is ever shown. Nothing is written to your PC until " +
            "you finish - so if you lose the code before saving it, tap Cancel and nothing " +
            "changes."

    /**
     * The button that finishes the run. Its label is TRUE again since the
     * owner's 2026-10-24 decision: pressing it makes the PC write the backup.
     * It went through a spell of saying "Save the code, then finish this on
     * your PC" while the backend refused the phone's commit and only the PC
     * could write; that refusal is gone, so the button says what it does.
     */
    const val COMMIT_LABEL = "I have saved the code - write the backup"

    /** Above that button, and it must be ticked: a code cannot be swept past. */
    const val SAVED_TICK = "I have written this code down somewhere safe"

    const val CANCEL_LABEL = "Cancel - write nothing"

    /**
     * Said once a backup has landed, next to the code that opens it. Since
     * 2026-10-24 this is drawn ONLY after a successful commit - never when the
     * dialog opens, because at that moment nothing has been written and the
     * old screen claimed otherwise (the A0 bug).
     */
    const val DONE_LEAD =
        "Your PC wrote the backup. The code above opens it and nothing else does - it is not " +
            "shown again."

    /**
     * Said while the code dialog is open and the commit has NOT succeeded
     * (2026-10-24). The honest line to draw before the press: nothing exists
     * yet, and the file appears only when the button below is pressed.
     */
    const val NOTHING_WRITTEN_YET =
        "Nothing has been written yet. Your PC writes the backup the moment you press the button " +
            "below - so save this code first: it is the only thing that opens the file."

    /**
     * A backup run is waiting on the PC (2026-10-24). Drawn while
     * `GET /api/backup/status` reports `prepared` and no run is in hand on this
     * screen - the run may even have been started on another of the owner's
     * paired devices, since that read names no device. The write is the PC's
     * own act, so the phone must not claim a backup exists - it says where the
     * file appears, and that nothing has been written yet. A dead run is never
     * drawn this way: the PC hides an expired one from that read.
     */
    const val PREPARED_ELSEWHERE =
        "A backup run is waiting to be finished on your PC. " +
            "Nothing has been written yet."

    /** The state could not be read at all. */
    const val MISSING = "Your PC's Atlas cannot make backups yet - run apply-patches.ps1 on " +
        "the PC."

    /**
     * The folder has been read, but nothing is in it yet.
     */
    const val NOTHING_YET =
        "No backup in the folder yet. \"Back up now\" makes the first one."

    /**
     * `last_backup_at` is null, so the folder holds no usable backup. The older
     * screen said "No backup has been made yet.", which was false whenever the
     * PC's memory had simply been cleared by a restart ([Backup] used to read
     * the PC's memory only). This one reads the folder, so it can say what the
     * folder holds - and says the limit too. The word "folder" is in it on
     * purpose and is held by a test: it is where the truth is read from.
     */
    const val NEVER_MADE = "Your PC's backup folder holds no complete backup."

    /**
     * Everything a PHONE is told about the folder, read from
     * `GET /api/backup/status`. Everything past [folder] may be absent on an
     * older PC, so each is nullable and the screen draws only what arrived.
     */
    data class Status(
        /** The folder's LAST segment, e.g. "Jarvis Backups". Never the whole path. */
        val folder: String?,
        /** How many backups are kept (the PC's own KEEP). */
        val keep: Int?,
        /** How many complete backups are in the folder right now. */
        val kept: Int?,
        val lastBackupAt: Double?,
        val lastBackupName: String?,
        val check: Check?,
        val attempt: Attempt?,
        /** A run that is prepared and waiting for the owner to keep its code. */
        val prepared: Boolean,
        /** The one-code half of Backups, or null on a PC that does not have it. */
        val oneCode: OneCode? = null,
    ) {
        /**
         * The verification of the newest kept file, as the PC read it. [why] is
         * a short key ("complete", "empty", "too_small", ...); [words] is the
         * PC's own sentence and is preferred, so the two apps cannot drift.
         * [provesOpen] is always false today and is read rather than assumed -
         * if the PC ever learns to prove more, this screen says so.
         */
        data class Check(
            val ok: Boolean,
            val why: String,
            val words: String,
            val provesOpen: Boolean,
            val limit: String,
        )

        /** The last run THIS PC's Atlas made, remembered in the PC's memory. */
        data class Attempt(val ok: Boolean, val at: Double?, val error: String)
    }

    /**
     * The `one_code` object of `GET /api/backup/status`
     * (`jarvis_backup_auto.view`, `here=False`: no folder paths).
     */
    data class OneCode(
        /** One recovery code is set up, so "Back up now" is a single step. */
        val ready: Boolean,
        val auto: Boolean,
        val beforeUpdate: Boolean,
        /** The newest copies the PC keeps, besides ones marked to keep. */
        val keepNewest: Int?,
        /** The options the owner asked not to be shown, on either app. */
        val hidden: Set<String>,
        /** The last time a backup was made, or was looked at and not needed. */
        val lastOkAt: Double?,
        /** The PC's own sentence, or "" when nothing is wrong. */
        val warning: String,
        val places: Map<String, Place>,
    )

    /** One extra place. [status] is "", "ok" or the PC's short reason. */
    data class Place(val set: Boolean, val status: String)

    /** One line of state; [warn] is true when it reports a problem. */
    data class StateLine(val words: String, val warn: Boolean = false)

    /** The PC's names for the extra places, in the order they are drawn. */
    private val PLACE_NAMES = listOf(
        "cloud" to "Cloud folder",
        "usb" to "USB drive",
        "second_pc" to "Second PC",
    )

    private fun oneCode(o: JsonObject): OneCode {
        val places = o["places"] as? JsonObject
        val rows = PLACE_NAMES.mapNotNull { (key, _) ->
            (places?.get(key) as? JsonObject)?.let { key to it }
        }
        val list = (o["hidden"] as? JsonArray).orEmpty()
            .mapNotNull { (it as? JsonPrimitive)?.takeIf { p -> p.isString }?.content }
        return OneCode(
            ready = flag(o, "one_code") ?: false,
            auto = flag(o, "auto") ?: false,
            beforeUpdate = flag(o, "before_update") ?: false,
            keepNewest = int(o, "keep_newest"),
            hidden = list.toSet() + rows.filter { flag(it.second, "hidden") == true }.map { it.first },
            lastOkAt = num(o, "last_ok_at"),
            warning = str(o, "warning").orEmpty(),
            places = rows.associate { (key, row) ->
                key to Place(set = flag(row, "set") ?: false, status = str(row, "status").orEmpty())
            },
        )
    }

    /** `GET /api/backup/status`, read - or null when it is not one (an older PC). */
    fun parse(body: JsonObject): Status? {
        if ((body["available"] as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull == false) {
            return null
        }
        // A PC that only has the OLD `/api/backup` answer still parses: the new
        // shape is what carries `kept`/`verify`, and the PC's OWN view of the
        // old route carries a `folder` too - the whole Windows path - which must
        // NOT be read as the phone's folder name. Everything the answer does not
        // carry reads as absent, so the screen draws only what arrived.
        if (!body.containsKey("kept") && !body.containsKey("verify")) return oldShape(body)
        val v = body["verify"] as? JsonObject
        val a = body["last_attempt"] as? JsonObject
        return Status(
            folder = str(body, "folder"),
            keep = int(body, "keep"),
            kept = int(body, "kept"),
            lastBackupAt = num(body, "last_backup_at"),
            lastBackupName = str(body, "last_backup_name"),
            check = v?.let {
                Status.Check(
                    ok = flag(it, "ok") ?: false,
                    why = str(it, "why").orEmpty(),
                    words = str(it, "words").orEmpty(),
                    provesOpen = flag(it, "proves_open") ?: false,
                    limit = str(it, "limit").orEmpty(),
                )
            },
            attempt = a?.let {
                Status.Attempt(
                    ok = flag(it, "ok") ?: false,
                    at = num(it, "at"),
                    error = str(it, "error").orEmpty(),
                )
            },
            prepared = body["prepared"] is JsonObject,
            oneCode = (body["one_code"] as? JsonObject)?.let { oneCode(it) },
        )
    }

    /**
     * The OLD `GET /api/backup` answer, which a phone has always been sent:
     * `{"available", "last_backup_at"}` and nothing else. Kept so an older PC
     * still shows the one line it can support instead of "cannot read it".
     */
    private fun oldShape(body: JsonObject): Status = Status(
        folder = null, keep = null, kept = null,
        lastBackupAt = num(body, "last_backup_at"), lastBackupName = null,
        check = null, attempt = null, prepared = false,
    )

    /** A read that failed because this PC has no backups feature. */
    fun missing(error: ApiError): Boolean =
        error == ApiError.NotFound || error == ApiError.NotAvailable ||
            (error is ApiError.Server && error.code == 501)

    // ------------------------------------------------- the two run routes ----

    /**
     * The answer to `POST /api/backup/prepare`: the code to show, and the id
     * the commit sends back. The code is NOT a secret this app keeps - it lives
     * in the screen's state and nowhere else.
     */
    data class Prepared(
        val id: String,
        /** The one-time recovery code, in four groups of five. */
        val code: String,
        /** The PC's own sentence about what happens next. */
        val message: String,
        /** The folder's last segment, when the PC sent one. */
        val folder: String?,
    ) {
        /** The words to draw: the PC's, or [CODE_WARNING] if it sent none. */
        val words: String get() = message.ifBlank { CODE_WARNING }
    }

    /** The answer to `POST /api/backup/commit`: the file that landed. */
    data class Written(val name: String, val at: Double?, val size: Long?, val folder: String?)

    /**
     * What a finish press actually did (2026-10-24). The plate must be able to
     * tell these apart: [DONE_LEAD] may be drawn after [Landed] and NEVER
     * otherwise, because before a successful commit the right thing to say is
     * [NOTHING_WRITTEN_YET]. [Refused.words] is the PC's own sentence when it
     * sent one.
     */
    sealed interface Committed {
        /** The file landed; [line] is the sentence to draw. */
        data class Landed(val line: String) : Committed
        /** Nothing was written; [words] says why, in the PC's own words where it sent them. */
        data class Refused(val words: String) : Committed
    }

    /** What the PC answered to `prepare` - a [Prepared], or its plain refusal. */
    sealed interface Asked {
        data class Ready(val prepared: Prepared) : Asked
        /** One recovery code is set up, so the backup is made already. No code, no second step. */
        data class Done(val words: String) : Asked
        /** The PC's own words, never a status code. */
        data class Refused(val words: String) : Asked
    }

    /**
     * `POST /api/backup/prepare`'s answer, read. The PC's refusals all carry a
     * sentence (`NO_FOLDER`, and the rest); a shape with no `ok` key at all is
     * treated as one too, so a proxy's error page can never be mistaken for a
     * prepared run with an empty code - which would put "save this code" over
     * nothing.
     *
     * `one_code: true` with `ok: true` is a backup that is MADE ([Asked.Done]).
     * A missing code without that key is still a refusal, never a success.
     */
    fun asked(body: JsonObject): Asked {
        val ok = flag(body, "ok") ?: false
        val code = str(body, "recovery_code").orEmpty()
        if (ok && code.isBlank() && flag(body, "one_code") == true) {
            return Asked.Done(str(body, "message") ?: ONE_CODE_DONE)
        }
        if (!ok || code.isBlank()) {
            return Asked.Refused(
                str(body, "error") ?: str(body, "message")
                    ?: "Your PC did not start a backup. Nothing has changed.",
            )
        }
        return Asked.Ready(
            Prepared(
                id = str(body, "id").orEmpty(),
                code = code,
                message = str(body, "message") ?: "",
                folder = str(body, "folder"),
            ),
        )
    }

    /** `POST /api/backup/commit`'s answer, or null when it was not a success. */
    fun written(body: JsonObject): Written? {
        if (flag(body, "ok") != true) return null
        val name = str(body, "name") ?: return null
        return Written(
            name = name,
            at = num(body, "at"),
            size = num(body, "size")?.toLong(),
            folder = str(body, "folder"),
        )
    }

    /** The sentence out of a refusal body, or null when it holds none. */
    fun refusalWords(body: JsonObject): String? =
        str(body, "error") ?: str(body, "message")

    /**
     * Why a commit could not be completed, when the PC did not answer with
     * words of its own. 409 and 400 are a run that expired, was replaced, or
     * whose code did not match ([RUN_GONE]).
     *
     * There is deliberately NO 403 branch (2026-10-24): the commit route no
     * longer refuses the phone that minted the run for not being the PC. A
     * 403 that DOES arrive carries the PC's own sentence in a body with `ok`
     * in it (the asker guard's "another device" refusal), and
     * `JarvisApi.postExplained` hands that body back as an answer before any
     * status-code translation - so [refusalWords] shows the PC's words. A 403
     * with no `ok` is the server's own origin or token check and becomes
     * [ApiError.BadToken] before this function is asked: the app's ordinary
     * token wording is the honest thing to show for that.
     */
    fun commitRefusal(error: ApiError): String = when {
        error is ApiError.Server && error.code == 409 -> RUN_GONE
        error is ApiError.Server && error.code == 400 -> RUN_GONE
        else -> ""
    }

    /**
     * The sentence for a run route that failed with no body to read. Empty when
     * this is not a run-route failure, so the caller falls back to the app's own
     * plain-errors wording rather than inventing a second one.
     */
    fun describeRefusal(error: ApiError): String = commitRefusal(error)

    /**
     * True when the ask may have reached the PC but its answer did not come
     * back ([NO_ANSWER]).
     */
    fun unclear(error: ApiError): Boolean =
        error is ApiError.Unreachable && error.network in setOf("read_timeout", "dropped")

    private fun plural(n: Int, unit: String) = "$n $unit${if (n == 1) "" else "s"} ago"

    /** "3 days ago", "just now" - never a raw timestamp. */
    fun ago(at: Double, nowSeconds: Double): String {
        val d = (nowSeconds - at).coerceAtLeast(0.0)
        return when {
            d < 90 -> "just now"
            d < 90 * 60 -> plural((d / 60).toInt(), "minute")
            d < 36 * 3600 -> plural((d / 3600).toInt(), "hour")
            else -> plural((d / 86400).toInt(), "day")
        }
    }

    /**
     * "Last backup: 3 days ago." - or [NEVER_MADE] when the folder holds none.
     * The time is the newest kept file's own date, which is TRUE after the PC's
     * Atlas restarts (it is read from the folder, not from the PC's memory).
     */
    fun line(status: Status, nowSeconds: Double = System.currentTimeMillis() / 1000.0): String {
        val at = status.lastBackupAt ?: return NEVER_MADE
        return "Last backup: ${ago(at, nowSeconds)}."
    }

    /**
     * "Kept: 3 of the last 5." - how many are there, and the PC's own limit.
     * Null when the PC did not say, so the screen draws nothing rather than a
     * number it invented.
     */
    fun keptLine(status: Status): String? {
        val kept = status.kept ?: return null
        val one = status.oneCode
        if (one != null && one.ready) {
            // Ones marked to keep are on top of the newest, so never "of 5".
            val newest = one.keepNewest ?: return "Kept: $kept."
            return "Kept: $kept. The newest $newest stay, plus any you chose to keep."
        }
        val keep = status.keep ?: return "Kept: $kept."
        return "Kept: $kept of the last $keep."
    }

    /** "In: Jarvis Backups" - the folder's last segment, never the whole path. */
    fun folderLine(status: Status): String? =
        status.folder?.takeIf { it.isNotBlank() }?.let { "In: $it" }

    /**
     * What the check found. The PC's own sentence is preferred so the two apps
     * cannot drift; a short fallback covers a PC that sent the key alone.
     */
    fun checkLine(status: Status): String? {
        val c = status.check ?: return null
        if (c.words.isNotBlank()) return c.words
        return when (c.why) {
            "complete" -> "Atlas checked the newest backup just now: it is complete."
            "empty", "no_folder" -> NEVER_MADE
            "missing" -> "Atlas cannot find that backup file in the folder any more."
            "too_small" -> "That backup file is smaller than a real backup can be, so it is " +
                "not usable - make a new one on your PC."
            "unreadable" -> "Atlas could not read that backup file just now - another " +
                "program may be holding it."
            "not_a_backup" -> "That file is not one of Atlas's own backup files."
            else -> "Atlas could not check the newest backup."
        }
    }

    /** The last run's outcome, when there is one. Null when there is nothing to say. */
    fun attemptLine(status: Status): String? {
        val a = status.attempt ?: return null
        if (!a.ok) {
            val why = a.error.takeIf { it.isNotBlank() }
            return if (why == null) "The last backup attempt failed." else
                "The last backup attempt failed: $why"
        }
        return "The last backup your PC made finished."
    }

    /** One recovery code is set up: "Back up now" is one step with no code. */
    fun oneStep(status: Status?): Boolean = status?.oneCode?.ready == true

    /** The PC's warning about its backups, word for word. Null when there is none. */
    fun warningLine(status: Status): String? =
        status.oneCode?.warning?.takeIf { it.isNotBlank() }

    /** True when [warningLine] already says why the last attempt failed. */
    fun warningCoversAttempt(status: Status): Boolean {
        val why = status.attempt?.error?.takeIf { it.isNotBlank() } ?: return false
        return warningLine(status)?.contains(why) == true
    }

    /**
     * "Last good check: 2 hours ago." - drawn when the PC has looked since the
     * newest backup and needed no new one, so an older date above it is not
     * read as a fault.
     */
    fun checkedLine(
        status: Status,
        nowSeconds: Double = System.currentTimeMillis() / 1000.0,
    ): String? {
        val ok = status.oneCode?.lastOkAt ?: return null
        val made = status.lastBackupAt ?: return null
        return if (ok > made + 60) "Last good check: ${ago(ok, nowSeconds)}." else null
    }

    /**
     * What is switched on, one line each: the automatic backup, each extra
     * place, and the backup before an update. Read-only here. An option the
     * owner asked not to be shown is left out, and so is one the PC did not
     * send. Empty on a PC without the one-code half.
     */
    fun optionLines(status: Status): List<StateLine> {
        val one = status.oneCode ?: return emptyList()
        return buildList {
            add(StateLine(if (one.auto) "Automatic backups: on, once a day when something changed."
                else "Automatic backups: off."))
            for ((key, name) in PLACE_NAMES) {
                val p = one.places[key] ?: continue
                if (key in one.hidden) continue
                add(when {
                    !p.set -> StateLine("$name: not set up.")
                    p.status == "ok" -> StateLine("$name: copied.")
                    p.status.isBlank() -> StateLine("$name: nothing copied yet.")
                    else -> StateLine("$name: ${p.status.trimEnd('.')}.", warn = true)
                })
            }
            if ("before_update" !in one.hidden) {
                add(StateLine("Backup before every update: ${if (one.beforeUpdate) "on" else "off"}."))
            }
        }
    }

    /** True when the last check passed AND there is a file it passed on. */
    fun verifies(status: Status): Boolean =
        status.check?.ok == true && status.lastBackupAt != null

    /**
     * `POST /api/backup/prepare {}` - ask the PC for a backup. It writes
     * NOTHING; the answer carries this run's one-time code, which the screen
     * must show. (With one recovery code set up it makes the backup instead,
     * and the answer carries no code.) An empty object is all this ever sends.
     */
    fun prepareBody(): String = "{}"

    /**
     * `POST /api/backup/commit {"id","code"}` - say the code is kept. THIS is
     * the call that writes the file on the PC. Since the owner's 2026-10-24
     * decision the phone's finish press may make it; the PC accepts it from
     * the device that MINTED the run or from the PC itself, and refuses any
     * other paired device holding the same code. The write still happens on
     * the PC's disk by the PC's backend.
     *
     * The code goes back WITHOUT its hyphens: the PC shows it in four groups of
     * five so a person can read it out, and stores the groups together
     * (`jarvis_backup.generate_code` / `_clean_code`), so the hyphens are
     * presentation and nothing else. Sending them or not is therefore the same
     * code, and the PC cleans both sides anyway.
     *
     * The id is sent back because the PC mints one per run; it is not a secret,
     * and the PC does not compare it (the live run, the code and the caller's
     * own identity decide).
     */
    fun commitBody(id: String, code: String): String =
        """{"id":${quote(id)},"code":${quote(code.filter { it.isLetterOrDigit() }.uppercase())}}"""

    /**
     * The run's code no longer matches the PC's (it expired, a newer ask
     * replaced it, or it was mistyped). Nothing was written.
     */
    const val RUN_GONE =
        "That backup run had expired, so nothing was written and your folder is unchanged. " +
            "Ask for a backup again."

    /**
     * How many screens are showing a one-time recovery code right now
     * ([BackupPlate]'s RecoveryCodeDialog raises it while the code is drawn,
     * and lowers it when the dialog goes). MainActivity blocks screenshots of
     * Atlas while this is above zero - the same shape as [FormReview.shown]
     * for a form picture, and the same reason it is a counter rather than a
     * boolean: a count can never be left stuck on by a screen that closed
     * twice, because every leave is paired with an enter and it never goes
     * below zero.
     *
     * WHY IT IS NEEDED AT ALL (privacy audit P-3, 2026-10-27): the code is
     * shown once, Atlas keeps no copy, and it is the whole key to a backup
     * holding memory, chat history and settings - so a screenshot, a cast, or
     * the recent-apps picture taken with the dialog up would hand it over.
     * `SecurityRules.blockScreenCapture` reads this as its `codeShown` input.
     */
    private val codeShownCount = MutableStateFlow(0)
    val codeShown: StateFlow<Int> get() = codeShownCount

    fun enterCodeView() {
        codeShownCount.value = codeShownCount.value + 1
    }

    fun leaveCodeView() {
        codeShownCount.value = (codeShownCount.value - 1).coerceAtLeast(0)
    }

    private fun quote(s: String): String = buildString {
        append('"')
        for (ch in s) when (ch) {
            '"' -> append("\\\"")
            '\\' -> append("\\\\")
            '\n' -> append("\\n")
            '\r' -> append("\\r")
            '\t' -> append("\\t")
            else -> if (ch < ' ') append("\\u%04x".format(ch.code)) else append(ch)
        }
        append('"')
    }

    private fun prim(o: JsonObject, k: String): JsonPrimitive? = o[k] as? JsonPrimitive

    private fun str(o: JsonObject, k: String): String? =
        prim(o, k)?.takeIf { it.isString }?.content?.takeIf { it.isNotBlank() }

    private fun num(o: JsonObject, k: String): Double? = prim(o, k)?.doubleOrNull

    private fun int(o: JsonObject, k: String): Int? = prim(o, k)?.intOrNull

    private fun flag(o: JsonObject, k: String): Boolean? =
        prim(o, k)?.takeIf { !it.isString }?.booleanOrNull
}
