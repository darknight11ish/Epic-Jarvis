package com.jarvis.client.offline.speech

import com.jarvis.client.localai.LocalAiFlagStore
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/**
 * Hearing the owner ON THIS PHONE while the PC is off (the owner's choice of
 * 2026-12-14, "fast draft on the phone, PC polishes", and "as another setting:
 * Android's own offline speech instead, blocked from ever sending audio to
 * Google").
 *
 * THIS IS A DELIBERATE EXCEPTION to the standing rule "a client must not do
 * speech-to-text" (decisions.d/2026-12-14-phone-speech-while-pc-off.md). It is
 * kept as narrow as the owner's ask:
 *  - Only while the PC cannot be reached. With the PC up, the clip goes to the
 *    PC exactly as before and the PC writes the words (`client_stt_allowed`
 *    stays false: the PC never trusts words this phone made).
 *  - Only the talk button, and only on a phone that was UNLOCKED at the press.
 *    With the PC away nobody checks the voice, so a locked phone, "Hey Atlas"
 *    and hands-free never reach this.
 *  - Nothing leaves the phone: the built-in model runs here, and Android's
 *    recognizer is the ON-DEVICE one, which by Android's contract uses no
 *    network.
 *  - The words only ever reach this phone's own tools and model, which can set
 *    a timer, keep a note or answer from what the model knows. Nothing is
 *    sent anywhere and nothing is approved.
 *
 * The setting has three answers ([Engine]). It is stored as two flags in the
 * Local AI preference file, so it needs no new storage.
 */
class PhoneSpeechSettings(private val store: LocalAiFlagStore) {

    enum class Engine {
        /** The phone does not hear you while your PC is off (the old behaviour). */
        PC_ONLY,

        /** Atlas's own small speech model, on this phone. */
        PHONE_MODEL,

        /** Android's own speech, forced to on-device only. */
        ANDROID_OFFLINE,
    }

    val engine: Engine
        get() = when {
            !store.readBoolean(KEY_ON, DEFAULT_ON) -> Engine.PC_ONLY
            store.readBoolean(KEY_ANDROID, DEFAULT_ANDROID) -> Engine.ANDROID_OFFLINE
            else -> Engine.PHONE_MODEL
        }

    fun setEngine(engine: Engine) {
        store.writeBoolean(KEY_ON, engine != Engine.PC_ONLY)
        if (engine != Engine.PC_ONLY) store.writeBoolean(KEY_ANDROID, engine == Engine.ANDROID_OFFLINE)
        writes.value = writes.value + 1
    }

    companion object {
        const val KEY_ON = "phone_speech"
        const val KEY_ANDROID = "phone_speech_android"

        /** On: the owner chose it. It does nothing until the PC is unreachable. */
        const val DEFAULT_ON = true

        /** His first pick is the built-in model; Android's is the other setting. */
        const val DEFAULT_ANDROID = false

        private val writes = MutableStateFlow(0L)

        /** Climbs on every write, so a screen redraws when the setting changes elsewhere. */
        val changes: StateFlow<Long> = writes.asStateFlow()
    }
}

/** Every sentence this feature shows or says. Plain words, held still by `PhoneSpeechTest`. */
object PhoneSpeechWords {
    const val LABEL = "Hear me on this phone while my PC is off"

    fun choice(engine: PhoneSpeechSettings.Engine): String = when (engine) {
        PhoneSpeechSettings.Engine.PC_ONLY -> "Off"
        PhoneSpeechSettings.Engine.PHONE_MODEL -> "Atlas's speech model"
        PhoneSpeechSettings.Engine.ANDROID_OFFLINE -> "Android's offline speech"
    }

    fun detail(engine: PhoneSpeechSettings.Engine): String = when (engine) {
        PhoneSpeechSettings.Engine.PC_ONLY ->
            "With your PC off, the microphone waits for it. Your PC writes down everything you say."
        PhoneSpeechSettings.Engine.PHONE_MODEL ->
            "With your PC off, Atlas's own small speech model on this phone writes down what you " +
                "say. It understands English only. Nothing leaves the phone. With your PC on, your " +
                "PC still does it."
        PhoneSpeechSettings.Engine.ANDROID_OFFLINE ->
            "With your PC off, Android's speech writes down what you say, on this phone only: it is " +
                "never allowed to send your voice to Google. It needs Android's offline language " +
                "pack. With your PC on, your PC still does it."
    }

    const val HEARING = "Hearing you on this phone…"

    /** Said before an answer from the phone's model, so it is never taken for Atlas on the PC. */
    const val SPOKEN_LEAD = "From this phone: "

    /**
     * The line to SAY for a line shown in the chat: the phone model's written
     * label ([com.jarvis.client.localai.PhoneFallbackWords.PREFIX]) is too long
     * to hear, so it becomes [SPOKEN_LEAD]. Tool lines already say they were
     * done on this phone.
     */
    fun spoken(chatLine: String): String {
        val label = com.jarvis.client.localai.PhoneFallbackWords.PREFIX
        return if (chatLine.startsWith(label)) SPOKEN_LEAD + chatLine.removePrefix(label).trim() else chatLine
    }

    /** Shown above the words the phone wrote, so they are never mistaken for the PC's. */
    const val HEARD_PREFIX = "Heard on this phone: "

    const val LOCKED =
        "Your PC is off, and this phone only listens to you itself while it is unlocked. Unlock " +
            "it and press the microphone again."

    const val NO_MODEL =
        "Your PC is off, and Atlas's speech model is not on this phone yet. To get it, open Local " +
            "AI from Home's More menu and tap Download under \"Atlas's speech model on this phone\". " +
            "Or say or type \"use Android speech when my PC is off\" to use Android's offline " +
            "speech instead."

    const val MODEL_WOULD_NOT_START =
        "Your PC is off, and Atlas's speech model would not start on this phone. Say or type " +
            "\"use Android speech when my PC is off\" to use Android's offline speech instead."

    const val MODEL_FAILED =
        "Your PC is off, and Atlas's speech model on this phone stopped before it finished. " +
            "Nothing was sent. Try again, or type your question."

    const val ANDROID_UNAVAILABLE =
        "Your PC is off, and this phone has no Android offline speech. Type your question instead."

    fun noLanguagePack(language: String): String =
        "Your PC is off, and Android's offline speech for $language is not on this phone. Add it " +
            "in Android's settings under offline speech or speech recognition languages, then " +
            "try again. Nothing was sent."

    const val HEARD_NOTHING = "I didn't catch any words. Try again a little closer to the phone."

    fun failed(code: Int): String =
        "Android's offline speech stopped with error $code. Nothing was sent. Type your question " +
            "instead."

    const val NOTHING_TO_DO =
        "I heard you on this phone, but with your PC off I can only set timers, alarms and " +
            "reminders, keep notes, and answer with the phone's model once it is on. Say \"turn " +
            "on the phone's model\" to use it."

    const val SAID_PHONE_MODEL =
        "With your PC off, Atlas's own speech model on this phone will write down what you say. " +
            "Nothing leaves the phone."
    const val SAID_ANDROID =
        "With your PC off, Android's offline speech on this phone will write down what you say. " +
            "It is never allowed to send your voice to Google."
    const val SAID_OFF = "With your PC off, this phone won't listen to you itself. It waits for your PC."

    fun stateLine(engine: PhoneSpeechSettings.Engine): String = when (engine) {
        PhoneSpeechSettings.Engine.PC_ONLY ->
            "This phone doesn't listen to you itself while your PC is off. Say \"hear me on this " +
                "phone when my PC is off\" to change that."
        PhoneSpeechSettings.Engine.PHONE_MODEL ->
            "While your PC is off, Atlas's own speech model on this phone writes down what you " +
                "say. Say \"use Android speech when my PC is off\" to switch."
        PhoneSpeechSettings.Engine.ANDROID_OFFLINE ->
            "While your PC is off, Android's offline speech on this phone writes down what you " +
                "say. Say \"use Atlas's speech when my PC is off\" to switch."
    }
}

/**
 * When the phone may hear the owner itself. Pure, so a JVM test holds it.
 */
object PhoneSpeechRules {

    enum class Verdict {
        /** Send the clip to the PC as always. */
        PC,

        /** Turn it into words on this phone. */
        PHONE,

        /** The PC is away and the phone was locked at the press: say [PhoneSpeechWords.LOCKED]. */
        LOCKED,
    }

    /**
     * @param talkButton the clip came from the phone's own talk button (not
     *   "Hey Atlas", Live or hands-free).
     * @param pcAway the link is not up, or a send just failed as "PC cannot be
     *   reached" ([com.jarvis.client.localai.PhoneFallbackPolicy.pcUnreachable]).
     */
    fun verdict(
        engine: PhoneSpeechSettings.Engine,
        talkButton: Boolean,
        unlockedAtPress: Boolean,
        pcAway: Boolean,
    ): Verdict = when {
        engine == PhoneSpeechSettings.Engine.PC_ONLY || !talkButton || !pcAway -> Verdict.PC
        !unlockedAtPress -> Verdict.LOCKED
        else -> Verdict.PHONE
    }

    /** Whether the talk button may be pressed while the link is down. */
    fun micWithoutLink(engine: PhoneSpeechSettings.Engine): Boolean = engine != PhoneSpeechSettings.Engine.PC_ONLY
}

/** What a speech engine on this phone gave back. */
sealed interface PhoneHeard {
    data class Words(val text: String) : PhoneHeard

    /** Nothing usable; [why] is the sentence to show. */
    data class No(val why: String) : PhoneHeard
}

/**
 * "use Android speech when my PC is off", "use Atlas's speech when my PC is
 * off", "don't hear me on this phone", "how do you hear me when my PC is
 * off?" - typed or spoken. Whole sentences only, so an ordinary question is
 * never taken.
 */
object PhoneSpeechCommand {

    sealed interface Asked {
        data class Use(val engine: PhoneSpeechSettings.Engine) : Asked
        data object Ask : Asked
    }

    private val ANDROID = setOf(
        "use android speech when my pc is off",
        "use android's speech when my pc is off",
        "use android offline speech",
        "use android's offline speech",
        "use android speech",
        "switch to android speech",
        "switch to android's offline speech",
    )
    private val MODEL = setOf(
        "use atlas's speech when my pc is off",
        "use atlas speech when my pc is off",
        "use atlas's speech model",
        "use the phone's speech model",
        "use the phone speech model",
        "switch to atlas's speech",
        "switch to the phone's speech model",
        "hear me on this phone when my pc is off",
        "listen to me on this phone when my pc is off",
    )
    private val OFF = setOf(
        "don't hear me on this phone",
        "do not hear me on this phone",
        "don't hear me on this phone when my pc is off",
        "stop hearing me on this phone",
        "turn off phone speech",
        "only my pc should hear me",
    )
    private val ASK = setOf(
        "how do you hear me when my pc is off",
        "what speech do you use when my pc is off",
        "is phone speech on",
    )

    fun parse(text: String): Asked? {
        val t = text.trim().lowercase()
            .replace('’', '\'')
            .trimEnd('.', '!', '?')
            .removePrefix("please ")
            .removeSuffix(" please")
            .trim()
        return when (t) {
            in ANDROID -> Asked.Use(PhoneSpeechSettings.Engine.ANDROID_OFFLINE)
            in MODEL -> Asked.Use(PhoneSpeechSettings.Engine.PHONE_MODEL)
            in OFF -> Asked.Use(PhoneSpeechSettings.Engine.PC_ONLY)
            in ASK -> Asked.Ask
            else -> null
        }
    }

    fun said(engine: PhoneSpeechSettings.Engine): String = when (engine) {
        PhoneSpeechSettings.Engine.PC_ONLY -> PhoneSpeechWords.SAID_OFF
        PhoneSpeechSettings.Engine.PHONE_MODEL -> PhoneSpeechWords.SAID_PHONE_MODEL
        PhoneSpeechSettings.Engine.ANDROID_OFFLINE -> PhoneSpeechWords.SAID_ANDROID
    }
}

/**
 * What the voice path needs from the runtime to hear and answer on this phone
 * while the PC is off. The runtime builds it; `VoiceSession` only calls it.
 */
interface PhoneHearing {
    /** The setting as it is right now. */
    val engine: PhoneSpeechSettings.Engine

    /** Whether the link to the PC is up at all. */
    fun linkUp(): Boolean

    /** The clip turned into words on this phone, by the engine the owner chose. */
    suspend fun words(wav: ByteArray): PhoneHeard

    /**
     * The words answered on this phone only (its commands, its tools, then its
     * model), and the line to say; null when the phone has nothing to do with
     * them. Also puts the question and answer in the chat.
     */
    suspend fun answer(text: String): String?
}
