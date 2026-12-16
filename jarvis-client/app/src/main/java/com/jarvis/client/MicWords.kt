package com.jarvis.client

/**
 * Why the talk button cannot start a clip, in words, said where the button is.
 *
 * The owner, 2026-10-13: "the mic button in the bottom right hand corner of
 * the android app doesnt work if i tap it or hold it down". That report had
 * TWO causes, and this file first only named the second one.
 *
 *  - The button really was cancelling every press. Its `pointerInput` was
 *    keyed on `capturing`, and `onBegin()` flips capturing within a frame, so
 *    the key change restarted the gesture mid-press; the restarted gesture's
 *    `finally` saw no release and ran the teardown branch, `onCancel()`. Fixed
 *    on 2026-10-25 in [com.jarvis.client.ui.parts.VoiceButton] (keys on
 *    `enabled` only, capturing read through `rememberUpdatedState`, decision in
 *    [com.jarvis.client.ui.parts.VoicePress]). A tap now starts a recording
 *    that outlives the tap; it does NOT send until the second tap or a pause.
 *  - On top of that, a disabled microphone said nothing about why. The button
 *    is disabled whenever `state.link != LinkState.CONNECTED ||
 *    state.streaming` (and, since 2026-11-13, NOT while a press would stop the
 *    reply being spoken - see [heldLine]'s `bargeIn`), and home never said
 *    which. That is the defect this file
 *    fixes: every reason a tap can do nothing is named here, in the order a tap
 *    meets them, and the words are pure so a JVM test can hold them still.
 *
 * This is the same shape as [LinkWords.composerHeldLine], which was added on
 * 2026-10-10 for the identical fault on Send: a greyed control that never
 * reaches the runtime's own blocker, so the runtime's sentence is never shown.
 *
 * What this file deliberately does NOT do: re-enable the button. The link gate
 * is correct behaviour (rule 4 - nothing acts on a link that cannot be
 * trusted), and the voice-not-offered gate is the PC's own answer. Naming the
 * reason is the fix; loosening a gate is not.
 */
object MicWords {

    /**
     * An answer is on its way in or out. The button is greyed for exactly the
     * same span as the composer's Send becomes Stop, so the fix is the other
     * button's, named rather than implied.
     */
    const val ANSWERING =
        "Atlas is answering. Tap Stop, or wait for it to finish, then hold the microphone."

    /**
     * The microphone permission is not held.
     *
     * A tap in this state launches Android's own dialog (`MainActivity`'s
     * `beginVoice` -> `micPermission.launch(RECORD_AUDIO)`), and the capture
     * starts by itself if the owner allows it - so on a first tap the dialog
     * IS the answer, and this line explains the tap that appeared to do
     * nothing. After a denial - and after a permanent denial, where Android
     * shows no dialog at all and the callback simply reports `granted =
     * false` - every later tap does nothing whatsoever and says nothing. That
     * second case is the silent one, and it is why this line exists.
     */
    const val NO_PERMISSION =
        "This phone has not allowed the microphone. Allow it in Android's app settings, then hold " +
            "the microphone again."

    /**
     * The PC has not offered the talk button: `canPushToTalk` is false, which
     * is the voice check not being trained there yet (or no speech-to-text
     * engine). The PC's own words for it are on Checks, then "Train my voice";
     * this line is the door to them, not a second explanation.
     */
    const val NOT_OFFERED =
        "Your PC has not offered the microphone yet - that needs your voice trained. Open " +
            "Checks, then Train my voice."

    /**
     * The reason the talk button cannot start a clip right now, or null when
     * it can. The order is the order a tap meets the reasons:
     *
     *  1. the link is not up - the words could not be checked or sent anyway,
     *     and this is the same sentence the rest of Home already shows under a
     *     control it has greyed for the link;
     *  2. the microphone is not allowed on this phone;
     *  3. an answer is already streaming - unless this press is a barge-in
     *     that will stop the reply being spoken ([bargeIn]);
     *  4. the PC has not offered push-to-talk.
     *
     * @param voiceOffered `VoiceStatus.canPushToTalk` - false on a PC whose
     *   voice check is not trained, and on one with no transcription engine.
     * @param bargeIn this press will stop the reply that is still arriving:
     *   "Stop speaking when I press the mic" is ON and Jarvis is speaking
     *   ([com.jarvis.client.voice.MicBargeIn]). Then the button is enabled and
     *   [ANSWERING] is not shown, because "wait for it to finish" is no longer
     *   what the press does.
     * @param hearsOnPhone "Hear me on this phone while my PC is off" is not Off
     *   (2026-12-14): the link being down no longer holds the button, because
     *   the clip is heard on this phone and never sent.
     */
    fun heldLine(
        link: LinkState,
        streaming: Boolean,
        micAllowed: Boolean,
        voiceOffered: Boolean,
        bargeIn: Boolean = false,
        hearsOnPhone: Boolean = false,
    ): String? = when {
        link != LinkState.CONNECTED && !hearsOnPhone -> LinkWords.composerHeldLine(link)
        !micAllowed -> NO_PERMISSION
        // Still the answer's own sentence when this press could not stop it.
        streaming && !bargeIn -> ANSWERING
        !voiceOffered -> NOT_OFFERED
        else -> null
    }

    /**
     * The line shown while the clip is with the PC - `VoiceSession.Phase.VERIFYING`
     * - after it was sent and before an answer starts.
     *
     * It used to read "Checking it's you…", and that is now a lie on the one
     * surface the owner asked about (2026-11-02): *"when i do the mic press to
     * make a short verbal message to jarvis, dont have it confirm my voice
     * through the voice id"*. A mic press from the phone is not put to the
     * voice print any more, while "hey Jarvis" clips and Jarvis Live still
     * are, and this one line is shared by all of them. So it says what the PC
     * is doing on every path - hearing the clip and making the words - and
     * claims nothing about a check. See `backend/jarvis_speech.py`'s
     * `_QuickMessage` for the rule; `MicWordsTest` and `AuditPlumbingTest`
     * hold this sentence and its use.
     */
    const val WAITING = "Hearing you…"
}
