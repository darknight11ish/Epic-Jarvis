package com.jarvis.client

import com.jarvis.client.net.ApprovalRefusal
import com.jarvis.client.net.AsksFirst
import com.jarvis.client.net.PcOnlyActions
import com.jarvis.client.net.PendingItem
import com.jarvis.client.net.SignedApproval
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * The second pull request's fixes from the 2026-10-24 full audit's Android half
 * (`.dsh-scratch/ANDROID-AUDIT-R7-2026-10-24.md`, §Fix list items 1-5, the A0
 * wording half, and C2).
 *
 * Most of these are Compose or Android-service paths, and there is no emulator
 * in this session, so those rules are held the way `ExpiredCardShowsNoButtonsTest`
 * and `OpenPlaceTest` hold theirs: by reading the shipped source for the exact
 * line that implements the rule. C2 and the backup wording are plain data and
 * are tested by behaviour.
 *
 * Nothing here is a runtime pass: the screens and the microphone stay
 * NOT-TESTABLE / field-test rows, never a green tick.
 */
class AuditPlumbingTest {

    private val main = "jarvis-client/app/src/main/java/com/jarvis/client/"

    private fun repoFile(rel: String): File {
        var dir: File? = File(System.getProperty("user.dir") ?: ".").absoluteFile
        while (dir != null) {
            val f = File(dir, rel)
            if (f.isFile) return f
            dir = dir.parentFile
        }
        error("$rel not found above ${System.getProperty("user.dir")}")
    }

    private fun source(rel: String): String = repoFile(main + rel).readText()

    /** The text from [marker] on for a while - enough to hold the one function. */
    private fun after(src: String, marker: String): String {
        val at = src.indexOf(marker)
        assertTrue("$marker is gone", at >= 0)
        return src.substring(at, minOf(src.length, at + 2_000))
    }

    // ----------------------------------------------------------------- C2 ---

    @Test
    fun everyPcOnlyActionIsKnownAndTheRestAreNot() {
        // THE PC'S OWN SET, from the one generated file that holds it. This
        // test used to assert a hand-copied set of eight against the same eight
        // in `PcOnlyActions.ALL`, so it could only ever prove the copy equalled
        // itself - and `desktop_update` joined the PC's set on 2026-10-26 while
        // the phone went on offering an Approve button the PC refuses (the
        // drift this now catches). `contract/card-words-cases.json` is written
        // by tools/gen_card_words_cases.py from
        // `jarvis_owner_check.PC_ONLY_ACTIONS` itself - the same file the
        // desktop's own tests read - so both apps and the PC are held to one
        // list, and a new PC-only action fails HERE, in the required
        // `phone-unit-tests` job, rather than at a tap.
        val contract = repoFile(
            "jarvis-client/app/src/test/resources/contract/card-words-cases.json",
        ).readText()
        val listed = Regex("\"pc_only_actions\"\\s*:\\s*\\[(.*?)]", RegexOption.DOT_MATCHES_ALL)
            .find(contract)
            ?.groupValues?.get(1)
            ?: error(
                "card-words-cases.json carries no pc_only_actions, so the phone's copy of " +
                    "the PC's list cannot be checked against anything",
            )
        val onPc = Regex("\"([a-z_]+)\"").findAll(listed).map { it.groupValues[1] }.toSet()
        assertTrue("pc_only_actions is empty in the generated contract", onPc.isNotEmpty())
        assertEquals(
            "the phone's PcOnlyActions has drifted from the PC's own PC_ONLY_ACTIONS",
            onPc,
            PcOnlyActions.ALL,
        )
        assertFalse(
            "desktop_update left the PC's set on 2026-11-18 (the owner: the phone " +
                "may approve the update card with its own fingerprint), so the phone " +
                "must offer Approve for it",
            "desktop_update" in PcOnlyActions.ALL,
        )
        assertFalse(
            "the update card is approvable from the phone now, with its fingerprint",
            PendingItem(id = "x", action = "desktop_update").alwaysChecked,
        )
        assertTrue(AsksFirst.LOOSEN_ACTION in PcOnlyActions.ALL)
        for (action in PcOnlyActions.ALL) {
            assertTrue(
                "$action is always checked, but the card does not say so",
                PendingItem(id = "x", action = action).alwaysChecked,
            )
        }
        // The actions the owner deliberately allowed from the phone stay allowed.
        for (action in listOf("raise_api_limit", "send_email", "tidy_inbox", "model_switch")) {
            assertFalse(
                "$action is not on the always-checked list",
                PendingItem(id = "x", action = action).alwaysChecked,
            )
        }
    }

    @Test
    fun aPcOnlyRefusalIsExplainedRatherThanBlamedOnTheKey() {
        val body = """{"ok":false,"error":"This card can only be approved on the PC, with """ +
            """Windows Hello, so nothing was approved","owner_check":"pc_only"}"""
        assertEquals(SignedApproval.REFUSAL_PC_ONLY, SignedApproval.refusalIn(body))
        // The sentence is the "approve this one on the PC" one, and never the
        // refused-key sentence that opens the pairing screen.
        assertEquals(AsksFirst.APPROVE_ON_PC, SignedApproval.refusalWords(SignedApproval.REFUSAL_PC_ONLY))
        assertFalse(SignedApproval.refusalWords(SignedApproval.REFUSAL_PC_ONLY)!!.contains("pairing key"))
        // The route `JarvisApi.approve` uses keeps it as a word, once.
        ApprovalRefusal.note(body)
        assertEquals(SignedApproval.REFUSAL_PC_ONLY, ApprovalRefusal.take())
        assertNull(ApprovalRefusal.take())
        // The three signature refusals still read as they did.
        assertEquals(
            SignedApproval.REFUSAL_NO_APPROVAL_KEY,
            SignedApproval.refusalIn("""{"owner_check":"no_approval_key"}"""),
        )
        assertEquals(SignedApproval.OFFER_WORDS, SignedApproval.refusalWords(SignedApproval.REFUSAL_NO_APPROVAL_KEY))
        assertNull(SignedApproval.refusalIn("""{"owner_check":"unreadable"}"""))
        assertNull(SignedApproval.refusalIn(null))
    }

    // ----------------------------------------------------------- plumbing ---

    @Test
    fun closingTheAddVoicePlateStopsARecording() {
        val voices = source("ui/screens/VoicesScreen.kt")
        assertTrue(
            "closing the plate leaves a take recording, and its clip lands in the next attempt",
            after(voices, "fun resetAdd()").contains("stopFlag.set(true)"),
        )
        assertTrue(
            "picking a file leaves a take recording",
            after(voices, "onFromFile = {").contains("stopFlag.set(true)"),
        )
    }

    @Test
    fun aFailedVoiceCheckKeepsItsRecordingsForARetry() {
        val screen = source("ui/screens/VoiceCheckScreen.kt")
        assertTrue(
            "a failed send throws away the twenty recordings",
            screen.contains("if (tested?.ok == true) for (k in clips.indices) clips[k] = null"),
        )
    }

    @Test
    fun trainingAndWakeClipsRefuseWhileLiveHasTheMicrophone() {
        val voice = source("voice/VoiceSession.kt")
        assertTrue(
            "training can open a second recorder beside Atlas Live",
            after(voice, "suspend fun recordTrainingClip(").contains("liveOn()"),
        )
        assertTrue(
            "a wake clip can be recorded beside Atlas Live",
            after(voice, "suspend fun deliverWakeClip(").contains("liveOn()"),
        )
    }

    @Test
    fun aDeadMicrophoneStopsLiveInsteadOfSpinning() {
        val live = source("service/LiveService.kt")
        assertTrue(
            "a dead microphone read is still treated as 'nothing said', so the loop spins",
            live.contains("if (!readFully(rec, buf)) throw MicStopped()"),
        )
        assertTrue("the exception the loop throws is gone", live.contains("private class MicStopped"))
    }

    @Test
    fun sendIsNotArmedWhileAPhotoIsBeingPrepared() {
        val home = source("ui/screens/HomeScreen.kt")
        assertTrue(
            "Send does not wait for a picture that is still being prepared",
            home.contains("state.link == LinkState.CONNECTED && !state.pictureBusy"),
        )
    }

    // ------------------------------------------------- the talk button ---

    @Test
    fun theTalkButtonsOwnCaptureStateCannotRestartTheGesture() {
        val button = source("ui/parts/VoiceButton.kt")
        // Code only: the file's own doc comment explains the old key in words,
        // and the forbidden pattern must be read from the CODE, not from the
        // explanation of why it was wrong.
        val code = button.lines()
            .filterNot {
                val t = it.trimStart()
                t.startsWith("//") || t.startsWith("/*") || t.startsWith("*")
            }
            .joinToString("\n")
        // The owner's report of 2026-10-13 - "the mic button ... doesnt work
        // if i tap it or hold it down" - was this: the pointerInput was keyed
        // on `capturing`, and `onBegin()` makes VoiceSession set CAPTURING
        // within a frame, so the key change RESTARTED the gesture; the
        // restarted gesture's `finally` saw no release and ran the teardown
        // branch, calling onCancel() straight after onBegin(). The keys are
        // `enabled` only now, and the flag is read live at finger-down.
        assertTrue(
            "the talk button's gesture is not keyed on `enabled` alone",
            button.contains(".pointerInput(enabled)"),
        )
        assertFalse(
            "`capturing` is a pointerInput key again - the gesture will restart and cancel itself",
            Regex("""pointerInput\([^)]*capturing""").containsMatchIn(code),
        )
        assertTrue(
            "`capturing` is not read through rememberUpdatedState",
            button.contains("rememberUpdatedState(capturing)"),
        )
        assertTrue(
            "the gesture does not read the live capture state at finger-down",
            button.contains("capturingNow.value"),
        )
        assertTrue(
            "the release decision is not the pure VoicePress.release",
            button.contains("VoicePress.release("),
        )
        // The cancel-on-teardown path is kept: a gesture disposed with no
        // release must still cancel, never send.
        assertTrue(
            "a torn-down gesture no longer cancels",
            button.contains("VoicePress.Release.CANCEL -> currentOnCancel.value()"),
        )
    }

    @Test
    fun fullScreensMicrophoneIsGatedOnThePcOfferingIt() {
        val home = source("ui/screens/HomeScreen.kt")
        // The whole of VoiceBar, not a fixed character window: a More control
        // now sits above the microphone in the same bar, and the old 2,000
        // character window would have pushed these lines out of view.
        val voiceBar = home.substringAfter("private fun VoiceBar(")
            .substringBefore("private fun ReplyPeek(")
        assertTrue(
            "Full screen draws its microphone for a PC that has not offered push-to-talk",
            voiceBar.contains("if (state.voiceOffered) {"),
        )
        assertTrue(
            "Full screen's microphone is enabled without the PC's own voice offer",
            voiceBar.contains("enabled = state.voiceOffered &&"),
        )
    }

    // ------------------------------------------------- the shared More menu ---

    @Test
    fun theMovedChatControlsLiveInOneSharedMenu() {
        val home = source("ui/screens/HomeScreen.kt")
        val composer = home.substringAfter("private fun Composer(").substringBefore("\n@Composable")
        // The whole of VoiceBar again - see fullScreensMicrophoneIsGated...
        val voiceBar = home.substringAfter("private fun VoiceBar(")
            .substringBefore("private fun ReplyPeek(")
        // The short menu itself, and the sub-sheet the three chat modes moved
        // into on 2026-10-30 (the owner's choice: fewer options in More).
        val menu = home.substringAfter("private fun HomeMoreMain(")
            .substringBefore("private fun HomeMoreModes(")
        val modes = home.substringAfter("private fun HomeMoreModes(")
        // The chat bar keeps only the typing box, Send and the microphone -
        // and the one button that opens the rest (the owner's ask of
        // 2026-10-25). None of the moved controls may be drawn in it.
        for (moved in listOf(
            "FocusPresetChip(",
            "TemporaryChatStrip(",
            "state.pictureOffered",
            "state.thinkOffered",
        )) {
            assertFalse("the chat bar still draws $moved", composer.contains(moved))
        }
        assertTrue("the chat bar has no More control", composer.contains("onClick = onOpenMore"))
        // The full-screen face bar opens the SAME menu (one shared menu, not
        // a second list that can drift).
        assertTrue("the face bar has no More control", voiceBar.contains("onClick = onOpenMore"))
        // The "why the microphone is greyed" line must survive on both
        // surfaces: moving a control must not move its explanation with it.
        assertTrue(
            "the chat bar no longer says why the microphone is greyed",
            composer.contains("MicWords.heldLine("),
        )
        assertTrue(
            "the full-screen bar no longer says why the microphone is greyed",
            voiceBar.contains("MicWords.heldLine("),
        )
        // ...and these surfaces still carry every moved control, under the same
        // offer gates the controls themselves used. Since 2026-10-30 the three
        // chat modes sit one tap deeper in HomeMoreModes, and the rows that left
        // the menu (Earlier chats, Pinned messages, Jarvis Presets) are gone.
        // Since 2026-11-01 the Photo row is gone too: its photo half lives in
        // the one Attach row, routed to the picture path by AttachFile.
        for (word in listOf(
            "MoreMenuWords.HISTORY",
            "MoreMenuWords.FILE",
            "MoreMenuWords.MODES",
            "MoreMenuWords.NOTIFICATIONS",
            "MoreMenuWords.QUICK_NOTE",
        )) {
            assertTrue("the shared More menu does not offer $word", menu.contains(word))
        }
        for (word in listOf(
            "Thinking.ONE_SHOT_LABEL",
            "TemporaryChat.START",
            "coach.button",
        )) {
            assertTrue("the Modes sub-sheet does not offer $word", modes.contains(word))
        }
        for (gone in listOf(
            "MoreMenuWords.PRESETS",
            "ChatHistory.EARLIER_CHATS",
            "ChatPins.TITLE",
        )) {
            assertFalse("the short More menu still draws $gone", menu.contains(gone))
        }
        // The owner's ask of 2026-11-01 - "remove the photo option" - is NOT
        // pinned as `menu.contains("MoreMenuWords.PHOTO")` or
        // `menu.contains("actions.onAttachPicture()")` any more: both names
        // were deleted with the row (2026-11-02 review, finding (g)), so a
        // search for either in the menu could never match and the assertion
        // could never fail - it held nothing. What the row left behind is
        // pinned instead: ONE Attach row, opening the picker with the Pictures
        // gate, which is the only door a second photo path could reappear
        // through.
        assertEquals(
            "the short More menu no longer has exactly one Attach row",
            1,
            // \b so FILE_DETAIL (the row's own detail line) is not counted.
            Regex("MoreMenuWords\\.FILE\\b").findAll(menu).count(),
        )
        assertTrue(
            "the Attach row does not carry the Pictures gate into its picker",
            menu.contains("actions.onAttachFile(state.pictureOffered)"),
        )
        // The coach button left PromptCoachBar for the menu: the bar must be
        // able to hide its own button and to be asked to coach from outside.
        val coachBar = source("ui/screens/PromptCoachBar.kt")
        assertTrue(
            "the coach bar cannot hide its own button",
            coachBar.contains("showButton: Boolean = true"),
        )
        assertTrue(
            "the coach bar cannot be asked to coach from outside",
            coachBar.contains("request: Int = 0"),
        )
        // The two controls the owner asked to have gone really are gone from
        // Home: the redundant "Open the Brain →" caption and the Find button
        // (Find moved into Help - FindAnythingTest holds that side). The
        // caption is pinned by its action, not its words: the file's own
        // comments quote the removed words to explain them.
        assertFalse(
            "the removed \"Open the Brain →\" caption is back on Home",
            home.contains(".pressable(onClick = actions.onOpenBrain)"),
        )
        assertFalse(
            "a Find button is back on Home",
            home.contains("com.jarvis.client.ui.FindWords.BUTTON"),
        )
    }

    @Test
    fun `the waiting line is shared and no longer claims a voice check`() {
        // The owner, 2026-11-02: the phone's mic press - a short verbal message
        // - must not be "confirmed" through the voice print. The line shown
        // while the clip is with the PC is shared by every spoken turn, and
        // "hey Jarvis" and Live ARE still checked, so it moved to one constant
        // that claims no check, and the old sentence must not come back here.
        val home = source("ui/screens/HomeScreen.kt")
        assertTrue(
            "Home draws its own waiting words instead of MicWords.WAITING",
            home.contains("com.jarvis.client.MicWords.WAITING"),
        )
        assertFalse(
            "Home still says the PC is checking your voice on a mic press",
            home.contains("Checking it's you"),
        )
    }
}
