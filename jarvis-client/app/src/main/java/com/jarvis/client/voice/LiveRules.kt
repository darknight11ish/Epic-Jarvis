package com.jarvis.client.voice

import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.intOrNull

/**
 * Atlas Live's rules on this phone - the same as the PC's
 * (jarvis-desktop/src/live-rules.js), both held to
 * `src/test/resources/contract/live-cases.json`, which
 * tools/gen_live_cases.py writes from backend/jarvis_live.py (LiveRulesTest).
 *
 * Atlas Live (the owner's decision and answers of 2026-09-28,
 * docs/LIVE-DESIGN.md): a back-and-forth voice conversation the owner starts
 * and stops. The session is the PC's (GET/POST /api/voice/live); these are
 * the few things each app decides for itself:
 *
 *  - [sign]: what the Live screen, the Home strip and the notification say,
 *    and their buttons (End Live, Mic off / Mic on / Listen anyway, Carry
 *    on, Resume Live, 20 more minutes, Show the card, Move it here) - and
 *    "Atlas Live is on your PC" when it runs there;
 *  - [listen]: may the next clip be sent, and may the microphone be open at
 *    all - CLOSED while a card of this session waits (cards are decided by
 *    tapping only), on a stale link (rule 4), while muted or on a call, and
 *    while App lock has locked the app; open but CHECK-ONLY through a voice
 *    pause, so the owner's own voice carries on;
 *  - [reply]: what to do with the PC's answer to one clip;
 *  - [transition]: the fixed line to say when the session changed by itself;
 *  - [chips]: the tap buttons after a spoken question (never on a card,
 *    never garbled);
 *  - [isSideTalk] / [couldBeSideTalk]: an answer that is only "[not for me]"
 *    is never spoken, and speech waits while an answer could still be it;
 *  - [barge]: another voice LOWERS Atlas's voice; it stops only when the PC
 *    says it was the owner;
 *  - [fold]: a second thought before Atlas's first sound joins the question;
 *  - [cameraShown]: the phone's camera switch, only when the PC says ready;
 *  - [cardInSession]: only a card raised in THIS session holds Live;
 *  - [interruptChoice]: the ONE "Interrupting Atlas" setting (the owner's
 *    answer of 2026-09-28 merged "Interrupt Atlas while it talks" and
 *    "Interrupting Atlas in Live"), and how an older choice carries over.
 *
 * Pure Kotlin: no Android, so the JVM tests run it.
 */
object LiveRules {
    const val ME = "phone"
    const val TITLE = "Atlas Live"
    const val DOT = " · "
    const val LINK_WORDS = "Paused: link lost - Live carries on when the link is back"

    /**
     * The lock-screen line, in place of the session's own state words, while
     * notification content must be redacted (privacy audit P-7, 2026-10-27).
     *
     * One fixed sentence, and it says the one thing that cannot be avoided: a
     * Live session puts a notification on this phone, and a foreground
     * service's notification is drawn on the lock screen whatever its
     * visibility says. What CAN be kept off that screen is everything else -
     * the minutes left, "Mic off" / "Mic on", the PC's `muted_words` and
     * `muted_why`, and the ended-words line under "Live ended - Resume". None
     * of those is an owner's own words, but they are state, and every other
     * Atlas notifier on this phone already replaces state with a fixed line
     * when the lock is on (`ScheduleNotifier.locked`). This is the same shape.
     */
    const val LOCKED_LINE = "Atlas is on."

    /**
     * What a Live notice says: [title] and [text] as the session built them, or
     * - when [locked] - this app's name and [LOCKED_LINE].
     *
     * Pure and in one place so the JVM test can hold both notices to the same
     * rule (`LiveRulesTest`), and so the foreground notice and the "Live ended -
     * Resume" one cannot drift into two different answers.
     */
    fun noticeWords(locked: Boolean, appName: String, title: String, text: String): List<String> =
        if (locked) listOf(appName, LOCKED_LINE) else listOf(title, text)

    /** Said in the phone's own voice when the link to the PC drops during Live. */
    const val LINK_LOST_SAID = "I've lost the link to your PC."

    /** Unanswered one-a-second status checks in a row before the link counts as down. */
    const val LINK_DOWN_AFTER = 3

    /**
     * Whether Live should call the link down. One lost check is not a lost
     * link: on a private network over Wi-Fi a single request goes missing
     * often (field test 2026-12-21), and every false drop closed the
     * microphone and spoke [LINK_LOST_SAID] over the owner.
     */
    fun linkDown(failures: Int, stale: Boolean, connected: Boolean): Boolean =
        failures >= LINK_DOWN_AFTER || stale || !connected

    /**
     * Said when a Live sentence could not be sent to the PC (the link dropped
     * before the status checks noticed). Without it the words were lost
     * silently (field test 2026-12-22).
     */
    const val NOT_SENT_SAID = "That didn't reach your PC. Please say it again."

    /** At most once in this long, so a bad link does not repeat it over and over. */
    const val NOT_SENT_EVERY_MS = 10_000L

    fun sayNotSent(nowMs: Long, lastSaidMs: Long?): Boolean =
        lastSaidMs == null || nowMs - lastSaidMs >= NOT_SENT_EVERY_MS

    /** ...and when it comes back and the phone listens again. */
    const val LINK_BACK_SAID = "I'm back."

    /**
     * WHY THIS PHONE'S LIVE STOPPED, and what the owner is told.
     *
     * THE BUG (the owner's Pixel 9, 2026-10-17). Live was tapped, showed
     * "The microphone stopped. Start Atlas Live again from the Live screen.",
     * and then its end screen said "Atlas Live ended - You ended it." He had
     * ended nothing. Android had refused a MICROPHONE foreground service and
     * ended it for him.
     *
     * TWO MECHANISMS, ONE SENTENCE BEFORE THIS. `LiveService.listen()`'s catch
     * said "the microphone stopped" for ANY throw, and an End that nobody
     * asked for reached the PC as reason "owner" (JarvisRuntime.liveStop's
     * default), which is the PC's own words for "You ended it."
     * (`backend/jarvis_live.py` END_WORDS). They are different events and must
     * not share words.
     *
     * THE SPLIT (the fix). The microphone-service failure is classified where
     * it is caught, in ONE pure function - [stopForClasses] - so the JVM tests
     * run the decision without an Android device:
     *  - [FGS_REFUSED]: `ServiceCompat.startForeground(... MICROPHONE)` threw
     *    `ForegroundServiceStartNotAllowedException`. Android 14+ will not let
     *    a microphone service start from the background, and this phone is
     *    newer than the one it was tested on. That is Android's decision, so
     *    the headline must name Android.
     *  - [MIC_PERMISSION]: the start threw `SecurityException` - the
     *    microphone permission is off or was revoked.
     *  - [MIC_STOPPED]: anything else (the microphone itself went away: audio
     *    focus taken by a call or another app, the PC gone). Not the owner's
     *    End and not a background refusal.
     * Only [LiveStop.OWNER] may say "You ended it." The three reasons travel
     * to the PC over the stop body ([whyOf] -> `fgs_refused`,
     * `mic_permission`, `mic_stopped`, in `backend/jarvis_live.py`
     * APP_END_REASONS) so BOTH apps word the same event the same way; the
     * shared fixture (`tools/gen_live_cases.py`, read by this app's JVM test
     * and the PC's Python test) pins every reason and its words.
     *
     * Pure Kotlin (no Android), so the JVM tests run it: LiveStopReasonTest.kt.
     */
    const val STOP_FGS_REFUSED =
        "Android did not let Atlas Live use the microphone in the background. " +
            "Open Atlas, then start Live from the Live screen."
    const val STOP_MIC_PERMISSION =
        "Atlas needs the microphone for Atlas Live. Allow it, then start Live again."
    const val STOP_MIC_STOPPED =
        "The microphone stopped. Start Atlas Live again from the Live screen."
    const val ENDED_OWNER = "You ended it."
    const val ENDED_FGS_REFUSED =
        "Android ended it: it would not let Atlas Live use the microphone in the background."

    /** What stopped this phone's Live, as THIS phone can tell it. */
    enum class LiveStop { OWNER, FGS_REFUSED, MIC_PERMISSION, MIC_STOPPED }

    /**
     * Which stop a microphone-service failure is, from the throwable's CLASS
     * PATH (never a raw exception, so the JVM tests decide it without
     * Android). Null when the failure says nothing about why - the caller then
     * uses the generic [LiveStop.MIC_STOPPED], which never blames the owner.
     */
    fun stopForClasses(classes: List<String>): LiveStop? = when {
        classes.any {
            it == "android.app.ForegroundServiceStartNotAllowedException" ||
                it == "android.app.ServiceStartNotAllowedException"
        } -> LiveStop.FGS_REFUSED
        classes.any { it == "java.lang.SecurityException" } -> LiveStop.MIC_PERMISSION
        else -> null
    }

    /** The wire reason for a stop body: the closed set the PC accepts. */
    fun whyOf(stop: LiveStop): String = when (stop) {
        LiveStop.OWNER -> "owner"
        LiveStop.FGS_REFUSED -> "fgs_refused"
        LiveStop.MIC_PERMISSION -> "mic_permission"
        LiveStop.MIC_STOPPED -> "mic_stopped"
    }

    /**
     * The stop a wire reason names, or null when it is not one THIS phone can
     * word (App lock and the screen lock are worded by the PC). Used for the
     * ended screen the phone shows at once, before the PC's answer arrives.
     */
    fun stopOf(why: String): LiveStop? = when (why) {
        "owner" -> LiveStop.OWNER
        "fgs_refused" -> LiveStop.FGS_REFUSED
        "mic_permission" -> LiveStop.MIC_PERMISSION
        "mic_stopped" -> LiveStop.MIC_STOPPED
        else -> null
    }

    /** The line shown beside the buttons when listening stopped. */
    fun stopWords(stop: LiveStop): String = when (stop) {
        LiveStop.FGS_REFUSED -> STOP_FGS_REFUSED
        LiveStop.MIC_PERMISSION -> STOP_MIC_PERMISSION
        LiveStop.MIC_STOPPED -> STOP_MIC_STOPPED
        // An End the owner tapped has no "stopped" line: nothing failed.
        LiveStop.OWNER -> STOP_MIC_STOPPED
    }

    /** The headline on the ended screen. ONLY an End the owner tapped says "You ended it." */
    fun endedWords(stop: LiveStop): String = when (stop) {
        LiveStop.OWNER -> ENDED_OWNER
        LiveStop.FGS_REFUSED -> ENDED_FGS_REFUSED
        LiveStop.MIC_PERMISSION -> STOP_MIC_PERMISSION
        LiveStop.MIC_STOPPED -> STOP_MIC_STOPPED
    }

    /** True only when the owner's own End is what happened. */
    fun endedByOwner(stop: LiveStop): Boolean = stop == LiveStop.OWNER
    const val SIDE_TALK_MARK = "[not for me]"
    val VOICE_PAUSES: List<String> = listOf("other_voices", "voice_trouble")
    val CARD_PAUSES: List<String> = listOf("card", "cards_unknown")

    /** Fixed words the apps SHOW (jarvis_live.SEEN). */
    val SEEN: Map<String, String> = linkedMapOf(
        "short" to "Didn't catch that - say a bit more",
        "heard" to "Heard you - thinking",
        "quiet_warn" to "Live ends soon - it's quiet. Say something to keep going",
        // The owner, 2026-11-02: "get rid of the 'or use end live' wording."
        // End Live is a button on the same card, so the sentence teaches only
        // the spoken phrase that ends Live by voice.
        "end_hint" to "To end, say \"Okay Atlas, that's all for now\".",
        "call_unknown" to "Atlas can't tell when you're on a call - use Mic off",
        "move" to "Live is on your {device} - move it here?",
        "elsewhere" to "Atlas Live is on your {device}",
        "not_for_me" to "(not for Atlas)",
        "trouble" to "Heard you, but the words couldn't be made out - say it again",
        "busy_mic" to "Atlas Live is already listening - just talk",
        "temporary_on" to "Incognito is on - this Live session will not be kept in History.",
    )

    /** How each device is named (jarvis_live.DEVICE_WORDS): never "desktop". */
    val DEVICE_WORDS: Map<String, String> = linkedMapOf("desktop" to "PC", "phone" to "phone")

    /** The card pause line (jarvis_live.PAUSE_WORDS["card"]), also shown for a card on screen. */
    const val CARD_WORDS = "Waiting for the card - approve or deny it, and Live carries on"

    /** How the PC's "no voice trained yet" refusal starts (jarvis_live.NEEDS_VOICE). */
    const val NEEDS_VOICE = "Atlas Live didn't start: it needs your voice trained first"

    /**
     * The reminder to train your voice, during a Live session with none
     * (backend/jarvis_live.py, the owner, 2026-12-30): "Not now" hides it,
     * "Don't remind me" switches it off, "on" switches it back. The words
     * shown are the PC's own (`untrained_words`, `reminder`).
     */
    const val TRAIN_VOICE = "Train my voice"
    const val NOT_NOW = "Not now"
    const val NO_REMINDERS = "Don't remind me"
    const val REMIND_AGAIN = "Remind me again"

    fun reminderBody(action: String): String = "{\"do\":\"voice_reminder\",\"action\":\"$action\"}"

    /**
     * The switch "Use Atlas Live without voice training" (the PC's, off by
     * default). A null [enabled] reads it; true raises one card on the PC.
     */
    const val UNTRAINED_LABEL = "Use Atlas Live without voice training"
    const val UNTRAINED_TURN_ON = "Turn it on"
    const val UNTRAINED_TURN_OFF = "Turn it off"
    const val UNTRAINED_WHAT = "Atlas Live can then start from a button before your voice is " +
        "trained. Atlas cannot tell who is speaking, so by voice it only adds timers, " +
        "reminders and to-dos or cancels a timer; web searches, lights, plugs and fans " +
        "ask on a card; private answers are shown, not read aloud; and this phone has " +
        "to be unlocked."
    const val UNTRAINED_UNKNOWN = "Your PC has not answered yet."

    fun untrainedBody(enabled: Boolean?): String =
        if (enabled == null) "{\"do\":\"untrained\"}" else "{\"do\":\"untrained\",\"enabled\":$enabled}"

    /** While a session without voice training runs, the phone says whether it is locked. */
    fun unlockedBody(locked: Boolean): String =
        "{\"do\":\"unlocked\",\"device\":\"phone\",\"locked\":$locked}"

    /** Fixed lines Atlas SAYS (jarvis_live.LINES). */
    val LINES: Map<String, String> = linkedMapOf(
        "started" to "I'm listening.",
        "waking" to "Waking up, a few seconds.",
        "short" to "Say a bit more, so I can tell it's you.",
        "bye" to "Okay. Live ended.",
        "extended" to "Okay, {n} more minutes.",
        "warn" to "Two minutes left. To keep going, say: give me twenty more minutes.",
        "quiet" to "Live ended - it was quiet.",
        "failed" to "Sorry, I couldn't get an answer. Try again in a moment.",
    )

    /** Said on the device Live left when it moved (jarvis_live.END_SAID). */
    const val MOVED_SAID = "Live moved to your other device."

    /** The buttons, the same words on both apps. */
    const val END_LIVE = "End Live"
    const val MIC_OFF = "Mic off"
    const val MIC_ON = "Mic on"
    const val LISTEN_ANYWAY = "Listen anyway"
    const val MORE_TIME = "20 more minutes"
    const val STOP_TALKING = "Stop talking"

    /** "20 more minutes" shows only in the last few minutes. */
    const val MORE_TIME_WITHIN_MIN = 5

    /** "Atlas Live ended" shows this long after an end that cannot be resumed. */
    const val ENDED_SHOW_S = 15

    /** "Resume Live" is offered this long - the PC's `limits` win. */
    const val RESUME_S = 600

    /** A card raised this long before Live started still counts (jarvis_live.CARD_SLACK_S). */
    const val CARD_SLACK_S = 2.0

    /** The short sound when Live ends here: (hz, ms), made like [HeardSound]. */
    val END_TONE: List<Pair<Int, Int>> = listOf(990 to 75, 660 to 90)

    /** One choice of "Interrupting Atlas" - the same words as the PC's. */
    data class Choice(val id: String, val label: String, val recommended: Boolean, val detail: String)

    const val INTERRUPT_TITLE = "Interrupting Atlas"
    const val INTERRUPT_VOICE = "voice"
    const val INTERRUPT_TAP = "tap"
    const val INTERRUPT_OFF = "off"
    val INTERRUPT: List<Choice> = listOf(
        Choice(
            INTERRUPT_VOICE, "Interrupt by voice", true,
            "While Atlas talks, say \"stop\" or just start talking, and it stops for your voice. " +
                "The Stop talking button works too.",
        ),
        Choice(
            INTERRUPT_TAP, "By button only", false,
            "Talking over Atlas doesn't stop it - use the Stop talking button instead. Good for a " +
                "noisy room. In Atlas Live the microphone closes while Atlas talks.",
        ),
        Choice(
            INTERRUPT_OFF, "Don't interrupt", false,
            "Atlas finishes what it is saying: talking over it doesn't stop it, and there is no " +
                "Stop talking button. End Live and Stop everything still stop it.",
        ),
    )

    private val INTERRUPT_IDS = setOf(INTERRUPT_VOICE, INTERRUPT_TAP, INTERRUPT_OFF)

    /**
     * "When you talk over Atlas in Live": what Atlas does in the second the PC
     * takes to check whose voice cut in - the desktop's words too
     * (tools/gen_live_cases.py). The owner's answer of 2026-12-13 ("1A"):
     * pause at once, carry on if it wasn't him; lowering the voice, the
     * 2026-09-28 behaviour, stays a choice. This phone's own; no card.
     */
    const val BARGE_TITLE = "When you talk over Atlas in Live"
    const val BARGE_PAUSE = "pause"
    const val BARGE_LOWER = "lower"
    val BARGE_STYLE: List<Choice> = listOf(
        Choice(
            BARGE_PAUSE, "Pause at once", true,
            "Atlas goes quiet the moment it hears a voice, then carries on if the voice wasn't " +
                "yours. Feels quickest, but a loud TV can cause short pauses.",
        ),
        Choice(
            BARGE_LOWER, "Lower its voice first", false,
            "Atlas keeps talking quietly while it checks the voice, and stops only once it knows " +
                "it was you. Fewer false pauses, but cutting in feels slower.",
        ),
    )

    /**
     * Smart Turn in Live: an unfinished-sounding sentence may pause this long.
     * The default only: the PC's own number ([turnMaxPauseMs]) wins.
     */
    const val TURN_ASK_AFTER_MS = 200L
    const val TURN_MAX_PAUSE_MS = 1500L

    /** The PC's bounds on that pause (`jarvis_live.live_limits()`). */
    const val TURN_MAX_PAUSE_LOW_MS = 500L
    const val TURN_MAX_PAUSE_HIGH_MS = 4000L

    /**
     * How long a pause inside a sentence Smart Turn calls unfinished is kept
     * in Live, in milliseconds: the PC's `limits.max_pause_ms` from Live's
     * status ("How long Live waits for you to finish talking" in Settings,
     * 2026-12-12), held inside the PC's own bounds, or [TURN_MAX_PAUSE_MS]
     * when the PC says nothing (an older PC, or no status yet).
     */
    fun turnMaxPauseMs(status: JsonObject?): Long =
        limit(status, "max_pause_ms", TURN_MAX_PAUSE_MS.toInt()).toLong()
            .coerceIn(TURN_MAX_PAUSE_LOW_MS, TURN_MAX_PAUSE_HIGH_MS)

    /**
     * "Start working early" (the owner's pick 3B, 2026-12-14): may this phone
     * send the PC a draft of the clip while it waits to be sure the owner has
     * finished? Only when the PC's Live status says `limits.early_start` is
     * true. A PC that does not send the field is older than drafts and would
     * not know one from an ordinary clip, so it is never sent one.
     */
    fun earlyStart(status: JsonObject?): Boolean =
        ((status?.get("limits") as? JsonObject)?.get("early_start") as? JsonPrimitive)
            ?.takeIf { !it.isString }?.booleanOrNull == true

    /** The PC's bounds on the end-of-sentence wait (`jarvis_live.live_limits()`). */
    const val TURN_ASK_AFTER_LOW_MS = 200L
    const val TURN_ASK_AFTER_HIGH_MS = 1500L

    /**
     * How long a quiet moment after a sentence that sounds finished lasts
     * before Live sends it, in milliseconds: the PC's `limits.ask_after_ms`
     * from Live's status ("How long Live waits after a sentence that sounds
     * finished" in Settings, 0.5 s by default since 2026-12-19 - 0.2 s cut
     * "eighteen times four point five, plus twelve" in two), held inside the
     * PC's own bounds, or [TURN_ASK_AFTER_MS] when the PC says nothing (an
     * older PC, or no status yet).
     */
    fun turnAskAfterMs(status: JsonObject?): Long {
        val ms = limit(status, "ask_after_ms", -1)
        if (ms < 0) return TURN_ASK_AFTER_MS
        return ms.toLong().coerceIn(TURN_ASK_AFTER_LOW_MS, TURN_ASK_AFTER_HIGH_MS)
    }

    /** How far Atlas's voice drops while another voice is being checked. */
    const val DUCK_VOLUME = 0.3f
    const val MAX_CHIPS = 3

    private val YES_NO_START = setOf(
        "do", "does", "did", "is", "are", "was", "were", "should", "shall",
        "can", "could", "will", "would", "have", "has", "want", "may", "am",
    )
    private val WH_START = setOf("which", "what", "who", "where", "when", "how", "why")
    private val DETERMINERS = setOf("the", "a", "an", "my", "your", "this", "that", "these", "those", "some")
    private val TRIM = Regex("^[\\s,;:\"'.\\-–—]+|[\\s,;:\"'.\\-–—]+$")

    // -- reading a status --------------------------------------------------

    private fun JsonObject?.str(key: String): String? =
        (this?.get(key) as? JsonPrimitive)?.takeIf { it.isString }?.content

    private fun JsonObject?.flag(key: String): Boolean =
        (this?.get(key) as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull == true

    private fun JsonObject?.int(key: String): Int? =
        (this?.get(key) as? JsonPrimitive)?.takeIf { !it.isString }?.intOrNull

    private fun JsonObject?.num(key: String): Double? =
        (this?.get(key) as? JsonPrimitive)?.takeIf { !it.isString }?.doubleOrNull

    private fun JsonObject?.any(key: String): JsonElement? = this?.get(key)?.takeIf { it !is JsonNull }

    /** Is [status] a session on [me] ("phone" or "desktop")? */
    fun onHere(status: JsonObject?, me: String = ME): Boolean =
        status.flag("on") && status.str("device") == me

    /** "PC" / "phone" / "other device". */
    fun deviceWords(device: String?): String = DEVICE_WORDS[device] ?: "other device"

    /** "Live is on your PC - move it here?" */
    fun moveWords(device: String?): String = SEEN.getValue("move").replace("{device}", deviceWords(device))

    private fun limit(status: JsonObject?, key: String, fallback: Int): Int =
        (status?.get("limits") as? JsonObject).int(key) ?: fallback

    // -- the sign ----------------------------------------------------------

    data class Sign(
        val show: Boolean = false,
        val title: String = "",
        val detail: String = "",
        val stop: String = "",
        val mute: String = "",
        val carryOn: Boolean = false,
        val resume: Boolean = false,
        val moreTime: Boolean = false,
        val showCard: Boolean = false,
        val move: Boolean = false,
    )

    /**
     * The sign on [me]. [thinking]: the PC heard the owner and the answer
     * has not started; [short]: the last clip was probably the owner, but
     * too short; [cardShown]: this app holds a card raised in this session;
     * [endedAgo]: seconds since it ended, as this app counts them on from
     * the PC's `ended_ago_s`.
     */
    fun sign(
        status: JsonObject?,
        me: String = ME,
        stale: Boolean = false,
        thinking: Boolean = false,
        short: Boolean = false,
        cardShown: Boolean = false,
        endedAgo: Int? = null,
    ): Sign {
        if (status.str("state") == "ended" && status.str("ended_device") == me) {
            val ago = endedAgo ?: status.int("ended_ago_s") ?: 0
            val resume = status.flag("resumable") && ago <= limit(status, "resume_s", RESUME_S)
            if (!resume && ago > limit(status, "ended_show_s", ENDED_SHOW_S)) return Sign()
            return Sign(
                show = true,
                title = "$TITLE ended",
                detail = status.str("ended_words").orEmpty(),
                resume = resume,
            )
        }
        val device = status.str("device")
        if (status.flag("on") && device != null && device in DEVICE_WORDS && device != me) {
            return Sign(
                show = true,
                title = SEEN.getValue("elsewhere").replace("{device}", deviceWords(device)),
                move = true,
            )
        }
        if (!onHere(status, me)) return Sign()
        val minutes = status.int("minutes_left")
        val title = TITLE + (if (minutes != null) "$DOT$minutes min left" else "")
        val paused = status.str("paused").orEmpty()
        val muted = status.flag("muted")
        val detail = when {
            stale -> LINK_WORDS
            muted -> status.str("muted_words").orEmpty()
            paused.isNotEmpty() -> status.str("pause_words").orEmpty()
            cardShown -> CARD_WORDS
            status.flag("quiet_warn") -> SEEN.getValue("quiet_warn")
            // Just started: the microphone is open but the PC is still warming
            // the speech engines. "Starting microphone & voice..." is the PC's
            // own fixed line (jarvis_live.START_WORDS); "Listening" is only
            // claimed once it is gone, which is the same moment the ready line
            // ("I'm listening.") is said. The desktop's live-rules.js carries
            // the same branch, in the same place, and contract/live-cases.json
            // (written by tools/gen_live_cases.py) is what proves the two apps
            // agree case for case - so this is the table, not a second opinion.
            status.flag("starting") && !status.str("starting_words").isNullOrEmpty() ->
                status.str("starting_words").orEmpty()
            thinking -> SEEN.getValue("heard")
            short -> SEEN.getValue("short")
            !status.str("hint").isNullOrEmpty() -> status.str("hint_words").orEmpty()
            else -> ""
        }
        val why = status.str("muted_why")
        val mute = when {
            !muted -> MIC_OFF
            why == "call" || why == "mic_in_use" -> LISTEN_ANYWAY
            else -> MIC_ON
        }
        return Sign(
            show = true,
            title = title,
            detail = detail,
            stop = END_LIVE,
            mute = mute,
            carryOn = paused in VOICE_PAUSES,
            moreTime = minutes != null && minutes <= MORE_TIME_WITHIN_MIN,
            showCard = paused == "card" || cardShown,
        )
    }

    // -- may it listen -----------------------------------------------------

    data class Listen(val listen: Boolean, val mic: Boolean, val why: String)

    fun listen(
        status: JsonObject?,
        me: String = ME,
        stale: Boolean = false,
        cardShown: Boolean = false,
        answering: Boolean = false,
        appLocked: Boolean = false,
        interrupt: String = INTERRUPT_VOICE,
    ): Listen {
        if (!onHere(status, me)) return Listen(false, false, "off")
        if (appLocked) return Listen(false, false, "locked")
        if (stale) return Listen(false, false, "link")
        if (status.flag("muted")) return Listen(false, false, "muted")
        val paused = status.str("paused")
        if (cardShown || paused in CARD_PAUSES) return Listen(false, false, "card")
        if (paused in VOICE_PAUSES) return Listen(true, true, "check")
        if (answering) return Listen(false, interrupt == INTERRUPT_VOICE, "answering")
        return Listen(true, true, "")
    }

    // -- the PC's answer to one clip ---------------------------------------

    /** The fields of one utterance reply these rules read (Heard's). */
    data class ReplyIn(
        val ok: Boolean = false,
        val owner: Boolean = false,
        val available: Boolean = true,
        val text: String = "",
        val live: String = "",
        val liveSay: String = "",
        val liveShort: String = "",
        val liveElsewhere: String = "",
        val stop: Boolean = false,
        val tooShort: Boolean = false,
        /** Live errands (2026-12-19): the PC marked [text] as a job to start. */
        val liveErrand: Boolean = false,
    ) {
        companion object {
            /** The PC's own JSON (the shared table's `heard`). */
            fun of(h: JsonObject): ReplyIn = ReplyIn(
                ok = h.flag("ok"),
                owner = h.flag("owner"),
                available = (h["available"] as? JsonPrimitive)?.booleanOrNull ?: true,
                text = h.str("text").orEmpty(),
                live = h.str("live").orEmpty(),
                liveSay = h.str("live_say").orEmpty(),
                liveShort = h.str("live_short").orEmpty(),
                liveElsewhere = h.str("live_elsewhere").orEmpty(),
                stop = h.flag("stop"),
                tooShort = h.flag("too_short"),
                liveErrand = h.flag("live_errand"),
            )
        }
    }

    enum class Action { END, REFUSED, START, MOVE, TROUBLE, STOP, PAUSE, ANSWER, SHORT, LISTEN, ERRAND }

    data class Reply(val action: Action, val say: String = "")

    fun reply(h: ReplyIn): Reply = when {
        h.live == "ended" -> Reply(Action.END, h.liveSay)
        h.live == "refused" -> Reply(Action.REFUSED)
        h.live == "started" -> Reply(Action.START, h.liveSay)
        h.liveElsewhere.isNotEmpty() -> Reply(Action.MOVE)
        h.live == "off" -> Reply(Action.END)
        // The owner's voice, but no words could be made of it: Live carries on.
        !h.available -> Reply(Action.TROUBLE)
        h.stop -> Reply(Action.STOP)
        h.live == "paused" -> Reply(Action.PAUSE, h.liveSay)
        // Live errands (2026-12-19, LiveErrands): a job to start, not a turn.
        h.ok && h.text.isNotBlank() && h.liveErrand -> Reply(Action.ERRAND)
        h.ok && h.text.isNotBlank() -> Reply(Action.ANSWER)
        h.tooShort && h.liveShort == "owner" -> Reply(Action.SHORT, h.liveSay)
        else -> Reply(Action.LISTEN, h.liveSay)
    }

    // -- the fixed line when the status changed by itself ------------------

    fun transition(before: JsonObject?, after: JsonObject?, me: String = ME): String {
        if (after.str("state") == "ended" && after.str("ended_device") == me && onHere(before, me)) {
            return after.str("ended_say").orEmpty()
        }
        val device = after.str("device")
        if (onHere(before, me) && after.flag("on") && device != null && device != me) return MOVED_SAID
        if (onHere(after, me) && after.flag("ending_soon") && !before.flag("ending_soon") &&
            before.any("session") != null && before.any("session") == after.any("session")
        ) {
            return LINES.getValue("warn")
        }
        return ""
    }

    // -- tap buttons -------------------------------------------------------

    private fun cap(s: String): String = s.trim().replaceFirstChar { it.uppercaseChar() }

    private fun trim(s: String): String = s.replace(TRIM, "")

    private fun words(s: String): List<String> = s.split(" ").filter { it.isNotEmpty() }

    /**
     * The tap buttons after a spoken answer that ends with a question. Each
     * is sent as the owner's typed words. Never while a card is on screen,
     * and never a garbled one: no buttons rather than wrong ones
     * (tools/gen_live_cases.py `chips` says the rule in words).
     */
    fun chips(answer: String?, cardShown: Boolean = false): List<String> {
        if (cardShown) return emptyList()
        val text = answer.orEmpty().split(Regex("\\s+")).filter { it.isNotEmpty() }.joinToString(" ")
        if (!text.endsWith("?")) return emptyList()
        val parts = text.split(Regex("(?<=[.!?])\\s+"))
        val q = parts.last().replace(Regex("\\?+$"), "").trim()
        val lower = words(q.lowercase())
        val at = q.lastIndexOf(" or ")
        if (at < 0) {
            return if (lower.isNotEmpty() && lower[0] in YES_NO_START) listOf("Yes", "No") else emptyList()
        }
        var left = q.substring(0, at)
        val right = trim(q.substring(at + 4))
        var cut = -1
        var cutLen = 0
        for (sep in listOf(": ", " - ", " – ", " — ")) {
            val i = left.lastIndexOf(sep)
            if (i > cut) {
                cut = i
                cutLen = sep.length
            }
        }
        if (cut >= 0) left = left.substring(cut + cutLen)
        val rwords = words(right)
        if (rwords.size !in 1..4) return emptyList()
        val segs = left.split(",").map { trim(it) }.filter { it.isNotEmpty() }
        if (segs.isEmpty()) return emptyList()
        val lead = words(segs[0])[0].lowercase()
        val options: List<String> = when {
            lead in WH_START && segs.size >= 2 -> segs.drop(1)
            lead in WH_START || lead in YES_NO_START -> {
                val first = words(segs[0])
                val n = if (segs.size >= 2) words(segs[1]).size else rwords.size
                if (first.size <= n) return emptyList()
                val tail = first.takeLast(n)
                val head = tail[0].lowercase()
                if (n > 1 && head !in DETERMINERS) return emptyList()
                if (head in YES_NO_START || head in WH_START) return emptyList()
                listOf(tail.joinToString(" ")) + segs.drop(1)
            }
            else -> segs
        }
        val all = options.filter { it.isNotEmpty() } + right
        if (all.any { words(it).size > 4 }) return emptyList()
        return if (all.size in 2..MAX_CHIPS) all.map(::cap) else emptyList()
    }

    // -- side talk, interrupting, a second thought -------------------------

    /** Is this whole answer the side-talk marker? (jarvis_live.is_side_talk) */
    fun isSideTalk(answer: String?): Boolean =
        answer.orEmpty().trim().lowercase().replace(Regex("\\.+$"), "").trim() == SIDE_TALK_MARK

    /** Hold speech while the answer so far could still turn out to be the marker. */
    fun couldBeSideTalk(partial: String?): Boolean {
        val p = partial.orEmpty().trim().lowercase()
        return p.isNotEmpty() && (SIDE_TALK_MARK.startsWith(p) || isSideTalk(p))
    }

    /**
     * "onset" -> "pause" (or "duck" when [style] is [BARGE_LOWER]); "owner"
     * -> "stop"; anything else -> "restore". [style] is the "When you talk
     * over Atlas in Live" setting; anything but "lower" pauses (the owner's
     * answer of 2026-12-13).
     */
    fun barge(event: String, style: String = BARGE_PAUSE): String = when (event) {
        "onset" -> if (style == BARGE_LOWER) "duck" else "pause"
        "owner" -> "stop"
        else -> "restore"
    }

    /** A stored talk-over choice, read safely: anything but "lower" is "pause". */
    fun bargeStyle(saved: String?): String = if (saved == BARGE_LOWER) BARGE_LOWER else BARGE_PAUSE

    /** A second thought before Atlas's first sound joins the question. */
    fun fold(previous: String?, next: String?, sounded: Boolean): String {
        val prev = previous.orEmpty().trim()
        val now = next.orEmpty().trim()
        if (sounded || prev.isEmpty()) return now
        return "$prev $now".trim()
    }

    /**
     * Does a card this app shows hold Live? Only one raised in THIS session
     * (the design's C8, the PC's own rule): a card that was already waiting
     * before Live started does not (the review's B8). A card whose time
     * cannot be read, or a status without `started_at`, counts - fail closed.
     * [created] and `started_at` are both the PC's clock, in seconds.
     */
    fun cardInSession(created: Double?, status: JsonObject?): Boolean {
        if (created == null || !created.isFinite()) return true
        val started = status.num("started_at") ?: return true
        if (!started.isFinite()) return true
        return created >= started - CARD_SLACK_S
    }

    /**
     * The ONE interrupt setting, from what is stored: the new one when
     * chosen, else the older ones carried over - "Interrupt Atlas while it
     * talks" turned OFF becomes "Don't interrupt", Live's "tap only" becomes
     * "By button only"; never chosen, "Interrupt by voice" only where this
     * phone has an echo canceller.
     */
    fun interruptChoice(saved: String?, oldBargeIn: Boolean?, oldLive: String?, echo: Boolean): String = when {
        saved != null && saved in INTERRUPT_IDS -> saved
        oldBargeIn == false -> INTERRUPT_OFF
        oldLive == INTERRUPT_TAP -> INTERRUPT_TAP
        oldBargeIn == true -> INTERRUPT_VOICE
        echo -> INTERRUPT_VOICE
        else -> INTERRUPT_TAP
    }

    // -- what the phone sends (POST /api/voice/live) ------------------------

    /**
     * Only these fixed words go out; nothing heard ever does. [conversationId]:
     * the chat the session's words go in (the chat audit, 2026-09-28) - a
     * fresh one for a new session, this phone's own for "Resume Live", the
     * other device's for "Move it here" - so the PC can name it to the other
     * app, which then carries on the SAME chat. An id that is not one (8-64
     * of `[A-Za-z0-9_-]`) is left out, never sent.
     *
     * [phoneLocked] (2026-11-03) is this phone's own screen lock at the moment
     * the owner started Live: `"locked":true|false`, or nothing when it cannot
     * be read. It is the ONE fact the PC needs to apply the owner's rule - a
     * Live session started from an unlocked phone asks for no voice check
     * (`VoiceCheckRule.LIVE_START`) - and a phone that says nothing keeps every
     * check, exactly as before this field existed.
     */
    fun startBody(conversationId: String? = null, phoneLocked: Boolean? = null): String =
        "{\"do\":\"start\",\"device\":\"$ME\",\"by\":\"button\""
            .plus(cidField(conversationId))
            .plus(VoiceCheckRule.lockedField(phoneLocked))
            .plus("}")

    private val CID = Regex("[A-Za-z0-9_-]{8,64}")

    private fun cidField(conversationId: String?): String =
        conversationId?.takeIf { CID.matches(it) }?.let { ",\"conversation_id\":\"$it\"" }.orEmpty()

    /**
     * Why the phone ends Live: the owner (End Live), App lock would lock the
     * app, the phone's screen lock came on (the Security screen's "End Live
     * when"), or one of the microphone-service reasons the PC now accepts
     * ([LiveStop.FGS_REFUSED], [LiveStop.MIC_PERMISSION],
     * [LiveStop.MIC_STOPPED]). This is a SUBSET of the closed set the PC
     * words (`backend/jarvis_live.py` APP_END_REASONS): the phone never sends
     * the PC's own reasons - `locked` (Windows locked), `bye`, `quiet`,
     * `time`. The shared fixture holds the PC's set; the phone's test checks
     * this list is contained in it.
     */
    val END_REASONS: List<String> =
        listOf("owner", "app_lock", "screen_lock",
               "fgs_refused", "mic_permission", "mic_stopped")

    /**
     * The stop body. A reason outside [END_REASONS] is "unknown", NEVER
     * "owner": an end nobody explained must not reach the PC (and both apps'
     * ended screens) as "You ended it." - the 2026-10-17 lie.
     */
    fun stopBody(why: String = "owner"): String =
        "{\"do\":\"stop\",\"why\":\"${if (why in END_REASONS) why else "unknown"}\",\"device\":\"$ME\"}"

    /** "More time": 1 to 120 minutes, or null. */
    fun extendBody(minutes: Int = 20): String? =
        if (minutes in 1..120) "{\"do\":\"extend\",\"minutes\":$minutes}" else null

    const val RESUME_BODY = "{\"do\":\"resume\"}"

    /** The owner typed or tapped in Live: the PC's quiet clock starts again. */
    const val ACTIVE_BODY = "{\"do\":\"active\",\"device\":\"$ME\"}"

    /**
     * [ACTIVE_BODY] naming this phone's chat, once, for a session that has
     * none yet - one started by "Hey Atlas, let's talk" (the chat audit,
     * 2026-09-28): the PC keeps the first id it is told and ignores later ones.
     */
    fun activeBody(conversationId: String?): String =
        "{\"do\":\"active\",\"device\":\"$ME\"" + cidField(conversationId) + "}"

    /** The chat a running session's words go in, from the PC's Live status
     *  (`conversation_id`, JARVIS-API.md section 63.1), or null. */
    fun sessionChat(raw: String?): String? = raw?.takeIf { CID.matches(it) }

    /** Why the phone mutes: the owner's Mic off, or a phone or video call. */
    val MUTE_WHYS: List<String> = listOf("owner", "call")

    fun muteBody(muted: Boolean, why: String = "owner"): String =
        "{\"do\":\"${if (muted) "mute" else "unmute"}\",\"why\":\"${if (why in MUTE_WHYS) why else "owner"}\"," +
            "\"device\":\"$ME\"}"

    /**
     * Android's audio modes that mean a phone or video call is going on
     * (AudioManager: IN_CALL 2, IN_COMMUNICATION 3, CALL_SCREENING 4,
     * CALL_REDIRECT 5, COMMUNICATION_REDIRECT 6). Read from the audio mode -
     * no phone-state permission is needed for it.
     */
    val CALL_MODES: Set<Int> = setOf(2, 3, 4, 5, 6)

    /** The one call mode Atlas itself ever holds (AudioManager.MODE_IN_COMMUNICATION). */
    const val MODE_IN_COMMUNICATION = 3

    /**
     * Is the phone on a call? Two of the call modes can be Atlas's own and
     * are not a call:
     *
     * - [ownVoiceCall]: Atlas itself put the phone in communication mode to
     *   cancel its own echo while it talks ([com.jarvis.client.audio.Speaker.voiceCall]).
     * - [ownMicCall]: Atlas Live itself holds communication mode for a
     *   Bluetooth (car) microphone, which only exists in call mode
     *   ([LiveAudioRoute]). Without this, Live would read its own call mode as
     *   a phone call and close the very microphone it just opened - a deadlock
     *   that records nothing and says nothing (2026-11-02).
     *
     * **Both of Atlas's own modes are [MODE_IN_COMMUNICATION] (3) and nothing
     * else**, so that is the only mode either excuse covers. Every other call
     * mode - IN_CALL (2) above all - is the phone's real call, even while
     * Atlas is talking on the voice-call path or holding a car's microphone:
     * a call that arrives then must still pause Live and be reported, where
     * before this a real IN_CALL during a reply was read as Atlas's own
     * echo-cancelling mode and missed. A VoIP call that also uses mode 3
     * cannot be told from Atlas's own, and the car microphone could not record
     * during one anyway.
     */
    fun onCall(mode: Int, ownVoiceCall: Boolean, ownMicCall: Boolean = false): Boolean = when {
        mode !in CALL_MODES -> false
        ownVoiceCall || ownMicCall -> mode != MODE_IN_COMMUNICATION
        else -> true
    }

    /**
     * A call began or ended: what to tell the PC, or null. Never undoes the
     * owner's own Mute; and after the owner pressed "Listen anyway" during a
     * call ([overridden]), a call that still reads as on does not mute it
     * again - until the audio mode has been seen out of the call once (a
     * stuck IN_COMMUNICATION would otherwise keep the owner muted for good;
     * the review's bug 4, the desktop's MIC_OVERRIDDEN).
     */
    fun callMuteChange(status: JsonObject?, onCall: Boolean, overridden: Boolean = false): Boolean? {
        val muted = status.flag("muted")
        val why = status.str("muted_why").orEmpty()
        return when {
            onCall && !muted && !overridden -> true
            !onCall && muted && why == "call" -> false
            else -> null
        }
    }

    /** The camera switch: the phone's only, and only when the PC says ready. */
    fun cameraShown(status: JsonObject?, me: String = ME): Boolean =
        me == "phone" && onHere(status, me) && (status?.get("camera") as? JsonObject).flag("ready")
}
