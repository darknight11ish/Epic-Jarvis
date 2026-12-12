package com.jarvis.client.voice

import com.jarvis.client.net.Approvals
import com.jarvis.client.net.Heard
import com.jarvis.client.net.VoiceStatus

/**
 * The wake word's decisions that need no Android: when this phone may listen,
 * when it may send, and what a verdict from the desktop means. Unit-tested
 * in `WakeRulesTest`.
 */
object WakeRules {

    /** What the listener does with the desktop's answer to a wake-word clip. */
    enum class Verdict {
        /** "Hey Atlas, ..." from the owner, transcribed: answered like push-to-talk. */
        ANSWER,

        /** "Hey Atlas." on its own: record the next sentence and send that. */
        AWAKE,

        /** Not addressed to Jarvis, or not the owner: dropped without a word. */
        IGNORE,

        /** The desktop cannot take wake-word clips right now (switched off, no model): stop listening. */
        STOP,

        /**
         * "Hey Atlas" was heard from the owner, but the command after it was
         * too short to check: show the PC's own sentence ([Heard.message]),
         * send nothing. The desktop's quickbar does the same (main.js,
         * "voice-heard"). A short clip WITHOUT the phrase could be anyone in
         * the room, so that one stays [IGNORE].
         */
        TOO_SHORT,
    }

    fun verdict(h: Heard): Verdict = when {
        !h.available -> Verdict.STOP
        h.tooShort && h.wakeHeard -> Verdict.TOO_SHORT
        h.tooShort -> Verdict.IGNORE
        h.awake && h.owner -> Verdict.AWAKE
        h.wakeHeard && h.owner -> Verdict.ANSWER
        else -> Verdict.IGNORE
    }

    /**
     * Whether this phone may listen for "Hey Atlas" at all. Null means yes;
     * otherwise the sentence to show.
     *
     * docs/WAKE-WORD.md §4 step 5: a wake-word capture is never made while the
     * desktop says the wake word is off - the client half of the desktop's
     * own refusal, so it never relies on being told no. An unanswered status
     * is not "on".
     */
    fun mayListen(answered: Boolean, status: VoiceStatus): String? = when {
        !answered ->
            "The desktop has not answered, so this phone cannot tell whether \"Hey Atlas\" is on."
        !status.wakeWordOn ->
            "\"Hey Atlas\" is off on your desktop. Turn it on first - it asks for your approval."
        else -> null
    }

    /**
     * Whether a clip may be sent now. Also refused while the event stream is
     * stale (rule 4: nothing acts on a link that may be dead or out of date);
     * the listener keeps listening and says why it did not send.
     */
    fun mayPost(answered: Boolean, status: VoiceStatus, stale: Boolean): String? =
        (if (!answered) OUTAGE_NOT_SENT else mayListen(answered, status))
            ?: if (stale) {
                "Heard \"Hey Atlas\", but the link to your desktop is down, so nothing was sent."
            } else {
                null
            }

    /**
     * What a status read made WHILE ALREADY LISTENING means. Null: keep
     * listening; otherwise the sentence to stop with.
     *
     * Only the desktop's own "off" stops it. An unanswered read - the PC
     * asleep, the phone between Wi-Fi and mobile data, the private network
     * reconnecting - used to stop listening for good, and Android lets only
     * the app's own screen start it again, so one blip at night left "Hey
     * Atlas" dead until the app was next opened (the review of 2026-12-12).
     * Now the phone keeps listening on its own and sends nothing:
     * [mayPost] still refuses every clip while the PC has not answered, so
     * no audio leaves the phone during the outage either way. Starting still
     * needs an answer ([mayListen]): an unanswered status is not "on".
     */
    fun stopWhileListening(answered: Boolean, status: VoiceStatus): String? =
        if (answered) mayListen(true, status) else null

    /** How long until the next status read while listening: soon during an outage, so it recovers quickly. */
    fun checkEveryMs(answered: Boolean): Long = if (answered) STATUS_EVERY_MS else OUTAGE_RETRY_MS

    /**
     * The threshold to listen with. The PC's own while it answers; through an
     * outage, the last one it gave ([last]), not the default an unanswered
     * read leaves behind - so a bar the owner tuned holds while the PC is away.
     */
    fun heldThreshold(answered: Boolean, status: VoiceStatus, last: Float): Float =
        if (answered) threshold(status) else last

    /** The notification while listening through an outage. */
    const val OUTAGE_LISTENING =
        "Your PC can't be reached right now. Still listening here, but nothing is sent until it's back."

    /** Heard during an outage: nothing was recorded or sent. */
    const val OUTAGE_NOT_SENT =
        "Heard \"Hey Atlas\", but your PC can't be reached, so nothing was sent."

    const val STATUS_EVERY_MS = 5 * 60 * 1000L
    const val OUTAGE_RETRY_MS = 60 * 1000L

    /**
     * Whether asking the desktop to change the wake word may go now. Null means
     * yes; otherwise the sentence to show, and nothing is sent.
     *
     * Turning it ON raises a `change_own_config` approval card, so it is held
     * on a stale or dropped link exactly like every other card-raising action
     * (rule 4) - [linkBlocker] is the runtime's `actionBlocker()`. Turning it
     * OFF is never held: it only closes things, and must not wait on a link.
     */
    fun requestBlocker(enabled: Boolean, linkBlocker: String?): String? =
        if (enabled) linkBlocker else null

    /** The desktop's threshold, held inside the range anyone would mean. */
    fun threshold(status: VoiceStatus): Float = status.wake.threshold.toFloat().coerceIn(0.1f, 0.99f)

    /**
     * What to tell the owner after asking the desktop to turn the wake word
     * on or off, from what the desktop reports AFTERWARDS. Null: it did.
     */
    fun afterRequest(enabled: Boolean, nowOn: Boolean, pending: Boolean): String? = when {
        enabled == nowOn -> null
        enabled && pending ->
            "A card to turn it on is waiting. ${Approvals.WHERE} Nothing changes until you do."
        enabled ->
            "The desktop did not raise an approval card, so \"Hey Atlas\" is still off. " +
                "Its settings may not allow it (change_own_config must be \"ask\")."
        else ->
            // The honest version of the failure the re-read exists for.
            "The desktop accepted the change but still reports the wake word ON. " +
                "It may need restarting before it takes effect."
    }
}
