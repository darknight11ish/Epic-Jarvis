package com.jarvis.client.voice

import com.jarvis.client.net.Approvals
import com.jarvis.client.net.VoiceStrict
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import java.util.Locale
import kotlin.math.roundToInt

/**
 * The voice check's two settings, the guided repeat test and the "how often
 * did I have to say it again" numbers - the words and the rules, with no
 * Android in them (`StrictVoiceTest`).
 *
 * THE TWO SETTINGS (docs/JARVIS-API.md section 16, the owner's decisions).
 *
 * - How strict: VERY STRICT (the default) or BALANCED. Very strict turns
 *   other people away more reliably and asks for a little more speech;
 *   balanced asks the owner to repeat less.
 * - Private answers: STAY ON SCREEN (the default) or VOICE CHECK IS ENOUGH -
 *   read an answer from email, the calendar or notes aloud when the voice
 *   passed. The second is only offered while the check is very strict;
 *   choosing balanced puts private answers back on screen.
 * - What Jarvis remembers (added 2026-09-24, the owner's choice: "looser
 *   now, with a setting to make it more strict"): answers that use it are
 *   READ ALOUD by default, or KEPT ON SCREEN. Offered only when the PC
 *   reports the setting.
 * - Sensitive saved facts (the owner's decision, 2026-09-24): an answer that
 *   uses a saved fact about health, money, passwords or other people's
 *   private details is KEPT ON SCREEN by default - even when memories are
 *   read aloud, and even
 *   under "voice check is enough" - or READ ALOUD. Offered only when the PC
 *   reports the setting.
 * - Hands-free ("Hey Atlas") (the owner's decision, 2026-09-24): a question
 *   started with "Hey Atlas" is trusted THE SAME AS THE TALK BUTTON by
 *   default, or ONLY THE TALK BUTTON is trusted - then a hands-free turn
 *   cannot teach Jarvis facts without a card, and memory, sensitive or
 *   private answers stay on screen. Offered only when the PC reports it.
 *
 * The same shape as every other switch that widens what Jarvis does:
 * LOOSENING (balanced, voice is enough, memories or sensitive facts read
 * aloud, "Hey Atlas" trusted like the button again) raises one approval
 * card on the PC
 * and changes nothing until it is approved - so it is held on a stale link
 * (rule 4). TIGHTENING applies at once and always goes: it only narrows.
 */
object StrictVoice {

    /** One choice on the settings screen. */
    data class Choice(val value: String, val label: String, val detail: String)

    // The words below are the desktop's too: one wording for both apps
    // (fit audit, 2026-09-24). Change them on both sides or neither.

    /** The three settings' titles, as the desktop's Settings -> Voice has them. */
    const val STRICTNESS_TITLE = "How strict"
    const val PRIVACY_TITLE = "Private answers asked by voice"

    val STRICTNESS: List<Choice> = listOf(
        Choice(
            VoiceStrict.VERY_STRICT,
            "Very strict (recommended)",
            "Needs about 2 seconds of speech and a close match. Best at turning other people " +
                "away; now and then it may ask you to say it again. It tells your voice from " +
                "other people's. It cannot tell your voice from a recording or a copy of it.",
        ),
        Choice(
            VoiceStrict.BALANCED,
            "Balanced",
            "Takes shorter commands (about 1.5 seconds) at a lower bar. You repeat yourself " +
                "less, but someone whose voice is close to yours gets in more easily. Private " +
                "answers then always stay on screen.",
        ),
    )

    val PRIVACY: List<Choice> = listOf(
        Choice(
            VoiceStrict.PRIVATE_ON_SCREEN,
            "Stay on screen (recommended)",
            "When you ask by voice, answers from your email, calendar or notes are shown on " +
                "screen, not read aloud. Typing on your own PC or phone is not affected.",
        ),
        Choice(
            VoiceStrict.VOICE_IS_ENOUGH,
            "Voice check is enough",
            "Jarvis reads those answers aloud when your voice passes the very strict check. " +
                "Anyone near the speaker will hear them.",
        ),
    )

    val MEMORY: List<Choice> = listOf(
        Choice(
            VoiceStrict.MEMORY_ALOUD,
            "Read aloud (recommended)",
            "When you ask by voice, answers that use what Jarvis remembers about you are read " +
                "aloud. Anyone near the speaker will hear them. Questions about email, your " +
                "calendar, notes, health or money still stay on screen.",
        ),
        Choice(
            VoiceStrict.MEMORY_ON_SCREEN,
            "Keep on screen",
            "Those answers are shown, not read aloud, like email and notes.",
        ),
    )

    const val MEMORY_TITLE = "Answers that use what Jarvis remembers"

    /**
     * Answers that use a SENSITIVE saved fact - health, money, passwords,
     * other people's private details (the owner's decision, 2026-09-24): kept on screen by
     * default, even when answers that use memories are read aloud and even
     * under "voice check is enough". Reading them aloud is the looser choice
     * and raises the voice card. Offered only when the PC reports it.
     */
    val SENSITIVE_MEMORY: List<Choice> = listOf(
        Choice(
            VoiceStrict.SENSITIVE_ON_SCREEN,
            "Keep on screen (recommended)",
            "Answers that use a saved fact about your health, money, passwords or other people's " +
                "private details are shown, not read aloud.",
        ),
        Choice(
            VoiceStrict.SENSITIVE_ALOUD,
            "Read aloud",
            "Those answers are read aloud when your voice passes the check. Anyone near the speaker " +
                "will hear them.",
        ),
    )

    const val SENSITIVE_MEMORY_TITLE = "Answers that use sensitive saved facts"

    /**
     * How far a question started with "Hey Atlas" is trusted (the owner's
     * decision, 2026-09-24). The same as the talk button by default - marked
     * "(default)", not "(recommended)": it is the owner's choice, not the
     * safer one. "Only trust the talk button" is the stricter choice and
     * applies at once; going back asks first. Offered only when the PC
     * reports it.
     */
    val HANDS_FREE: List<Choice> = listOf(
        Choice(
            VoiceStrict.SAME_AS_BUTTON,
            "Same as the talk button (default)",
            "A question started with \"Hey Atlas\" is trusted like one where you press the button.",
        ),
        Choice(
            VoiceStrict.BUTTON_ONLY,
            "Only trust the talk button",
            "Hey Atlas still works, but it cannot teach Jarvis facts without a card, and memory or " +
                "private answers stay on screen. Safer if a recording of your voice could be played " +
                "near the microphone.",
        ),
    )

    const val HANDS_FREE_TITLE = "Hands-free (\"Hey Atlas\")"

    /**
     * Answers about the screen ("Look at this", "Watch with me") to a
     * question started with "Hey Atlas", under "Only trust the talk
     * button" (the owner's decision, 2026-09-28): kept on screen by default;
     * reading them aloud even then is the looser choice and raises the voice
     * card. Under "Same as the talk button" it changes nothing
     * ([SCREEN_ONLY_WHEN_STRICT]). Offered only when the PC reports it.
     */
    val HANDS_FREE_SCREEN: List<Choice> = listOf(
        Choice(
            VoiceStrict.SCREEN_ON_SCREEN,
            "Keep on screen (recommended)",
            "With \"Only trust the talk button\" chosen, a question about your screen or the camera that starts " +
                "with \"Hey Atlas\" gets a written answer only.",
        ),
        Choice(
            VoiceStrict.SCREEN_ALOUD,
            "Read aloud",
            "Those answers are read aloud, even with \"Only trust the talk button\" chosen. Anyone " +
                "near the speaker will hear them.",
        ),
    )

    const val HANDS_FREE_SCREEN_TITLE = "Answers about your screen or the camera after \"Hey Atlas\""

    /**
     * Jarvis Live under "Only trust the talk button" (the owner's answers,
     * 2026-09-28): trusted like the talk button by default however it was
     * started. Two stricter choices apply at once; each looser one raises
     * the voice card. The desktop's `HANDS_FREE_LIVE` (voice-training.js),
     * the same words. Under "Same as the talk button" it changes nothing
     * ([LIVE_ONLY_WHEN_STRICT]).
     */
    val HANDS_FREE_LIVE: List<Choice> = listOf(
        Choice(
            VoiceStrict.LIVE_TRUST_FULLY,
            "Trust Live fully (default)",
            "What you say in Jarvis Live is trusted like the talk button, however you started Live.",
        ),
        Choice(
            VoiceStrict.LIVE_BUTTON_START_ONLY,
            "Only when I start it with the button",
            "A Live you start with the button is trusted like the talk button. One started by saying " +
                "\"Hey Atlas, let's talk\" gets the \"Hey Atlas\" caution.",
        ),
        Choice(
            VoiceStrict.LIVE_LIKE_WAKE,
            "Be as careful as with \"Hey Atlas\"",
            "Everything said in Jarvis Live gets the \"Hey Atlas\" caution: no facts learned without a " +
                "card, and memory or private answers stay on screen.",
        ),
    )

    /** The review of 2026-09-28: say what the setting is, not just "Jarvis Live". */
    const val HANDS_FREE_LIVE_TITLE = "How far Atlas Live is trusted"

    /** Under the Live choices while "Same as the talk button" is chosen. The desktop's `LIVE_ONLY_WHEN_STRICT_NOTE`. */
    const val LIVE_ONLY_WHEN_STRICT =
        "This only matters when \"Only trust the talk button\" is chosen above. With \"Same as the " +
            "talk button\", Jarvis Live is trusted like the talk button already."

    /**
     * Under the screen choices while "Same as the talk button" is chosen:
     * then answers about the screen are read aloud already, so this setting
     * changes nothing. The choices stay open - it takes over if the
     * hands-free choice changes. The desktop's `SCREEN_ONLY_WHEN_STRICT_NOTE`.
     */
    const val SCREEN_ONLY_WHEN_STRICT =
        "This only matters when \"Only trust the talk button\" is chosen above. With \"Same as the " +
            "talk button\", answers about your screen or the camera are read aloud already."

    /**
     * "Better voice" (the owner's group, 2026-09-28): a second "hey Atlas"
     * detector on the PC that must agree with the first. One is the default
     * (today's behaviour, marked "(default)"); two is the stricter choice and
     * applies at once; going back to one asks first. It checks every "Hey
     * Atlas" clip on the PC - this phone's too, which hears the same phrase
     * now. The setting changes nothing on the phone itself: one detector
     * there, as before. Two cannot be chosen while the PC does not have the
     * second detector ([blockedWhy]).
     */
    val WAKE_CONFIRM: List<Choice> = listOf(
        Choice(
            VoiceStrict.WAKE_ONE,
            "One detector (default)",
            "One detector listens for \"Hey Atlas\", as before. Your voice is still checked every " +
                "time before anything is written down or done.",
        ),
        Choice(
            VoiceStrict.WAKE_BOTH,
            "Two detectors must agree",
            "A second, differently built detector (microWakeWord) must also hear \"Hey Atlas\" " +
                "within a second. Fewer false wake-ups; it may miss you a little more often. " +
                "Measure it on your PC first (the backend README, \"Better voice\").",
        ),
    )

    const val WAKE_CONFIRM_TITLE = "Second \"Hey Atlas\" check"

    /**
     * Which stronger voice-ID model the PC uses (the same day). The measured
     * one is the default and applies at once; the newer, unmeasured one asks
     * first and cannot be chosen until its file is on the PC. Nothing
     * switches by itself.
     */
    val VOICE_ID_MODEL: List<Choice> = listOf(
        Choice(
            VoiceStrict.MODEL_TITANET,
            "The stronger one (measured) (recommended)",
            "NVIDIA's TitaNet. Its bars were measured on real voices. It tells your voice from other " +
                "people's. It cannot tell your voice from a recording or a copy of it.",
        ),
        Choice(
            VoiceStrict.MODEL_RESNET,
            "The newer one (not measured yet)",
            "WeSpeaker's ResNet221. Not measured on real voices here, so Jarvis cannot say how well it " +
                "keeps other people out; on computer-made voices it let in far more of them. It is " +
                "slower, too. It cannot tell your voice from a recording or a copy of it either.",
        ),
    )

    const val VOICE_ID_MODEL_TITLE = "Voice-ID model"

    /**
     * How easily "Hey Atlas" wakes (2026-12-12), the same three choices and
     * words as the desktop's `WAKE_SENSITIVITY_TEMPLATES`. Normal is the
     * default; "fewer false wakes" applies at once; "more sensitive" asks
     * first. It sets the bar for this phone's listening too.
     */
    val WAKE_SENSITIVITY: List<Choice> = listOf(
        Choice(
            VoiceStrict.SENS_FEWER,
            "Fewer false wakes",
            "Wakes only on a clear \"Hey Atlas\". Good for a noisy room or a TV; it may miss you a " +
                "little more often.",
        ),
        Choice(
            VoiceStrict.SENS_NORMAL,
            "Normal (default)",
            "The setting \"Hey Atlas\" was measured at.",
        ),
        Choice(
            VoiceStrict.SENS_MORE,
            "More sensitive",
            "Wakes on a quieter or farther \"Hey Atlas\", and more often by mistake. Your voice is " +
                "still checked every time before anything is done.",
        ),
    )

    const val WAKE_SENSITIVITY_TITLE = "How easily \"Hey Atlas\" wakes"

    /** The choice of each "Better voice" setting that needs something installed on the PC. */
    private val NEEDS_INSTALL = mapOf(
        VoiceStrict.WAKE_CONFIRM to VoiceStrict.WAKE_BOTH,
        VoiceStrict.VOICE_ID_MODEL to VoiceStrict.MODEL_RESNET,
    )

    /**
     * Why [value] cannot be chosen for [setting] now - the PC's own words
     * (`gate.settings.blocked`), as a sentence - or null. Never for a choice
     * that is already on: going back is always allowed.
     */
    fun blockedWhy(setting: String, value: String, view: VoiceStrict.View): String? {
        if (NEEDS_INSTALL[setting] != value || current(setting, view) == value) return null
        return view.blocked[setting]?.takeIf { it.isNotBlank() }?.let { VoiceRounds.sentence(it) }
    }

    const val PRIVACY_ONLY_VERY_STRICT =
        "\"Voice check is enough\" can only be chosen while the check is very strict."

    /**
     * Why both memory choices are greyed out while private answers are
     * "voice check is enough": that already reads every private answer
     * aloud, memory ones included, so neither memory choice would change
     * what is spoken (voice audit V3, 2026-09-24).
     */
    const val MEMORY_WHILE_VOICE_IS_ENOUGH =
        "\"Voice check is enough\" already reads these answers aloud. Choose \"Stay on screen\" " +
            "above to use this setting."

    /** Whether [setting]'s choices can be pressed at all right now (the memory one is not while voice is enough). */
    fun settingOpen(setting: String, view: VoiceStrict.View): Boolean =
        !(setting == VoiceStrict.MEMORY && view.privacy == VoiceStrict.VOICE_IS_ENOUGH)

    /**
     * Under the sensitive-facts choices while answers that use memories are
     * "Keep on screen": every answer that uses a saved fact already stays on
     * screen, the sensitive ones included (PrivateAloud). The choices stay
     * open - this one takes over if the memory choice changes. Not while
     * private answers are "voice check is enough": that makes the memory
     * choice moot, and then only this one holds them back.
     */
    const val SENSITIVE_COVERED_BY_MEMORY =
        "\"Keep on screen\" above already keeps these answers on screen."

    /** The one note shown under [setting]'s choices as a whole, or null. */
    fun plateNote(setting: String, view: VoiceStrict.View): String? = when {
        !settingOpen(setting, view) -> MEMORY_WHILE_VOICE_IS_ENOUGH
        // "Both" chosen, but the PC cannot run the second detector: said plainly.
        setting == VoiceStrict.WAKE_CONFIRM && view.wakeConfirmNote.isNotBlank() ->
            VoiceRounds.sentence(view.wakeConfirmNote)
        setting == VoiceStrict.SENSITIVE_MEMORY && view.memory == VoiceStrict.MEMORY_ON_SCREEN &&
            view.privacy != VoiceStrict.VOICE_IS_ENOUGH -> SENSITIVE_COVERED_BY_MEMORY
        setting == VoiceStrict.HANDS_FREE_SCREEN && view.handsFree == VoiceStrict.SAME_AS_BUTTON ->
            SCREEN_ONLY_WHEN_STRICT
        setting == VoiceStrict.HANDS_FREE_LIVE && view.handsFree == VoiceStrict.SAME_AS_BUTTON ->
            LIVE_ONLY_WHEN_STRICT
        else -> null
    }

    const val NOT_ON_THIS_PC =
        "Your PC does not have these settings yet. Run the patch script on the PC first."

    /** [setting]'s choices. */
    fun choices(setting: String): List<Choice> = when (setting) {
        VoiceStrict.STRICTNESS -> STRICTNESS
        VoiceStrict.MEMORY -> MEMORY
        VoiceStrict.SENSITIVE_MEMORY -> SENSITIVE_MEMORY
        VoiceStrict.HANDS_FREE -> HANDS_FREE
        VoiceStrict.HANDS_FREE_SCREEN -> HANDS_FREE_SCREEN
        VoiceStrict.HANDS_FREE_LIVE -> HANDS_FREE_LIVE
        VoiceStrict.WAKE_CONFIRM -> WAKE_CONFIRM
        VoiceStrict.VOICE_ID_MODEL -> VOICE_ID_MODEL
        VoiceStrict.WAKE_SENSITIVITY -> WAKE_SENSITIVITY
        else -> PRIVACY
    }

    /** What [setting] is on the PC now, as the view read it ("" when not said). */
    private fun current(setting: String, view: VoiceStrict.View): String = when (setting) {
        VoiceStrict.STRICTNESS -> view.strictness
        VoiceStrict.MEMORY -> view.memory
        VoiceStrict.SENSITIVE_MEMORY -> view.sensitiveMemory
        VoiceStrict.HANDS_FREE -> view.handsFree
        VoiceStrict.HANDS_FREE_SCREEN -> view.handsFreeScreen
        VoiceStrict.HANDS_FREE_LIVE -> view.handsFreeLive
        VoiceStrict.WAKE_CONFIRM -> view.wakeConfirm
        VoiceStrict.VOICE_ID_MODEL -> view.voiceIdModel
        VoiceStrict.WAKE_SENSITIVITY -> view.wakeSensitivity
        else -> view.privacy
    }

    /** The label for [value], in the same words as the choices above, without "(recommended)" or "(default)". */
    fun label(setting: String, value: String): String =
        choices(setting).firstOrNull { it.value == value }?.label
            ?.removeSuffix(" (recommended)")?.removeSuffix(" (default)") ?: value

    /** What is set now, as one line, or null when the PC has not said. */
    fun nowLine(view: VoiceStrict.View): String? {
        if (!view.settings || view.strictness.isBlank()) return null
        val how = label(VoiceStrict.STRICTNESS, view.strictness)
        val priv = if (view.privacy == VoiceStrict.VOICE_IS_ENOUGH) {
            "private answers may be read aloud"
        } else {
            "private answers stay on screen"
        }
        // "Voice check is enough" already reads every private answer aloud.
        val mem = if (view.privacy == VoiceStrict.VOICE_IS_ENOUGH) "" else when (view.memory) {
            VoiceStrict.MEMORY_ALOUD -> "; answers using what Atlas remembers are read aloud"
            VoiceStrict.MEMORY_ON_SCREEN -> "; answers using what Atlas remembers stay on screen"
            else -> ""
        }
        // Said even under "voice check is enough": sensitive facts have their own setting.
        val sens = when (view.sensitiveMemory) {
            VoiceStrict.SENSITIVE_ALOUD -> "; answers using sensitive saved facts are read aloud"
            VoiceStrict.SENSITIVE_ON_SCREEN -> "; answers using sensitive saved facts stay on screen"
            else -> ""
        }
        return "Voice check: $how; $priv$mem$sens."
    }

    /**
     * Whether [value] can be chosen for [setting] right now, or why not.
     * Null means send it.
     *
     * The link is only asked about for LOOSENING: that one raises a card, and
     * a card raised against a stream this phone cannot confirm is live is what
     * rule 4 is about. Tightening always goes - like the wake word's OFF.
     */
    fun blocker(setting: String, value: String, view: VoiceStrict.View, linkBlocker: String?): String? {
        val loosening = VoiceStrict.isLoosening(setting, value, current(setting, view))
        return when {
            !view.settings -> NOT_ON_THIS_PC
            setting == VoiceStrict.MEMORY && view.memory.isBlank() -> NOT_ON_THIS_PC
            setting == VoiceStrict.SENSITIVE_MEMORY && view.sensitiveMemory.isBlank() -> NOT_ON_THIS_PC
            setting == VoiceStrict.HANDS_FREE && view.handsFree.isBlank() -> NOT_ON_THIS_PC
            setting == VoiceStrict.WAKE_CONFIRM && view.wakeConfirm.isBlank() -> NOT_ON_THIS_PC
            setting == VoiceStrict.VOICE_ID_MODEL && view.voiceIdModel.isBlank() -> NOT_ON_THIS_PC
            setting == VoiceStrict.WAKE_SENSITIVITY && view.wakeSensitivity.isBlank() -> NOT_ON_THIS_PC
            setting == VoiceStrict.HANDS_FREE_SCREEN && view.handsFreeScreen.isBlank() -> NOT_ON_THIS_PC
            setting == VoiceStrict.HANDS_FREE_LIVE && view.handsFreeLive.isBlank() -> NOT_ON_THIS_PC
            blockedWhy(setting, value, view) != null -> blockedWhy(setting, value, view)
            !settingOpen(setting, view) -> MEMORY_WHILE_VOICE_IS_ENOUGH
            loosening && linkBlocker != null -> linkBlocker
            setting == VoiceStrict.PRIVACY && value == VoiceStrict.VOICE_IS_ENOUGH && !view.isVeryStrict ->
                PRIVACY_ONLY_VERY_STRICT
            loosening && view.pendingKind == "setting" && view.pendingSetting == setting ->
                "A card for this is already waiting. " + Approvals.WHERE
            else -> null
        }
    }

    /** Whether [value] is what the PC has now - pressing it does nothing. */
    fun isCurrent(setting: String, value: String, view: VoiceStrict.View): Boolean =
        current(setting, view) == value

    /** A card to loosen [setting] is waiting: one line saying so, or null. */
    fun waitingLine(setting: String, view: VoiceStrict.View): String? {
        if (view.pendingKind != "setting" || view.pendingSetting != setting) return null
        return "Waiting for your approval to change this to " +
            "\"${label(setting, view.pendingValue)}\". " + Approvals.WHERE
    }

    /** What to show after a setting was sent, from the PC's answer. */
    fun answerLine(answer: VoiceStrict.Answer): String = when {
        answer.error.isNotBlank() -> VoiceRounds.sentence(answer.error)
        answer.pending -> "Waiting for your approval. " + Approvals.WHERE + " Nothing changes until you do."
        answer.changed -> answer.message.ifBlank { "Done - that applies now." }
        answer.ok -> "It was already set that way."
        else -> "Your PC did not say whether it changed."
    }

    /**
     * How the last setting card ended (strictness, private answers or
     * memory), or null when the last card was not a setting's. The same
     * lines as the desktop's.
     *
     * "You said no" names what STAYS: the setting's value now, from [view]
     * when there is one, or else the other of its two choices - a card only
     * ever asks to loosen, so the other one is what it asked to leave.
     */
    fun lastLine(last: VoiceStrict.Last?, view: VoiceStrict.View? = null): String? {
        if (last == null || last.setting.isBlank()) return null
        val what = "\"${label(last.setting, last.value)}\""
        return when (last.outcome) {
            "setting_changed" -> "Approved: $what is on now."
            "denied" -> "You said no, so \"${label(last.setting, stays(last, view))}\" stays."
            "timed_out" -> "Nobody answered the card in time, so nothing changed."
            "withdrawn" -> if (last.setting == VoiceStrict.VOICE_ID_MODEL) {
                "You chose the measured model again while the card waited, so approving it changed nothing."
            } else {
                "You made it stricter while the card waited, so approving it changed nothing."
            }
            "refused", "failed" -> "Your PC did not change it to $what" +
                (if (last.reason.isBlank()) "." else ": ${last.reason.trim().trimEnd('.')}.")
            else -> null
        }
    }

    /** The value a denied card for [last] left in place. */
    private fun stays(last: VoiceStrict.Last, view: VoiceStrict.View?): String {
        val now = view?.let { current(last.setting, it) }
        if (!now.isNullOrBlank()) return now
        return choices(last.setting).firstOrNull { it.value != last.value }?.value ?: last.value
    }

    /**
     * The plain warning about which voice-ID model very strict can use, or
     * null when the stronger one is installed (or the PC did not say).
     */
    fun modelLine(view: VoiceStrict.View): String? {
        if (!view.settings) return null
        return when (view.veryStrictModel) {
            "strong" -> null
            "small" ->
                "Only the small voice-ID model is installed on your PC. Until the stronger one " +
                    "is installed there, very strict will turn you away far more often."
            else ->
                "No voice-ID model is installed on your PC, so Atlas turns every voice away, " +
                    "yours too. Very strict also needs the stronger one, or it will turn you " +
                    "away far more often."
        }
    }

    // ----------------------------------------------- the guided repeat test --

    /**
     * Twenty ordinary things to say, read by the owner for the guided test.
     * Each is a sentence of two to four seconds - at least the two seconds of
     * speech very strict asks for a command - and none is one of the
     * training sentences, so the test asks "would it know me?" of words it
     * has not heard.
     *
     * ONE list for both apps (fit audit, 2026-09-24): the desktop's
     * `TEST_SENTENCES` in jarvis-desktop/src/voice-training.js, word for
     * word, so a result from either app means the same thing.
     * `VoiceStrictTest` reads that file and fails if the two drift apart.
     */
    val MEASURE_SENTENCES: List<String> = listOf(
        "Hey Atlas, what time is my first meeting tomorrow?",
        "Can you read me the last message from my brother?",
        "Add bread, eggs and coffee to the shopping list.",
        "Hey Atlas, how long until the next train into town?",
        "Remind me to water the plants on Saturday morning.",
        "What did I say I wanted to do this weekend?",
        "Turn the heating down by two degrees, please.",
        "Hey Atlas, set an alarm for half past six.",
        "Find the notes I wrote about the garden last month.",
        "How much rain is forecast for the afternoon?",
        "Hey Atlas, pause the music for a moment.",
        "Put the dentist in my calendar for next Tuesday.",
        "What was the name of that film we talked about?",
        "Hey Atlas, tell me the headlines in one minute.",
        "Send me a reminder when I get home tonight.",
        "Is there anything I need to do before Friday?",
        "Hey Atlas, start a timer for the pasta, eleven minutes.",
        "Read my calendar for the rest of the week, please.",
        "How far is it to the nearest petrol station?",
        "Hey Atlas, thank you, that is everything for now.",
    )

    /** What the guided test came to: the result in plain words, or why there is none. */
    data class Tested(val ok: Boolean, val lines: List<String>)

    const val NO_TEST_ON_THIS_PC =
        "Your PC does not have this test yet. Run the patch script on the PC first."

    const val MEASURE_INTRO =
        "How often would you have to say things twice? Read 20 ordinary sentences in your " +
            "normal voice, the way you would talk to Atlas. Your PC checks each one at both " +
            "settings and tells you how many would have got through. Nothing is saved except " +
            "the counts, and nothing changes."

    /**
     * Splits the clips into requests the PC will take: at most [maxClips]
     * and [maxSeconds] each (its 80-second limit per request). In order, so
     * the counts can simply be added up.
     */
    fun batches(seconds: List<Float>, maxClips: Int = 20, maxSeconds: Double = 80.0): List<IntRange> {
        val out = mutableListOf<IntRange>()
        var start = 0
        var sum = 0.0
        for (i in seconds.indices) {
            val s = seconds[i].toDouble()
            if (i > start && (i - start >= maxClips || sum + s > maxSeconds)) {
                out += start until i
                start = i
                sum = 0.0
            }
            sum += s
        }
        if (start < seconds.size) out += start until seconds.size
        return out
    }

    /** The counts of several requests, added up. Null if any is missing. */
    fun combine(parts: List<VoiceStrict.Measured?>): VoiceStrict.Measured? {
        if (parts.isEmpty() || parts.any { it == null }) return null
        val p = parts.filterNotNull()
        fun sum(pick: (VoiceStrict.Measured) -> VoiceStrict.Tally) = VoiceStrict.Tally(
            p.sumOf { pick(it).passed }, p.sumOf { pick(it).of }, p.sumOf { pick(it).tooShort },
        )
        return VoiceStrict.Measured(
            clips = p.sumOf { it.clips },
            strongModel = p.all { it.strongModel },
            veryStrict = sum { it.veryStrict },
            balanced = sum { it.balanced },
            // The held-out report is the PC's own; the first part that carries
            // one is shown as it is (a batch split does not change its words).
            heldOut = p.mapNotNull { it.heldOut }.firstOrNull(),
        )
    }

    /** "about 3 in 10", "about 1 in 20", "never" - how often something happens. */
    fun howOften(rate: Double): String = when {
        rate.isNaN() || rate <= 0.0 -> "never"
        rate >= 0.95 -> "almost every time"
        rate >= 0.15 -> "about ${(rate * 10).roundToInt()} in 10"
        else -> "about 1 in ${(1 / rate).roundToInt()}"
    }

    /** The guided test's result in plain words. */
    fun measureLines(m: VoiceStrict.Measured): List<String> {
        val vs = m.veryStrict
        val ba = m.balanced
        val lines = mutableListOf<String>()
        lines += "Very strict let ${vs.passed} of your ${vs.of} sentences through; balanced let " +
            "${ba.passed} of ${ba.of} through."
        if (vs.of > 0) {
            val vsAgain = 1.0 - vs.passed.toDouble() / vs.of
            val baAgain = if (ba.of > 0) 1.0 - ba.passed.toDouble() / ba.of else 0.0
            lines += "So at very strict you would have to say it again ${howOften(vsAgain)}; " +
                "at balanced, ${howOften(baAgain)}."
        }
        if (vs.tooShort > 0) {
            lines += "${plural(vs.tooShort, "sentence was", "sentences were")} too short for very " +
                "strict, which needs about two seconds of speech. Speaking a little longer helps."
        }
        if (!m.strongModel) {
            lines += "This was checked with the small voice-ID model only; the stronger one is " +
                "not installed on your PC."
        }
        lines += heldOutLines(m.heldOut)
        return lines
    }

    /** The PC's own held-out report (`held_out`), condition by condition. */
    fun heldOutLines(held: JsonObject?): List<String> {
        if (held == null) return emptyList()
        val out = mutableListOf<String>()
        (held["words"] as? JsonPrimitive)?.contentOrNull?.takeIf { it.isNotBlank() }?.let { out += it }
        val conditions = held["conditions"] as? JsonObject ?: return out
        for ((id, raw) in conditions) {
            val row = raw as? JsonObject ?: continue
            val label = when (id) {
                "close" -> "Close"
                "table" -> "On a table, 2-3 m away"
                "noise" -> "With background noise"
                "room" -> "Another room or time"
                else -> id
            }
            val available = (row["available"] as? JsonPrimitive)?.booleanOrNull == true
            if (available) {
                val frr = percent(row["frr"])
                val far = percent(row["far"])
                val eer = percent(row["eer"])
                var line = "$label: your own voice would be refused ${frr ?: "not measured"} (FRR); " +
                    "other voices would get in ${far ?: "not measured"} (FAR)"
                if (eer != null) line += "; equally likely at $eer (EER)"
                out += "$line."
            } else {
                val why = (row["why"] as? JsonPrimitive)?.contentOrNull?.takeIf { it.isNotBlank() }
                    ?: "not enough measured rows yet, so no number."
                out += "$label: $why"
            }
        }
        return out
    }

    private fun percent(raw: kotlinx.serialization.json.JsonElement?): String? {
        val n = (raw as? JsonPrimitive)?.doubleOrNull ?: return null
        return "${(n * 100).roundToInt()}%"
    }

    /**
     * How often the owner really had to say something again, since the PC's
     * voice part started (`gate.repeat`) - or null when nothing was said yet.
     * "Again" is the PC's own measure: turned away, then let in within
     * [VoiceStrict.View.repeatWindowSeconds].
     */
    fun repeatLines(view: VoiceStrict.View): List<String> {
        val out = mutableListOf<String>()
        for ((name, c) in listOf("very strict" to view.veryStrict, "balanced" to view.balanced)) {
            if (c.accepted == 0 && c.refused == 0 && c.tooShort == 0) continue
            val rate = if (c.accepted > 0) c.refusedThenAccepted.toDouble() / c.accepted else 0.0
            var line = "At $name: ${plural(c.accepted, "command")} let through; you had to say " +
                "it again ${howOften(rate)}"
            line += if (c.refusedThenAccepted > 0) " (${plural(c.refusedThenAccepted, "time")})." else "."
            val away = c.refused + c.tooShort
            if (away > 0) {
                line += " Turned away: $away" + (if (c.tooShort > 0) ", ${c.tooShort} of them too short." else ".")
            }
            out += line
        }
        return out
    }

    const val REPEAT_NONE =
        "No spoken commands yet since your PC's voice part last started. These numbers are " +
            "kept in memory only and start again when it restarts."

    /** A guided-test clip that must be recorded again, or null. */
    fun measureClipProblem(seconds: Float): String? = when {
        seconds < 1.0f -> "That was too short. Tap Record, read the whole sentence, then tap Stop."
        seconds > 10.0f -> "That was too long. Keep it under 10 seconds."
        else -> null
    }

    fun score(v: Double): String = String.format(Locale.US, "%.2f", v)

    private fun plural(n: Int, one: String, many: String? = null): String =
        if (n == 1) "1 $one" else "$n ${many ?: one + "s"}"
}
