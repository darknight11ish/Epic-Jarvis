package com.jarvis.client

import com.jarvis.client.data.Security
import com.jarvis.client.data.SecurityRules
import com.jarvis.client.net.ApiError
import com.jarvis.client.net.Backup
import com.jarvis.client.net.JarvisJson
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * "Backups" on the phone ([Backup], ui/screens/BackupPlate.kt; the owner's
 * decision of 2026-09-27 for the feature, his request of 2026-10-10 for a
 * button answered for real on 2026-10-13; docs/JARVIS-API.md section 45).
 *
 * THE THREE FIXTURES are the three REAL answers the PC gives:
 *
 *  - [STATUS] is `GET /api/backup/status` - the read-only view a phone gets,
 *    written to the shape `jarvis_backup.status_view` returns.
 *  - [PHONE_VIEW] is the old `GET /api/backup` answer a non-PC caller is sent
 *    (`jarvis_backup.view`, `here=False`), taken from the owner's own running PC
 *    on 2026-10-10: two keys and nothing else. An older PC still sends only
 *    this, and the screen must still say something true.
 *  - [PC_VIEW] is what this PC is sent, verbatim from
 *    `http://127.0.0.1:4719/api/backup` that morning - the folder's PATH, the
 *    waiting cards, the erase limit. None of that may be drawn here.
 *
 * WHAT THIS TEST IS FOR. Three things the screen may not get wrong:
 *
 *  1. THE CODE GATE. Every backup is locked with its own one-time code, the
 *     code is stored nowhere, and a new backup deletes the oldest of five. So a
 *     run whose code was never read does not merely add a file nobody can open
 *     - it pushes out an older backup whose own code still works. The plate
 *     must therefore hold the code on screen and refuse to finish until the
 *     owner has ticked that he saved it.
 *  2. THE HONEST LIMIT. Nothing on a phone can prove a backup OPENS; only the
 *     code opens one and codes are only typed on the PC. The screen says so and
 *     never draws a pass as "this backup works".
 *  3. A FAILURE IS NEVER A SUCCESS. A run that failed is drawn, in the PC's own
 *     words, from `last_attempt`.
 */
class BackupTest {

    /** `GET /api/backup/status`, the shape `jarvis_backup.status_view` returns. */
    private val STATUS = """{"available": true, "folder": "Jarvis Backups", "keep": 5, "kept": 3,
        "last_backup_at": 1759999999.0, "last_backup_name": "jarvis-backup-20261010-030000.jbak",
        "verify": {"ok": true, "why": "complete", "words": "Atlas checked this file just now: it is a complete, well-formed backup, and nothing about it has changed since it was written.",
        "proves_open": false, "limit": "Atlas cannot prove from your phone that a backup OPENS - that needs the recovery code, and codes are only ever typed on your PC."},
        "last_attempt": {"ok": true, "at": 1759999999.0, "error": ""}, "prepared": null}"""

    /** The two keys a phone was sent before this feature. Still parses. */
    private val PHONE_VIEW = """{"available": true, "last_backup_at": null}"""

    /** Verbatim from the owner's PC, 2026-10-10 (the PC-only view). */
    private val PC_VIEW = """{"available": true, "folder": "C:\\Users\\alex\\Documents\\Jarvis Backups", "keep": 5, "pending_delete_older_card": null, "last_delete_older": null, "last_backup": null, "pending_folder_card": null, "last_folder_card": null, "pending_restore_card": null, "last_restore": null, "erase_limit": "\"Erase the words\" cannot reach into an older backup: an erased fact's original words may still be readable in a backup kept from before it was erased, until that backup ages out of the last 5 kept."}"""

    private fun obj(text: String): JsonObject = JarvisJson.parseToJsonElement(text) as JsonObject

    // ------------------------------------------------------- what arrives ----

    @Test
    fun aPhoneLearnsWhenWhereHowManyAndWhetherTheNewestChecksOut() {
        val s = Backup.parse(obj(STATUS))!!
        val check = s.check!!
        assertEquals(1759999999.0, s.lastBackupAt!!, 0.001)
        assertEquals("Jarvis Backups", s.folder)
        assertEquals(5, s.keep)
        assertEquals(3, s.kept)
        assertTrue(check.ok)
        assertEquals("complete", check.why)
        assertTrue("the PC sent no proof that it opens", !check.provesOpen)
        assertTrue(Backup.verifies(s))

        // The four lines the brief asks for, in the PC's own numbers.
        assertEquals("Last backup: just now.",
            Backup.line(s, nowSeconds = 1759999999.0 + 10.0))
        assertEquals("In: Jarvis Backups", Backup.folderLine(s))
        assertEquals("Kept: 3 of the last 5.", Backup.keptLine(s))
        assertTrue(Backup.checkLine(s)!!.contains("well-formed backup"))

        // The honest limit, drawn beside the pass rather than left to be assumed.
        assertTrue(Backup.checkLine(s)!!.isNotBlank())
        assertTrue("the limit names the recovery code as what is missing:\n${check.limit}",
            check.limit.contains("recovery code") && check.limit.contains("PC"))

        // An older PC: the old two-key answer still parses, and the screen says
        // only what that PC can support - no folder, no count, nothing invented.
        val old = Backup.parse(obj(PHONE_VIEW))!!
        assertNull(old.lastBackupAt)
        assertNull(old.folder)
        assertNull("no count arrived, so no count line is drawn", Backup.keptLine(old))
        assertNull("no folder arrived, so no folder line is drawn", Backup.folderLine(old))
        assertNull("no check arrived, so no check line is drawn", Backup.checkLine(old))
        assertEquals(Backup.NEVER_MADE, Backup.line(old))

        // The PC's own view carries keys a phone must never draw: it parses to
        // the same absence, never to the PC's folder path.
        val pc = Backup.parse(obj(PC_VIEW))!!
        assertNull(pc.folder)
        assertNull(pc.kept)
        assertNull(pc.attempt)
        assertFalse("the PC's own path must not reach the screen", Backup.folderLine(pc) != null)

        // An older PC with no backups feature at all.
        assertNull(Backup.parse(obj("""{"available":false}""")))
        assertTrue(Backup.missing(ApiError.NotFound))
        assertTrue(Backup.missing(ApiError.NotAvailable))
        assertFalse(Backup.missing(ApiError.BadToken))
    }

    @Test
    fun theFolderIsNamedByItsLastSegmentAndNeverByTheWholePath() {
        // The PC sends the last segment (`jarvis_backup._folder_name`), and this
        // side never invents a longer one: a full path names the owner's Windows
        // account, which is what docs/ARCHITECTURE.md section 8 keeps off a phone
        // for the memory store's own path, for the same reason.
        val s = Backup.parse(obj(STATUS))!!
        val words = Backup.folderLine(s)!!
        assertFalse("the owner's account must not be in the words:\n$words",
            words.contains("\\") || words.contains("/") || words.contains("alex"))
        assertEquals("In: Jarvis Backups", words)
    }

    @Test
    fun aBackupThatFailedIsSaidAndNeverDrawnAsASuccess() {
        val failed = Backup.parse(obj("""{"available":true,"folder":"Jarvis Backups","keep":5,
            "kept":0,"last_backup_at":null,"last_backup_name":null,
            "verify":{"ok":false,"why":"empty","words":"There is no backup in the folder on your PC yet.","proves_open":false,"limit":"Atlas cannot prove from your phone that a backup OPENS."},
            "last_attempt":{"ok":false,"at":1759999999.0,"error":"could not write the backup file (OSError)"}}"""))!!
        val why = failed.check!!
        val said = Backup.attemptLine(failed)!!
        assertFalse(Backup.verifies(failed))
        assertFalse(why.ok)
        assertTrue("the failure is drawn, in the PC's own words:\n$said",
            said.contains("could not write the backup file (OSError)"))
        assertFalse("and nothing on this screen claims a backup that is not there",
            Backup.line(failed).contains("Last backup"))
        assertEquals(Backup.NEVER_MADE, Backup.line(failed))
        assertEquals("Kept: 0 of the last 5.", Backup.keptLine(failed))

        // A failure with no sentence still says it failed, rather than silence.
        val bare = Backup.parse(obj("""{"available":true,"kept":0,"keep":5,
            "verify":{"ok":false,"why":"missing","words":"","proves_open":false,"limit":"x"},
            "last_attempt":{"ok":false,"at":1.0,"error":""}}"""))!!
        assertEquals("The last backup attempt failed.", Backup.attemptLine(bare))
    }

    @Test
    fun aPhoneNeverSaysNoBackupHasEverBeenMade() {
        // THE BUG THIS EXISTS FOR (found 2026-10-10, and it must not come back
        // through the new door). `last_backup_at` used to be the PC's memory
        // only, and the owner's PC answered null the morning after a restart
        // with four backup files sitting in its folder. "No backup has been
        // made yet." was therefore false on screen. The words now say what the
        // FOLDER holds.
        val said = Backup.line(Backup.Status(null, null, null, null, null, null, null, false))
        assertEquals(Backup.NEVER_MADE, said)
        assertTrue("it must not claim there has never been one:\n$said", !said.contains("yet"))
        assertTrue("it says where the truth is read from:\n$said", said.contains("folder"))
    }

    // -------------------------------------------------------- the two calls --

    @Test
    fun askingThePcForABackupHandsBackTheCodeAndNothingElse() {
        val asked = Backup.asked(obj("""{"ok":true,"pending":true,"id":"abc123",
            "recovery_code":"4F3DH-P6F4M-BXRS8-9JJT3","at":1759999999.0,
            "folder":"Jarvis Backups","keep":5,
            "message":"Nothing is written until you say you have saved that code."}"""))
        assertTrue(asked is Backup.Asked.Ready)
        val p = (asked as Backup.Asked.Ready).prepared
        assertEquals("abc123", p.id)
        assertEquals("4F3DH-P6F4M-BXRS8-9JJT3", p.code)
        assertEquals("Jarvis Backups", p.folder)
        assertEquals(23, p.code.length)
        assertEquals(3, p.code.count { it == '-' })
        assertTrue(p.words.contains("Nothing is written until you say you have saved"))

        // The PC's refusal is an ANSWER with words in it, never a bare failure.
        val no = Backup.asked(obj("""{"ok":false,"error":"Choose a folder for backups first (Settings, Backups)."}"""))
        assertTrue(no is Backup.Asked.Refused)
        assertTrue((no as Backup.Asked.Refused).words.contains("Choose a folder"))

        // A body with no `ok` at all - a proxy's error page - is a refusal, NOT
        // a prepared run with an empty code. Otherwise "save this code" would
        // be drawn over nothing.
        val junk = Backup.asked(obj("""{"detail":"Not Found"}"""))
        assertTrue(junk is Backup.Asked.Refused)
        assertTrue((junk as Backup.Asked.Refused).words.isNotBlank())
    }

    @Test
    fun onlyATickedCodeGoesBackAndItGoesBackWithoutTheHyphens() {
        // The PC shows the code in four groups of five and stores the groups
        // together (`jarvis_backup.generate_code` / `_clean_code`), so the
        // hyphens are presentation: sending them or not is the same code.
        assertEquals("""{"id":"abc123","code":"4F3DHP6F4MBXRS89JJT3"}""",
            Backup.commitBody("abc123", "4F3DH-P6F4M-BXRS8-9JJT3"))
        assertEquals(Backup.commitBody("abc123", "4F3DH-P6F4M-BXRS8-9JJT3"),
            Backup.commitBody("abc123", "4f3dh p6f4m bxrs8 9jjt3"))
        // The id is echoed, and a quote in it cannot break the JSON.
        assertEquals("""{"id":"a\"b","code":"X"}""", Backup.commitBody("a\"b", "x"))
    }

    @Test
    fun aWrittenBackupIsReadAndARefusalIsNotMistakenForOne() {
        val w = Backup.written(obj("""{"ok":true,"name":"jarvis-backup-20261013-030000.jbak",
            "at":1759999999.0,"size":4096,"folder":"Jarvis Backups","counts":{"memory.db":12}}"""))
        assertNotNull(w)
        assertEquals("jarvis-backup-20261013-030000.jbak", w!!.name)
        assertEquals(4096L, w.size)
        // `ok: false` is never read as a written backup, whatever else arrives.
        assertNull(Backup.written(obj("""{"ok":false,"error":"nothing was written"}""")))
        assertNull(Backup.written(obj("""{"ok":true}""")))
        assertEquals("nothing was written",
            Backup.refusalWords(obj("""{"ok":false,"error":"nothing was written"}""")))
        // And a refusal with no words is translated from the PC's status code:
        // 409 and 400 both mean the run is gone. There is deliberately no 403
        // translation any more (2026-10-24): the commit route no longer refuses
        // a caller for not being the PC, and a 403 that does arrive (the
        // server's own origin or token check) carries no `ok` key, so
        // JarvisApi turns it into BadToken before this is asked.
        assertTrue(Backup.commitRefusal(ApiError.Server(409, "")).contains("expired"))
        assertTrue(Backup.commitRefusal(ApiError.Server(400, "")).contains("expired"))
        assertEquals("", Backup.commitRefusal(ApiError.Server(403, "")))
        assertEquals("", Backup.commitRefusal(ApiError.BadToken))
    }

    // ------------------------------------------------------- what it draws ---

    @Test
    fun thePlateHoldsTheScreenOpenUntilTheCodeIsTicked() {
        val plate = code(PLATE)
        val model = code(MODEL)
        // The gate itself: the tick, the label, and the words that say nothing
        // is written until it is set.
        assertTrue("the tick exists", plate.contains("Backup.SAVED_TICK"))
        assertTrue("the write is behind the tick",
            plate.contains("enabled = saved && canAct && !writing"))
        assertTrue("the code is drawn, not hidden", plate.contains("prepared.code"))
        assertTrue("the warning is drawn beside it", plate.contains("Backup.CODE_NOW"))
        assertTrue("and cancelling is offered, and writes nothing",
            plate.contains("Backup.CANCEL_LABEL"))
        // A stray tap outside must not dismiss it: the whole point is that the
        // code is read before anything is written.
        assertTrue("the dialog cannot be dismissed by a tap outside",
            plate.contains("dismissOnClickOutside = false"))
        // The code's warning is on the plate as well, before the button is
        // pressed, and its words are the model's own.
        assertTrue(plate.contains("Backup.CODE_WARNING"))
        assertTrue(model.contains("recovery code"))
    }

    @Test
    fun theOneTimeCodeIsCountedWhileItIsOnScreenAndTheCaptureBlockFollows() {
        // P-3 (privacy audit 2026-10-27): the recovery code is the whole key to
        // a backup and Atlas keeps no copy, so while it is drawn the screen
        // must not be capturable. MainActivity asks exactly this
        // (`Backup.codeShown.collectAsState().value > 0` ->
        // SecurityRules.blockScreenCapture's `codeShown`), so the counter is
        // checked the way it is used.
        val off = Security()
        Backup.leaveCodeView()   // a stray leave must not push it below zero
        assertEquals(0, Backup.codeShown.value)
        assertFalse(
            "the code is not on screen, and no setting blocks a capture",
            SecurityRules.blockScreenCapture(off, codeShown = Backup.codeShown.value > 0),
        )
        Backup.enterCodeView()
        assertEquals(1, Backup.codeShown.value)
        assertTrue(
            "the code is on screen and a capture is still allowed",
            SecurityRules.blockScreenCapture(off, codeShown = Backup.codeShown.value > 0),
        )
        // Closed: back to what the settings say, immediately.
        Backup.leaveCodeView()
        assertEquals(0, Backup.codeShown.value)
        assertFalse(SecurityRules.blockScreenCapture(off, codeShown = Backup.codeShown.value > 0))
        // And the plate is what raises it, from the first frame to the last.
        val plate = code(PLATE)
        assertTrue("the dialog never raises the capture guard", plate.contains("Backup.enterCodeView()"))
        assertTrue("the dialog never lowers it", plate.contains("Backup.leaveCodeView()"))
    }

    @Test
    fun theScreenSaysWhatACheckProvesAndWhatOnlyTheCodeProves() {
        val plate = code(PLATE)
        val model = code(MODEL)
        // The limit is drawn from the PC's own sentence, not invented here.
        assertTrue("the limit is drawn under a pass", plate.contains("check.limit"))
        assertTrue("and the model never claims a check proves it opens",
            model.contains("provesOpen") && model.contains("proves_open"))
        // A failed run is drawn.
        assertTrue(plate.contains("attemptLine"))
        // The PC's own sentences are preferred, so the two apps cannot drift.
        assertTrue(model.contains("c.words.isNotBlank()"))
    }

    @Test
    fun thePhoneAsksForABackupButNeverPostsToThePcsOwnRoute() {
        // The button's existence is now a decision FOR the phone; what stays
        // the PC's is `/api/backup/now`, which mints a code and returns it in
        // one call with no chance to show it. The phone must never call it, and
        // must never call the routes that write a folder or restore one.
        val api = code(API)
        val plate = code(PLATE)
        val model = code(MODEL)
        for (forbidden in listOf(
            "/api/backup/now", "/api/backup/folder", "/api/backup/restore",
            "/api/backup/list", "/api/backup/delete-older",
        )) {
            assertFalse("$forbidden is the PC's own route", api.contains(forbidden))
            assertFalse("$forbidden must not be drawn either", plate.contains(forbidden))
        }
        // The four backup routes the phone DOES name, and no other.
        assertEquals(
            setOf("/api/backup", "/api/backup/status", "/api/backup/prepare", "/api/backup/commit"),
            Regex("\"(/api/[A-Za-z0-9_/]*)\"").findAll(model).map { it.groupValues[1] }.toSet(),
        )
        // Both calls are held on a stale link. Until 2026-12-29 the ask was not,
        // because it wrote nothing; with one recovery code set up it now does.
        val runtime = code(RUNTIME)
        assertTrue("the write is held", runtime.contains("commitBackup") &&
            Regex("suspend fun commitBackup[\\s\\S]{0,200}actionBlocker\\(\\)")
                .containsMatchIn(runtime))
        assertTrue("the ask is held too, because it writes when one code is set up",
            Regex("suspend fun prepareBackup[\\s\\S]{0,200}actionBlocker\\(\\)")
                .containsMatchIn(runtime))
    }

    @Test
    fun thePhoneSaysTheBackupIsWrittenOnlyAfterItLands() {
        // 2026-10-24, the owner's upgraded decision: the phone's finish press
        // is ONE TAP and the PC writes the file, so the label may - must - say
        // what it does again. The A0 bug was the opposite: the dialog said
        // "your PC wrote the backup" the moment it opened, before the press.
        assertEquals("I have saved the code - write the backup", Backup.COMMIT_LABEL)
        assertTrue("the label says what the press does:\n${Backup.COMMIT_LABEL}",
            Backup.COMMIT_LABEL.contains("write the backup"))

        // The honest pre-press line: nothing exists, and the press is what
        // makes the file. It names the code as the only way in.
        assertTrue("the pre-press line exists:\n${Backup.NOTHING_WRITTEN_YET}",
            Backup.NOTHING_WRITTEN_YET.contains("Nothing has been written yet"))
        assertTrue("... and it names what the press does:\n${Backup.NOTHING_WRITTEN_YET}",
            Backup.NOTHING_WRITTEN_YET.contains("press the button"))
        assertTrue("... and why the code comes first:\n${Backup.NOTHING_WRITTEN_YET}",
            Backup.NOTHING_WRITTEN_YET.contains("only thing that opens"))
        assertTrue("DONE_LEAD is still the sentence after a successful write",
            Backup.DONE_LEAD.contains("Your PC wrote the backup"))

        // The plate: DONE_LEAD sits inside `if (written)` and the pre-press
        // line in the `else`, so the old bug cannot come back by moving one
        // line - the dialog draws one or the other, never both.
        val plate = code(PLATE)
        assertTrue("the dialog is told whether a write landed",
            plate.contains("written: Boolean"))
        val atWritten = plate.indexOf("if (written) {")
        val atDone = plate.indexOf("Backup.DONE_LEAD")
        val atElse = plate.indexOf("} else {", atWritten)
        val atNothing = plate.indexOf("Backup.NOTHING_WRITTEN_YET")
        assertTrue("DONE_LEAD is inside the written branch:\n$atWritten / $atDone",
            atWritten in 0 until atDone)
        assertTrue("... and NOTHING_WRITTEN_YET is in that branch's else:\n$atElse / $atNothing",
            atElse in 0 until atNothing)
        assertTrue("... DONE_LEAD is BEFORE that else - in the `if (written)` branch, not " +
            "merely later on the page:\n$atDone / $atElse", atDone in 0 until atElse)
        val atTick = plate.indexOf("Backup.SAVED_TICK", atElse)
        assertTrue("... and NOTHING_WRITTEN_YET is before the else branch's tick, so it is " +
            "the OPEN-run state:\n$atNothing / $atTick",
            atNothing in (atElse + 1) until atTick)
        assertTrue("DONE_LEAD is drawn exactly once:\n$plate",
            plate.split("Backup.DONE_LEAD").size == 2)
        assertTrue("NOTHING_WRITTEN_YET is drawn exactly once:\n$plate",
            plate.split("Backup.NOTHING_WRITTEN_YET").size == 2)

        // BOTH DIRECTIONS, not just where the two sentences sit: the dialog is
        // handed the STATE (`written = wrote`, never a literal), a new run
        // starts with that state FALSE, and it is set TRUE in exactly one
        // place - the Landed branch. A regression that showed the success line
        // before the press would have to hand the dialog `true`, or set the
        // flag when the dialog opens, and either one fails here.
        assertTrue("the dialog is told the state, not a literal:\n$plate",
            plate.contains("written = wrote"))
        assertFalse("nothing hands the dialog a literal true:\n$plate",
            plate.contains("written = true"))
        assertTrue("a new run starts with the success flag false:\n$plate",
            Regex("is Backup\\.Asked\\.Ready ->[\\s\\S]{0,200}wrote = false")
                .containsMatchIn(plate))
        val atLanded = plate.indexOf("is Backup.Committed.Landed ->")
        val atRefused = plate.indexOf("is Backup.Committed.Refused ->")
        val atSuccess = plate.indexOf("wrote = true")
        assertTrue("the success flag is set inside the Landed branch:\n" +
            "$atLanded / $atSuccess / $atRefused",
            atLanded in 0 until atSuccess && atSuccess < atRefused)
        assertTrue("the success flag is set in exactly one place:\n$plate",
            Regex("wrote = true").findAll(plate).count() == 1)

        // And the runtime can only produce Landed when a WRITTEN backup parsed
        // (`ok: true` AND a file name, `Backup.written`), which is the answer
        // to a commit that returned a file - never to a refusal. So the success
        // line cannot be reached without 200-and-a-file, whatever the plate
        // does.
        val runtime = code(RUNTIME)
        val atParsed = runtime.indexOf("val w = com.jarvis.client.net.Backup.written(r.value)")
        val atLandedRt = runtime.indexOf("Committed.Landed(", atParsed)
        assertTrue("the success branch needs a parsed written backup:\n$atParsed / $atLandedRt",
            atParsed in 0 until atLandedRt
                && runtime.substring(atParsed, atLandedRt).contains("w != null"))
        assertTrue("... and a refusal is the other branch",
            runtime.indexOf("Committed.Refused(", atLandedRt) > atLandedRt)

        // A back press after a successful write must close the dialog, not say
        // "Cancelled. Nothing was written" over a file that exists.
        assertTrue("a back press after a write closes, never cancels",
            plate.contains("if (written) onClose() else onCancel()"))

        // A run left waiting is still said plainly, and never as a backup that
        // exists - and the plate draws it from the PC's own `prepared`.
        assertTrue(Backup.PREPARED_ELSEWHERE.contains("waiting to be finished on your PC"))
        assertTrue(Backup.PREPARED_ELSEWHERE.contains("Nothing has been written yet"))
        assertTrue("the waiting line is drawn", plate.contains("Backup.PREPARED_ELSEWHERE"))
        assertTrue("... from the PC's own read", plate.contains("v?.prepared == true"))

        // The old PC-only refusal is gone from the model, and so is its 403
        // branch: nothing in this app may claim the phone cannot write.
        val model = code(MODEL)
        assertFalse("PC_ONLY_WRITE is gone:\n$model", model.contains("PC_ONLY_WRITE"))
        assertFalse("no 403 is translated for commit any more:\n$model",
            model.contains("error.code == 403"))
        assertFalse("and the old spinner stays gone:\n$plate",
            plate.contains("Writing it on your PC"))
    }

    // --------------------------------------- one recovery code (2026-12-29) --

    /** `jarvis_backup_auto.view(here=False)`, inside the phone's status answer. */
    private fun withOneCode(one: String): Backup.Status =
        Backup.parse(obj(STATUS.trimEnd().dropLast(1) + ""","one_code": $one}"""))!!

    private val ONE_CODE = """{"one_code": true, "auto": true, "before_update": false,
        "keep_newest": 5, "hidden": ["second_pc"], "checked_at": 1760007199.0,
        "last_ok_at": 1760007199.0, "warning": "The backup was not copied to the USB drive.",
        "places": {"cloud": {"set": true, "hidden": false, "status": "ok"},
          "usb": {"set": true, "hidden": false, "status": "not there right now"},
          "second_pc": {"set": true, "hidden": true, "status": "ok"}}}"""

    @Test
    fun theOneCodeStateIsDrawnWithItsWarningAndWithoutHiddenOptions() {
        val s = withOneCode(ONE_CODE)
        assertTrue(Backup.oneStep(s))
        assertEquals("The backup was not copied to the USB drive.", Backup.warningLine(s))
        assertEquals(
            listOf(
                Backup.StateLine("Automatic backups: on, once a day when something changed."),
                Backup.StateLine("Cloud folder: copied."),
                Backup.StateLine("USB drive: not there right now.", warn = true),
                Backup.StateLine("Backup before every update: off."),
            ),
            Backup.optionLines(s),
        )
        // Marked ones are on top of the newest five, so "of the last 5" would be false.
        assertEquals("Kept: 3. The newest 5 stay, plus any you chose to keep.",
            Backup.keptLine(s))
        // The PC looked two hours after the newest file and needed no new one.
        assertEquals("Last good check: just now.", Backup.checkedLine(s, 1760007200.0))
    }

    @Test
    fun hidingIsReadFromEitherPlaceAndCoversTheUpdateBackup() {
        val s = withOneCode("""{"one_code": true, "auto": false, "before_update": true,
            "keep_newest": 5, "hidden": ["before_update"], "last_ok_at": null, "warning": "",
            "places": {"cloud": {"set": false, "hidden": false, "status": ""},
              "usb": {"set": true, "hidden": false, "status": ""},
              "second_pc": {"set": true, "hidden": true, "status": "not there right now"}}}""")
        assertEquals(
            listOf("Automatic backups: off.", "Cloud folder: not set up.",
                "USB drive: nothing copied yet."),
            Backup.optionLines(s).map { it.words },
        )
        assertNull("no warning is drawn when the PC sends none", Backup.warningLine(s))
        assertNull(Backup.checkedLine(s))
    }

    @Test
    fun aPcWithoutOneCodeKeepsTheTwoStepScreen() {
        // The key absent (an older PC), null, and present with no code set up.
        for (s in listOf(Backup.parse(obj(STATUS))!!, withOneCode("null"))) {
            assertNull(s.oneCode)
            assertFalse(Backup.oneStep(s))
            assertTrue(Backup.optionLines(s).isEmpty())
            assertNull(Backup.warningLine(s))
            assertEquals("Kept: 3 of the last 5.", Backup.keptLine(s))
        }
        val notSet = withOneCode("""{"one_code": false, "auto": false, "before_update": false,
            "keep_newest": 5, "hidden": [], "last_ok_at": null, "warning": "", "places": {}}""")
        assertNotNull(notSet.oneCode)
        assertFalse(Backup.oneStep(notSet))
        assertEquals("Kept: 3 of the last 5.", Backup.keptLine(notSet))
        assertFalse("nothing is known before the first read", Backup.oneStep(null))
    }

    @Test
    fun withOneCodeTheAskIsTheBackupAndShowsNoCode() {
        val made = Backup.asked(obj("""{"ok":true,"one_code":true,"pending":false,
            "name":"jarvis-backup-20261229-150000.jbak","message":"Backed up."}"""))
        assertEquals(Backup.Asked.Done("Backed up."), made)
        assertEquals(Backup.Asked.Done(Backup.ONE_CODE_DONE),
            Backup.asked(obj("""{"ok":true,"one_code":true}""")))

        // A failure is never a success, with the key or without it.
        assertEquals(Backup.Asked.Refused("the disk is full"),
            Backup.asked(obj("""{"ok":false,"one_code":true,"error":"the disk is full"}""")))
        assertTrue("ok with no code and no one_code is not a backup",
            Backup.asked(obj("""{"ok":true,"message":"hello"}""")) is Backup.Asked.Refused)
        // And a code that did arrive is always shown.
        assertTrue(Backup.asked(obj("""{"ok":true,"one_code":false,"id":"a",
            "recovery_code":"4F3DH-P6F4M-BXRS8-9JJT3"}""")) is Backup.Asked.Ready)
    }

    @Test
    fun aLostAnswerIsNeverSaidToHaveChangedNothing() {
        assertTrue(Backup.unclear(ApiError.Unreachable("timeout", "read_timeout")))
        assertTrue(Backup.unclear(ApiError.Unreachable("reset", "dropped")))
        assertFalse("it never reached the PC",
            Backup.unclear(ApiError.Unreachable("refused", "refused")))
        assertFalse(Backup.unclear(ApiError.BadToken))
        assertTrue(Backup.NO_ANSWER.contains("cannot say whether"))
        assertTrue(code(RUNTIME).contains("Backup.NO_ANSWER"))
        // The write and its copies can take longer than an ordinary 20 s call.
        assertTrue(code(API).contains("Backup.prepareBody(), backupCall)"))
    }

    @Test
    fun aFailureTheWarningAlreadyExplainsIsNotDrawnTwice() {
        val failed = STATUS.replace("\"ok\": true, \"at\": 1759999999.0, \"error\": \"\"",
            "\"ok\": false, \"at\": 1759999999.0, \"error\": \"the disk is full\"")
        fun status(warning: String) = Backup.parse(obj(failed.trimEnd().dropLast(1) +
            ""","one_code": {"one_code": true, "warning": "$warning"}}"""))!!
        assertFalse(status("").attempt!!.ok)
        assertTrue(Backup.warningCoversAttempt(
            status("The last automatic backup failed: the disk is full")))
        assertFalse(Backup.warningCoversAttempt(status("")))
        assertFalse(Backup.warningCoversAttempt(status("Your last good backup is more than 3 days old.")))
    }

    @Test
    fun thePlateDrawsTheResultWithoutTheCodeDialog() {
        val plate = code(PLATE)
        val atDone = plate.indexOf("is Backup.Asked.Done ->")
        val atNext = plate.indexOf("is Backup.Asked.Refused ->", atDone)
        assertTrue(atDone in 0 until atNext)
        val branch = plate.substring(atDone, atNext)
        assertTrue("the PC's sentence is drawn", branch.contains("said = a.words"))
        assertFalse("no run is opened, so no code dialog", branch.contains("run ="))
        for (drawn in listOf("Backup.warningLine(v)", "Backup.optionLines(v)",
            "Backup.ONE_CODE_NOTE", "Backup.checkedLine(v)")) {
            assertTrue("$drawn is drawn", plate.contains(drawn))
        }
    }

    // ------------------------------------------------------------- helpers --

    /**
     * Just the code: `//` lines and every line of a block comment dropped, so
     * an assertion on what a file DOES is never satisfied by a comment that
     * names the same thing on purpose (the same idea as LimitsTest's helper,
     * one step further because these files explain the removed keys by name).
     */
    private fun code(rel: String): String =
        repoFile(rel).readText().lines()
            .filterNot {
                val t = it.trimStart()
                t.startsWith("//") || t.startsWith("/*") || t.startsWith("*") || t.startsWith("*/")
            }
            .joinToString("\n")

    /** Walks up from Gradle's working folder (`jarvis-client/app`) to the repository. */
    private fun repoFile(rel: String): File {
        var d: File? = File(System.getProperty("user.dir") ?: ".").absoluteFile
        while (d != null) {
            val f = File(d, rel)
            if (f.isFile) return f
            d = d.parentFile
        }
        error("$rel not found above ${System.getProperty("user.dir")}")
    }

    private val MODEL = "jarvis-client/app/src/main/java/com/jarvis/client/net/Backup.kt"
    private val API = "jarvis-client/app/src/main/java/com/jarvis/client/net/JarvisApi.kt"
    private val PLATE = "jarvis-client/app/src/main/java/com/jarvis/client/ui/screens/BackupPlate.kt"
    private val RUNTIME = "jarvis-client/app/src/main/java/com/jarvis/client/JarvisRuntime.kt"
}
