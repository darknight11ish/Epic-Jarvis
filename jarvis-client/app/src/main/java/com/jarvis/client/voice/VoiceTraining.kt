package com.jarvis.client.voice

import com.jarvis.client.net.Approvals
import com.jarvis.client.net.JarvisApi
import com.jarvis.client.net.VoiceCalibration
import com.jarvis.client.net.VoiceStatus
import com.jarvis.client.net.VoiceStrict
import com.jarvis.client.net.VoiceTrainingLast
import com.jarvis.client.net.VoiceTrainingReply
import java.util.Locale

/**
 * "Train my voice": the words and rules, with no Android in them, so every
 * sentence the screen shows is unit-tested (`VoiceTrainingTest`).
 *
 * What the feature is. Atlas only obeys the owner's voice, and it learns
 * that voice from a few recorded sentences. The phone records them - the same
 * recorder and format as the talk button, so the PC checks like with like -
 * and sends them to the PC. The PC does NOT learn from them straight away: it
 * raises an approval card, and only approving it replaces the voice print.
 * The phone keeps no copy of the clips once they are sent.
 *
 * Nothing here turns speech into text. The sentences are shown for the owner
 * to read; nobody checks the words, only the voice.
 */
object VoiceTraining {

    /**
     * Twelve short sentences, each about two to four seconds read aloud -
     * about two minutes in all, including the tapping.
     *
     * Chosen to cover different sounds rather than to mean anything: a
     * pangram (every letter), requests in an ordinary voice, questions (the
     * voice rises at the end), a run of "s" and "th" sounds, numbers and
     * colours. Four start with "Hey Atlas": the PC learns from those how
     * the owner says the wake word (its "hey Atlas" check), and the rest
     * teach it what the owner sounds like saying anything else. More, and
     * more varied, sentences than the old five give the voice print a
     * steadier middle and the PC more to measure the owner's own spread by.
     */
    val SENTENCES: List<String> = listOf(
        "Hey Atlas, what's on my calendar today?",
        "The quick brown fox jumps over the lazy dog.",
        "Please remind me to call my sister on Thursday.",
        "Hey Atlas, turn the lights down a little.",
        "What is the weather going to be like this weekend?",
        "Six thick thistle sticks stood by the gate.",
        "Hey Atlas, play some quiet music.",
        "I'd like a cup of tea with milk, no sugar.",
        "How long will it take to drive into town?",
        "Hey Atlas, set a timer for ten minutes.",
        "My favourite colours are red, green and blue.",
        "Good morning, it's nice to hear your voice again.",
    )

    /** This phone's microphone, as the PC names it. */
    const val MIC = JarvisApi.MIC_PHONE

    /**
     * For the "someone else" check: three sentences for another person to
     * read, so the PC can see how close a different voice gets.
     */
    val OTHER_SENTENCES: List<String> = listOf(
        "Hey Atlas, what time is it?",
        "Can you read me the news headlines?",
        "Turn the heating up a couple of degrees.",
    )

    /**
     * The PC's limits (`jarvis_voice_enroll.py`: MIN_SECONDS, MAX_SECONDS).
     * Checked here too so a clip the PC would refuse is redone now, while the
     * owner is still holding the phone, rather than after sending all five.
     */
    const val MIN_SECONDS = 1.0f
    const val MAX_SECONDS = 10.0f

    /**
     * All the clips together, at most (`jarvis_voice_enroll.py`
     * MAX_TOTAL_SECONDS): twelve long clips would not fit in one request.
     */
    const val MAX_TOTAL_SECONDS = 80.0f

    /** Quiet this long after speech ends one take. Long enough for a comma or a breath. */
    const val STOP_AFTER_QUIET_SECONDS = 1.5f

    /** The end of one take: speech, then [STOP_AFTER_QUIET_SECONDS] of quiet. Never before speech. */
    fun autoStop(): TurnEnd = TurnEnd(
        graceSeconds = MAX_SECONDS,
        maxPauseSeconds = STOP_AFTER_QUIET_SECONDS,
        maxSeconds = MAX_SECONDS,
        useModel = false,
    )

    /** One buffer of a take: true when the sentence has been said and the take may end. */
    fun saidIt(end: TurnEnd, level: Float, seconds: Float): Boolean =
        end.push(level, seconds) == TurnEnd.Step.END && end.heardSpeech

    /** The first screen, word for word. */
    const val INTRO =
        "Read these 12 short sentences so Atlas learns what you sound like, and how you say \"" +
            OrtWakeModels.WAKE_PHRASE + "\", and can check that it is you. Not every time: by " +
            "default, Atlas Live started on an unlocked phone does not check (Voice settings, " +
            "\"Checking your voice\"). It takes about two minutes."

    const val INTRO_DETAIL =
        "Find a quiet spot and speak normally, at the distance you usually hold the phone. " +
            "Your PC will then ask you to approve the change on an approval card - nothing " +
            "changes until you do. The recordings are deleted from this phone as soon as " +
            "they are sent, and from the PC once the card is answered."

    const val AFTER_SENDING = "Sent. A card is waiting to finish it. " + Approvals.WHERE

    /** One recorded sentence, held in memory only until it is sent. */
    class Clip(val wav: ByteArray, val seconds: Float)

    /** What the recorder produced, without the recorder's Android types. */
    sealed interface Take {
        class Captured(val wav: ByteArray, val seconds: Float) : Take

        /** @param needsPermission the microphone permission is what is missing. */
        data class Failed(val message: String, val needsPermission: Boolean = false) : Take
    }

    /** What pressing Send came to. [accepted] means a card is now up on the PC. */
    data class SendResult(val accepted: Boolean, val message: String)

    /** "3.4 s" - always a dot, whatever the phone's language, like the other readouts. */
    fun lengthLabel(seconds: Float): String = String.format(Locale.US, "%.1f s", seconds)

    /** Why this clip must be recorded again, or null when it is fine. */
    fun clipProblem(seconds: Float): String? = when {
        seconds < MIN_SECONDS ->
            "That was too short. Tap Record, read the whole sentence, then tap Stop."
        seconds > MAX_SECONDS ->
            "That was too long. Keep it under ${MAX_SECONDS.toInt()} seconds."
        else -> null
    }

    /**
     * Why "Send to your PC" cannot be pressed, or null when it can.
     *
     * The link comes first: a stale link is the app's standing rule for not
     * acting (the same `actionBlocker` every other write uses), and it is the
     * answer the owner can do something about from here.
     */
    fun sendBlocker(
        recorded: Int,
        total: Int,
        linkBlocker: String?,
        totalSeconds: Float = 0f,
    ): String? = when {
        linkBlocker != null -> linkBlocker
        recorded < total -> "Record all $total sentences first ($recorded done)."
        totalSeconds > MAX_TOTAL_SECONDS ->
            "The recordings are ${totalSeconds.toInt()} seconds in all; the most is " +
                "${MAX_TOTAL_SECONDS.toInt()}. Redo the longest ones a little quicker."
        else -> null
    }

    /** One line: is Atlas trained on the owner's voice, as the PC last said. */
    fun stateLine(status: VoiceStatus, answered: Boolean): String {
        val gate = status.gate
        return when {
            !answered -> "Your PC has not answered yet, so this is not known."
            !status.available -> "The voice part of Atlas is not running on your PC."
            gate.training.pending -> "Waiting for your approval. " + Approvals.WHERE
            gate.needsRetraining ->
                "Your PC's voice check changed since you trained it. Train your voice again."
            gate.prints.phone.trained ->
                "Trained on this phone, from ${plural(gate.prints.phone.samples, "sample")}."
            gate.enrolled -> "Trained, from ${plural(gate.samples, "sample")}." +
                gate.prints.general.coverage.let { if (it.isBlank()) "" else " $it" }
            gate.mode.trim().lowercase(Locale.ROOT) == "broad" ->
                "Not trained. Atlas is set to listen to anyone, so this is optional."
            else -> "Not trained yet. Until it is, Atlas will not act on anyone's voice."
        }
    }

    /**
     * The one warning about the basic check, or null when a real speaker model
     * is installed (or the PC has not answered - no claim either way then).
     *
     * Stronger than "less reliable" on purpose: the basic check compares how
     * loud each pitch band is, and when it was tried on four synthesised
     * voices (2026-09-23, backend/README.md "voice-enroll") it scored every
     * one of them above 0.9 against the others, where the bar is 0.35. It
     * stops silence and noise, not a stranger.
     */
    fun basicCheckLine(status: VoiceStatus, answered: Boolean): String? =
        if (answered && status.available && !status.gate.speakerModel) {
            "Using the basic voice check, which cannot reliably tell two people apart. " +
                "Install the better one on your PC for more reliable results."
        } else {
            null
        }

    /**
     * One line about the PC's microphone, or null when there is nothing
     * worth saying (the PC did not report per-microphone prints).
     */
    fun desktopLine(status: VoiceStatus, answered: Boolean): String? {
        val p = status.gate.prints
        if (!answered || !status.available || !(p.phone.trained || p.general.trained)) return null
        // One voice training (2026-12-05): "general" is used everywhere.
        return if (p.general.trained) {
            "Your phone and your PC use the same voice training."
        } else if (p.desktop.trained) {
            "The PC's microphone has its own voice print too."
        } else {
            "Your PC's own microphone uses this one until it is trained separately."
        }
    }

    /**
     * How the last voice card ended, or null if none has since the PC started.
     *
     * Since the stricter check (2026-09-24) the PC's `training.last` also
     * reports a card that changed a SETTING (very strict / balanced, private
     * answers), and rounds that were cancelled or ran out of time. [strict]
     * is the same `last`, read by [VoiceStrict.parse], which has the fields
     * that tell those apart - without it a denied setting card read "Last
     * training was denied", and a changed one "Last training:
     * setting_changed."
     */
    fun lastLine(last: VoiceTrainingLast?, strict: VoiceStrict.Last?, view: VoiceStrict.View? = null): String? {
        if (strict != null && strict.setting.isNotBlank()) return StrictVoice.lastLine(strict, view)
        return when {
            last?.outcome == "enrolled" && strict?.added == true ->
                "Your extra recordings were approved and added: the voice print now has " +
                    "${plural(last.samples, "sample")}." + wakeCheckSuffix(last.wakeCheck)
            last?.outcome == "cancelled" -> "The last training was cancelled. Nothing changed."
            last?.outcome == "expired" ->
                "The rounds your PC was holding were deleted after 15 minutes with no new " +
                    "round. Nothing changed."
            else -> lastLine(last)
        }
    }

    /** How the last training ended, or null if none has since the PC started. */
    fun lastLine(last: VoiceTrainingLast?): String? = when (last?.outcome) {
        null, "" -> null
        "enrolled" -> "Last training was approved: ${plural(last.samples, "sample")} saved." +
            wakeCheckSuffix(last.wakeCheck)
        "threshold_set" -> "The new setting was approved: voices must now score " +
            "${score(last.threshold)} to pass."
        "denied" -> "Last training was denied on the card. Nothing changed."
        "timed_out" -> "Nobody answered the last training card in time. Nothing changed."
        "refused" -> "Your PC refused the last training" + reasonSuffix(last.reason)
        "failed" -> "The last training failed" + reasonSuffix(last.reason)
        else -> "Last training: ${last.outcome}."
    }

    /** What to show after pressing Send, from the PC's answer. */
    fun replyLine(reply: VoiceTrainingReply): String = when {
        reply.error.isNotBlank() -> reply.error.trim().replaceFirstChar { it.uppercase() }
            .let { if (it.endsWith(".")) it else "$it." }
        reply.ok -> AFTER_SENDING
        else -> "Your PC did not say whether it got the recordings."
    }

    /** Whether the PC accepted the clips (a card is up, or was just answered). */
    fun accepted(reply: VoiceTrainingReply): Boolean = reply.ok && reply.error.isBlank()

    // ---------------------------------------- clearing the saved training
    // (2026-10-19, the owner's "clear previous voice training"): one more
    // mode on the existing route, ONE change_own_config card, nothing deleted
    // before it is approved. An older PC answers 400 "unknown mode", so the
    // screen only offers it when [VoiceStrict.View.clear] is true.

    /** `POST /api/voice/enroll`'s body for the clear - no new route. */
    const val CLEAR_BODY = """{"mode":"clear"}"""

    /** The button's own words (both apps use the same sentence). */
    const val CLEAR_LABEL = "Clear previous voice training"

    /** Said once the PC's own status reports the clear (its `last.outcome`). */
    const val CLEARED_LINE =
        "Your saved voice training is cleared. Train your voice again to use voice commands."

    /** What the ONE card does, in the owner's words. */
    const val CLEAR_WHAT_IT_DOES =
        "Deletes your saved voice training on your PC (used by your phone and this PC), " +
            "the \"Hey Atlas\" check built from those recordings, and the small notes it " +
            "kept from learning your voice in Live. It does not delete your custom speaking " +
            "voices, your chat history or your phone pairing. ONE card approves it: nothing " +
            "is deleted until you say yes, and voice commands and Atlas Live are refused " +
            "until you train your voice again."

    /** Said while a voice card is already waiting: a second one is never fired. */
    fun clearWaitingLine(view: VoiceStrict.View): String? = when {
        view.pendingKind.isBlank() -> null
        view.pendingKind == "clear" ->
            "A clear card is already waiting for your approval - approve or deny it first. " +
                "Nothing is deleted until you do, and a second clear cannot be asked for " +
                "while it waits."
        else ->
            "A voice card is already waiting for approval. Approve or deny that card first; " +
                "no second voice card can be raised while it waits."
    }

    /**
     * What the PC answered to the clear, in words for the screen. Mirrors
     * `jarvis_voice_enroll.stage_clear()`: 202 = ONE card is up (nothing
     * deleted yet); 200 `cleared: false` = nothing saved, no card raised; 409
     * `pending: true` = another card is already waiting; 409 `pending: false`
     * = the tier is not `ask`, so no card was raised; an error is the PC's
     * own sentence. It never reports success.
     */
    fun clearReply(reply: VoiceTrainingReply): SendResult = when {
        reply.error.isNotBlank() -> SendResult(false, reply.error.trim().replaceFirstChar { it.uppercase() }
            .let { if (it.endsWith(".")) it else "$it." })
        reply.pending -> SendResult(
            true,
            reply.message.ifBlank {
                "Approve the card ${Approvals.WHERE}. Nothing is deleted until you do."
            }.trim().let { if (it.endsWith(".")) it else "$it." },
        )
        reply.ok && !reply.cleared -> SendResult(
            false,
            reply.message.ifBlank {
                "There is nothing to clear: no saved voice training was found on this PC."
            }.trim().let { if (it.endsWith(".")) it else "$it." },
        )
        else -> SendResult(false, "Your PC did not say whether it cleared anything.")
    }

    /**
     * How the clear ended, from the PC's status `last` - only when that
     * outcome is newer than [sentAt], the moment this screen asked (the PC's
     * clock and this phone's are not the same, so this is a coarse
     * "after the request" test, never a success claimed on its own). A
     * denied or timed-out card leaves every file as it was; a failed delete
     * is never reported as cleared.
     */
    fun clearOutcomeLine(last: VoiceTrainingLast?, sinceAt: Double): String? {
        // `sinceAt` is the `last.at` the screen saw BEFORE it asked (0 when
        // none): only an outcome NEWER than that belongs to this clear, so a
        // phone clock and the PC clock never have to agree.
        if (last == null || last.at <= sinceAt) return null
        return when (last.outcome) {
            "cleared" -> CLEARED_LINE
            "denied" -> "You said no, so every saved voice file stays and nothing changed."
            "timed_out" -> "Nobody answered the clear card in time, so every saved voice file stays."
            "refused" -> "Your PC refused the clear" + reasonSuffix(last.reason)
            "failed" -> "The clear did not finish" + reasonSuffix(last.reason) +
                " Nothing is reported as cleared while a saved file remains."
            else -> null
        }
    }

    // ------------------------------------------------ the "someone else" check

    /** What the PC said about the other person's clips, in plain words. */
    data class CheckResult(val ok: Boolean, val message: String, val suggested: Double? = null)

    /** Offered only when the PC is new enough ([com.jarvis.client.net.VoiceTrainingState.calibrate]) and a print exists. */
    fun canCheck(status: VoiceStatus, answered: Boolean): Boolean =
        answered && status.available && status.gate.training.calibrate &&
            (status.gate.prints.phone.trained || status.gate.prints.general.trained)

    const val CHECK_INTRO =
        "Want to make sure Atlas turns other people away? Ask someone else to read 3 " +
            "sentences into this phone. Your PC compares them with your voice and suggests a " +
            "setting. Nothing changes unless you approve it."

    /** The result, from the PC's answer. */
    fun checkResult(c: VoiceCalibration): CheckResult {
        if (c.error.isNotBlank()) {
            return CheckResult(false, c.error.trim().replaceFirstChar { it.uppercase() }
                .let { if (it.endsWith(".")) it else "$it." })
        }
        if (!c.ok) return CheckResult(false, c.message.ifBlank { "Your PC could not compare the voices." })
        val theirs = c.scores.filterNotNull()
        val passed = theirs.count { it >= c.threshold }
        val head = when {
            theirs.isEmpty() -> "None of the clips could be scored."
            passed == 0 -> "Good: none of their ${theirs.size} clips would pass as you now."
            else -> "$passed of their ${theirs.size} clips would pass as you now."
        }
        val tail = when {
            c.suggested != null && c.suggested > c.threshold + 0.005 ->
                " A stricter setting, ${score(c.suggested)} (now ${score(c.threshold)}), would " +
                    "turn them away and still let you in."
            c.suggested != null -> " Your current setting already sits between you and them."
            else -> " " + c.message.ifBlank { "Their voice came too close to yours to suggest a stricter setting." }
        }
        return CheckResult(true, head + tail, c.suggested?.takeIf { it > c.threshold + 0.005 })
    }

    /** "0.52" - always a dot. */
    fun score(v: Double): String = String.format(Locale.US, "%.2f", v)

    private fun wakeCheckSuffix(wakeCheck: String): String = when {
        wakeCheck.isBlank() -> ""
        // The phrase comes from the ONE constant beside the model file, so
        // this sentence cannot name a phrase the phone's own spotter lacks.
        wakeCheck.startsWith("built") ->
            " Its \"${OrtWakeModels.WAKE_PHRASE}\" check was built too."
        // Said while the PC is still building it (it can take a minute).
        wakeCheck.startsWith("being built") ->
            " Its \"${OrtWakeModels.WAKE_PHRASE}\" check is still being built."
        wakeCheck.startsWith("kept") ->
            " A new \"${OrtWakeModels.WAKE_PHRASE}\" check could not be built (" +
                wakeCheck.substringAfter(": ", "no reason given").trimEnd('.') +
                "), so your earlier one is still used. If \"${OrtWakeModels.WAKE_PHRASE}\" " +
                "stops hearing you, clear your voice training and train again."
        else -> " Its \"${OrtWakeModels.WAKE_PHRASE}\" check was not built (" +
            wakeCheck.removePrefix("not built").trimStart(':', ' ').trimEnd('.') + ")."
    }

    private fun reasonSuffix(reason: String): String =
        if (reason.isBlank()) "." else ": ${reason.trim().trimEnd('.')}."

    private fun plural(n: Int, word: String) = if (n == 1) "1 $word" else "$n ${word}s"
}
