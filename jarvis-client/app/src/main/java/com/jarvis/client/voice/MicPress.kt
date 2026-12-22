package com.jarvis.client.voice

/**
 * What a press of the mic button does while Atlas is busy (2026-12-21) - the
 * three-way choice that replaced "Stop speaking when I press the mic".
 *
 * The PC keeps the one value (`GET/POST /api/mic-press`,
 * backend/jarvis_mic_press.py); this phone remembers the last one it heard.
 * A change asked for in chat raises an approval card there; this phone's own
 * Settings tap does not.
 *
 *  - [Mode.QUEUE] (the default): record the new message while the current turn
 *    carries on, then put the words in the follow-up list
 *    ([com.jarvis.client.net.FollowUpQueue]).
 *  - [Mode.STOP]: stop speaking and listen - the old switch's ON.
 *  - [Mode.WAIT]: do nothing until the answer is finished - the old OFF.
 *
 * Pure, no Android: `MicPressTest` holds [decide] and the words.
 */
object MicPress {

    enum class Mode(val id: String, val label: String) {
        QUEUE("queue", "Queue my message"),
        STOP("stop", "Stop speaking and listen"),
        WAIT("wait", "Do nothing until finished"),
    }

    val DEFAULT = Mode.QUEUE

    /** Shown while a queued message is being recorded. */
    const val RECORDING = "Recording a message to send next."

    /** The setting's name, the same words as the PC and the desktop. */
    const val NAME = "Mic button while Atlas is busy"

    fun of(id: String?): Mode = Mode.entries.firstOrNull { it.id == id } ?: DEFAULT

    fun describe(mode: Mode): String = when (mode) {
        Mode.QUEUE ->
            "While Atlas is thinking or speaking, a press records a new message without " +
                "stopping the answer. Atlas's voice pauses while you record, so it is not " +
                "heard on the clip. Your words wait with the messages under the typing box " +
                "and go when the answer is finished."
        Mode.STOP ->
            "While Atlas is speaking, a press stops the reply at once and listens for what " +
                "you say next. While it is still thinking, the press does nothing."
        Mode.WAIT ->
            "A press does nothing until the answer is finished. Tap Stop, or wait, then talk."
    }

    const val NOTE =
        "One choice for your PC and your phone. You can also say or type \"set the mic button " +
            "while Atlas is busy to do nothing\" - that asks with a card first."

    /** What a press means right now. */
    enum class Press {
        /** Nothing is going on: an ordinary voice turn. */
        NORMAL,

        /** Record a message for the follow-up list; the current turn is untouched. */
        QUEUE,

        /** Stop the reply, drop the old turn and listen. */
        INTERRUPT,

        /** Nothing is recorded. */
        REFUSED,
    }

    /**
     * @param turnRunning a voice turn has not finished ([VoiceSession] job).
     * @param capturing that turn (or a queued clip) is recording right now.
     * @param speaking the reply on this phone is making a sound.
     * @param chatBusy a typed answer is arriving, or the waiting list is
     *   handing over its next message.
     */
    fun decide(
        mode: Mode,
        turnRunning: Boolean,
        capturing: Boolean,
        speaking: Boolean,
        chatBusy: Boolean,
    ): Press = when {
        capturing -> Press.REFUSED
        !turnRunning && !chatBusy -> Press.NORMAL
        mode == Mode.QUEUE -> Press.QUEUE
        mode == Mode.STOP && turnRunning && speaking -> Press.INTERRUPT
        else -> Press.REFUSED
    }

    /**
     * May the button be pressed while an answer is arriving? The button's own
     * enabled state on Home - so a button that looks pressable and a press
     * that acts cannot disagree.
     */
    fun pressable(mode: Mode, speaking: Boolean): Boolean =
        mode == Mode.QUEUE || (mode == Mode.STOP && speaking)
}
