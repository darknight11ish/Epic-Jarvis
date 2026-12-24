package com.jarvis.client.face

import com.jarvis.client.FaceState
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlin.math.abs
import kotlin.math.exp
import kotlin.math.max
import kotlin.math.min

/**
 * What the animal faces are told from outside the face, for the new
 * behaviours (the owner's decisions of 2026-09-28; docs/CRITTERS.md "New
 * behaviours" and "What each app feeds them") - the phone's copy of what
 * the desktop's faces.html keeps in FACE_ANIMAL and FACE_MOMENTS.
 *
 *  - The owner's switches, shared with the PC ("Animal options",
 *    [com.jarvis.client.net.AnimalOptions]): JarvisRuntime sets them
 *    whenever the options arrive ([apply]).
 *  - The moments, stamped with [System.nanoTime] when JarvisRuntime hears
 *    them: a fact saved (`memory_saved` - never while App lock or "Hide
 *    memory lists and chat history" is on; the runtime holds it back), a
 *    long answer ready (`deep` done), a focus session on or off (`focus`).
 *
 * Every FaceView reads this each frame, like [SkyNow] and [SeasonNow]. It
 * holds no words: never a fact, never a question, never what a focus
 * session is on - the events carry none either.
 *
 * Pure Kotlin, no Android types, so it runs on a plain JVM (AnimalFeedTest).
 */
object AnimalNow {
    @Volatile var nods: Boolean = true
    @Volatile var focusBuddy: Boolean = true
    @Volatile var acks: Boolean = true
    @Volatile var petting: Boolean = true
    @Volatile var cute: Boolean = true
    /**
     * How many times the switches have been applied. A face that started
     * before the first ([AnimalFeed]) takes them at once when it comes, rather
     * than easing there from the defaults - the desktop's FACE_OPTS_READS.
     */
    @Volatile var reads: Int = 0

    /** When the last fact was saved / long answer was ready ([System.nanoTime]); 0: none yet. */
    @Volatile var factAt: Long = 0L
    @Volatile var glowAt: Long = 0L
    /**
     * When a moment last asked the faces that are NOT characters for their
     * one soft ring ([momentRingFrac], 2026-12-12) - a fact saved, a long
     * answer ready or a to-do ticked off. 0: none yet.
     */
    @Volatile var ringAt: Long = 0L
    /**
     * A video watched together (the `watch_along` event): the moment the fifteen characters
     * are reacting to ([CouncilWatch]), and whether the last nod (1) and glow (2) above were
     * that video's - those are the animals' answer, so a character leaves them out.
     */
    @Volatile internal var watching: CouncilWatch.Rec? = null
    @Volatile var ackVideo: Int = 0
    /** What you are talking about (the `chat_react` event), until its moment comes ([CouncilWatch.due]); then it is [watching]. */
    @Volatile internal var chatDue: CouncilWatch.Due? = null
    /** A focus session is on, as far as this phone has heard. */
    @Volatile var focusOn: Boolean = false
    /** When a focus session ended, waiting for Jarvis to be idle again; 0: none. */
    @Volatile var focusEndDue: Long = 0L

    /**
     * When the owner last used Jarvis ([System.nanoTime]) - talked to it,
     * typed, was given an answer or asked something (the face showed
     * listening, thinking, speaking or waiting on you). It starts at the
     * app's start, so the first [ATTENTION_S] seconds are as they always
     * were. While it is older than that, the idle happenings drop to about
     * one in four (the pose's `attention`; docs/CRITTERS.md "Fewer small moves
     * when Jarvis is not being used"). The desktop's LAST_ACTIVE.
     */
    @Volatile var activeAt: Long = System.nanoTime()
    const val ATTENTION_S = 300f
    /** Seconds the pose's attention takes to ease fully on or off. */
    const val ATTENTION_EASE_S = 2f
    /** Whether a face showing [state] is the owner using Jarvis. */
    fun used(state: FaceState): Boolean =
        state == FaceState.LISTENING || state == FaceState.THINKING || state == FaceState.SPEAKING || state == FaceState.APPROVAL
    /** Whether the animal should behave as it is being used: used lately, or a finger on it. */
    fun attentionWanted(now: Long, touching: Boolean): Boolean = touching || (now - activeAt) / 1e9f < ATTENTION_S

    /** The closest two nods, and two glows, may come (the pose's own lengths). */
    const val ACK_NOD_GAP_S = 1.2f
    const val ACK_GLOW_GAP_S = 1.8f
    /** A focus stretch that has waited longer than this for Jarvis to be idle is dropped. */
    const val FOCUS_END_WAIT_S = 60f

    /**
     * The shared switches, by their ids in `jarvis_animal.SWITCHES` - anything
     * missing keeps its value. [stored] is false for the PC's defaults handed
     * over before either this phone's copy or the PC has been heard (a first
     * pairing): those are the values the switches already hold, and they do
     * not count as a read ([reads]) - so a face opened then still takes the
     * real ones at once when they come, and "Still" is not settled too early.
     */
    fun apply(values: Map<String, Boolean>, stored: Boolean = true) {
        if (stored) reads++
        values["nods"]?.let { nods = it }
        values["focus_buddy"]?.let { focusBuddy = it }
        values["acks"]?.let { acks = it }
        values["petting"]?.let { petting = it }
        values["cute_moments"]?.let { cute = it }
    }

    /** A fact was saved (the caller has checked App lock and "Hide memory lists"). */
    fun factSaved(now: Long = System.nanoTime(), video: Boolean = false) {
        if (factAt == 0L || (now - factAt) / 1e9f >= ACK_NOD_GAP_S) {
            factAt = now
            ackVideo = if (video) ackVideo or 1 else ackVideo and 1.inv()
        }
        ring(now)
    }

    /**
     * A moment of a video ([kind]: laugh, cheer, wow, tense, sad, think, question, or music),
     * how strong it is ([level], 1 to 3, or 0 to keep it small) and what a face with nothing of its own for it does
     * ([react]: a nod, a glow or both). The desktop's faceMoment().
     */
    fun videoMoment(react: String, kind: String?, level: Int, now: Long = System.nanoTime()) {
        val own = kind in WatchMoves.KINDS
        if (own) watching = CouncilWatch.tell(watching, now / 1e9, kind, level)
        if (react == "fact" || react == "cheer") factSaved(now, own)
        if (react == "glow" || react == "cheer") longAnswer(now, own)
    }

    /**
     * The `chat_react` event: Atlas's answer was a joke, good news or a kind word on a hard
     * day - one word and how strong, nothing of the chat ([ChatReact]). A replayed one is
     * old news. Only the animals and the characters have a move for it.
     */
    fun chatEvent(data: JsonElement?, replayed: Boolean, now: Long = System.nanoTime()) {
        val (kind, level) = com.jarvis.client.net.ChatReact.moment(data).takeUnless { replayed } ?: return
        chatDue = CouncilWatch.Due(kind, level, now / 1e9)
    }

    /** Each frame of a character's: whether the chat's moment has come (the desktop's stepChat). */
    internal fun chatStep(state: FaceState, now: Long) {
        val d = chatDue ?: return
        val todo = CouncilWatch.due(d, state, now / 1e9)
        if (todo == CouncilWatch.Todo.WAIT) return
        chatDue = null
        if (todo == CouncilWatch.Todo.PLAY) watching = CouncilWatch.tell(watching, now / 1e9, d.kind, d.level, chat = true)
    }

    /** The video was paused, stopped or changed, or its reactions switched off: a reaction still playing is let go. */
    fun videoChanged(now: Long = System.nanoTime()) {
        watching = CouncilWatch.end(watching, now / 1e9)
    }

    /** The closest two moment rings may come. */
    const val MOMENT_RING_GAP_S = 1.2f
    /** How long one moment ring takes to spread and fade. */
    const val MOMENT_RING_S = 0.9f
    /** How opaque the ring starts - thin and soft, never a brightness flash. */
    const val MOMENT_RING_ALPHA = 0.35f

    private fun ring(now: Long) {
        if (ringAt == 0L || (now - ringAt) / 1e9f >= MOMENT_RING_GAP_S) ringAt = now
    }

    /**
     * How far the moment ring has got, 0..1, or -1 for none (2026-12-12; the
     * desktop's `momentRingAge`). The animals nod and glow for a moment; the
     * other faces send ONE thin ring out from the middle instead. It keeps
     * the animals' rules: the "Small acknowledgements" switch ([acks]), nothing
     * under calm motion, Still or a serious moment, and nothing while waiting
     * on you, after an error, asleep, dozing or not connected.
     */
    fun momentRingFrac(
        now: Long, state: FaceState, character: Boolean,
        calm: Boolean, still: Boolean, serious: Boolean, offline: Boolean,
    ): Float {
        if (ringAt == 0L || character || !acks || calm || still || serious || offline) return -1f
        if (state != FaceState.IDLE && state != FaceState.LISTENING &&
            state != FaceState.THINKING && state != FaceState.SPEAKING) return -1f
        val age = (now - ringAt) / 1e9f
        return if (age >= 0f && age < MOMENT_RING_S) age / MOMENT_RING_S else -1f
    }

    /**
     * The owner ticked a to-do off (2026-12-12): a small cheer - the animal's
     * nod and its glow together, so it keeps their comfort limits and their
     * "Small acknowledgements" switch; one soft ring on any other face.
     */
    fun todoDone(now: Long = System.nanoTime()) {
        factSaved(now)
        longAnswer(now)
    }

    /**
     * Whether a `schedule` event is a to-do being ticked off: kind `todo`,
     * state `changed`, and `done: true` (jarvis_schedule.act). A delete, an
     * edit or a timer going off is a plain change.
     */
    fun todoTicked(data: JsonElement?): Boolean {
        val obj = data as? JsonObject ?: return false
        fun text(k: String) = (obj[k] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull
        return text("kind") == "todo" && text("state") == "changed" &&
            (obj["done"] as? JsonPrimitive)?.takeIf { !it.isString }?.contentOrNull == "true"
    }

    /** The `schedule` event: a to-do ticked off cheers once - never for a replayed one. */
    fun scheduleEvent(data: JsonElement?, replayed: Boolean, now: Long = System.nanoTime()) {
        if (!replayed && todoTicked(data)) todoDone(now)
    }

    /**
     * New facts were saved (`memory_saved`, fresh ids): the animal's nod -
     * never while App lock or "Hide memory lists and chat history" is on (the
     * owner's rule, 2026-09-28), and never for an event the PC is replaying
     * after a reconnect or a restart ([isReplay]): that fact was saved while
     * nobody was watching. Returns whether it nodded.
     */
    fun factSavedIf(appLock: Boolean, privateLists: Boolean, replayed: Boolean = false, now: Long = System.nanoTime()): Boolean {
        if (appLock || privateLists || replayed) return false
        factSaved(now)
        return true
    }

    /** A long answer is ready. */
    fun longAnswer(now: Long = System.nanoTime(), video: Boolean = false) {
        if (glowAt == 0L || (now - glowAt) / 1e9f >= ACK_GLOW_GAP_S) {
            glowAt = now
            ackVideo = if (video) ackVideo or 2 else ackVideo and 2.inv()
        }
        ring(now)
    }

    /** The `deep` event: a long answer ready glows once - never for a replayed one. */
    fun deepEvent(data: JsonElement?, replayed: Boolean, now: Long = System.nanoTime()) {
        if (!replayed && deepDone(data)) longAnswer(now)
    }

    /**
     * A focus session is on, or has ended. [stretch] false (a replayed
     * `ended`): the session is over, but the stretch that marks its end is
     * not played - it ended while nobody was watching.
     */
    fun focus(on: Boolean, now: Long = System.nanoTime(), stretch: Boolean = true) {
        if (focusOn && !on && stretch) focusEndDue = now
        if (on) focusEndDue = 0L
        focusOn = on
    }

    /** The `focus` event: on, off, or nothing for a callout; a replayed end never stretches. */
    fun focusEvent(data: JsonElement?, replayed: Boolean, now: Long = System.nanoTime()) {
        focusOf(data)?.let { focus(it, now, stretch = !replayed) }
    }

    /**
     * The events since the last one this phone saw could not be replayed (a
     * stale resume: `hello.stale`), so an "ended" may have been missed. The
     * focus buddy stops rather than stay on for good; a session still
     * running shows again at its next `focus` event (docs/CRITTERS.md, "A
     * focus session that was already running when the app started").
     */
    fun focusUnknown() {
        focusOn = false
        focusEndDue = 0L
    }

    /**
     * Whether an event is the PC replaying what this phone missed: its id is
     * at or below [replayUpTo], the newest id the PC had when this
     * connection opened (`hello.latest`; the server replays from the resume
     * point up to it, then sends live events above it). Negative: not known
     * (no hello yet, or an older PC) - nothing counts as replayed.
     */
    fun isReplay(eventId: String?, replayUpTo: Long): Boolean {
        if (replayUpTo < 0L) return false
        val id = eventId?.trim()?.toLongOrNull() ?: return false
        return id <= replayUpTo
    }

    /**
     * Whether a press on Home's face that lasted [heldMs] still opens the
     * Brain. A long press ([AnimalFeed.PET_HOLD_S], the same threshold that
     * pets) is petting, so it does not - but only on a character face with
     * the Petting switch on. Any other long press opens it, as before.
     */
    fun pressOpensBrain(heldMs: Long, character: Boolean, petting: Boolean = this.petting): Boolean =
        !(character && petting && heldMs >= (AnimalFeed.PET_HOLD_S * 1000f).toLong())

    /** Seconds since [at] ([System.nanoTime]), or [CritterPose.NEVER] for none. */
    fun since(at: Long, now: Long): Float =
        if (at == 0L) CritterPose.NEVER else max(0f, (now - at) / 1e9f)

    /**
     * The `focus` event's data (`{"state": "started" | "changed" | "ended"}`,
     * or a callout's number): true on, false ended, null for anything else.
     */
    fun focusOf(data: JsonElement?): Boolean? {
        val state = ((data as? JsonObject)?.get("state") as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull
        return when (state) {
            "started", "changed" -> true
            "ended" -> false
            else -> null
        }
    }

    /** Whether the `deep` event says a long answer is ready (`state: "done"`). */
    fun deepDone(data: JsonElement?): Boolean =
        ((data as? JsonObject)?.get("state") as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull == "done"
}

/**
 * One face's side of the new behaviours: the owner's switches and a focus
 * session eased as the options are, the pause finders for the owner's voice
 * and Jarvis's ([CritterPose.pauseStep]), whether this answer's gestures
 * follow its phrase ends, being stroked, and the focus stretch - handed to
 * the pose as [opts]. The desktop's faces.html critterFace `track` and
 * `behaviours`, for [FaceHost]. Its clock is its own, in seconds, from the
 * steps it is given.
 */
class AnimalFeed {
    // A Double, like FaceHost's clock (FaceClock), so it never stops
    // advancing: as a Float it froze after about three days on screen at
    // 120 Hz, and petting and the focus stretch froze with it. Only
    // differences of it are ever handed on, so it needs no wrap.
    private var clock = 0.0

    private var nodsW = if (AnimalNow.nods) 1f else 0f
    private var focusBuddyW = if (AnimalNow.focusBuddy) 1f else 0f
    private var acksW = if (AnimalNow.acks) 1f else 0f
    private var pettingW = if (AnimalNow.petting) 1f else 0f
    private var cuteW = if (AnimalNow.cute) 1f else 0f
    private var focusW = if (AnimalNow.focusOn) 1f else 0f
    // Whether the weights above began from the stored switches.
    private var switchesRead = AnimalNow.reads > 0

    private var heard: CritterPose.PauseRec? = null
    private var phrase: CritterPose.PauseRec? = null
    // Jarvis's phrase ends known IN ADVANCE (the clip was read before it played): the latest one handed to the pose.
    private var aheadRec: CritterPose.AheadRec? = null
    /** The clip that is playing has a track: the pose is handed its phrase ends ahead of time, not the finder's. */
    var lookahead: Boolean = false
        private set
    // How much the owner is using Jarvis, eased (the pose's `attention`): starts where it is.
    private var attW = if (AnimalNow.attentionWanted(System.nanoTime(), false)) 1f else 0f
    /**
     * Gestures follow the phrase ends in this speaking stretch: decided the
     * first time a real voice is heard in it, off when it ends.
     */
    var phraseOn: Boolean = false
        private set
    // That first voice has been heard in this speaking stretch.
    private var phraseDecided = false
    /** When the focus stretch was handed on (this clock); negative: none. */
    private var focusEndAt = -1.0

    // Petting: the press, held or moving, and the eased weight.
    private var petDown = false
    private var petDownAt = 0.0
    private var petX0 = 0f
    private var petLastX = 0f
    private var petLastAt = 0.0
    private var petMovedAt = -1.0
    private var petVx = 0f
    private var petTouchX = 0f
    private var petW = 0f
    private var petXs = 0f
    private var petDirS = 0f

    /**
     * Every advance, drawn or not: the switches and a focus session eased
     * one full switch per [easeS] seconds, and being stroked (in over
     * [PET_IN_S], out over [PET_OUT_S]).
     */
    fun stepWeights(dt: Float, easeS: Float = 1f, now: Long = System.nanoTime()) {
        val d = max(0f, dt)
        clock += d
        attW = if (AnimalNow.attentionWanted(now, petDown)) min(1f, attW + d / AnimalNow.ATTENTION_EASE_S)
               else max(0f, attW - d / AnimalNow.ATTENTION_EASE_S)
        val k = d / easeS
        // Started before the stored switches were read: take them at once.
        val snap = !switchesRead && AnimalNow.reads > 0
        if (snap) switchesRead = true
        val ks = if (snap) 1f else k
        fun ramp(r: Float, on: Boolean, by: Float = k) = if (on) min(1f, r + by) else max(0f, r - by)
        nodsW = ramp(nodsW, AnimalNow.nods, ks)
        focusBuddyW = ramp(focusBuddyW, AnimalNow.focusBuddy, ks)
        acksW = ramp(acksW, AnimalNow.acks, ks)
        pettingW = ramp(pettingW, AnimalNow.petting, ks)
        cuteW = ramp(cuteW, AnimalNow.cute, ks)
        focusW = ramp(focusW, AnimalNow.focusOn)
        val on = petting()
        petW = if (on) min(1f, petW + d / PET_IN_S) else max(0f, petW - d / PET_OUT_S)
        if (on) {
            petXs += (petTouchX - petXs) * (1f - exp(-d / 0.15f))
            val moving = petMovedAt >= 0.0 && clock - petMovedAt < 0.15
            val want = if (moving) (petVx / 1.5f).coerceIn(-1f, 1f) else 0f
            petDirS += (want - petDirS) * (1f - exp(-d / 0.3f))
        } else {
            petDirS *= exp(-d / 0.3f)
        }
    }

    /** The state last handed to [onState]. */
    private var lastState: FaceState? = null

    /**
     * The state shown and whether a real voice is heard ([voiced]), every
     * advance. The face turns to speaking as the answer's words start to
     * arrive, before any voice (the voice is made sentence by sentence), so
     * the gestures switch to the phrase ends on the first frame of a speaking
     * stretch where a real voice is heard, the "nods" switch is on and no
     * talking gesture of the face's own timing is playing ([gesture]) -
     * switching while one plays would cut it off, so it waits for a clear
     * frame. Off again when the speaking stretch ends. A typed or quiet answer
     * keeps the gestures' own timing. The desktop's faces.html, the same rule.
     */
    fun onState(next: FaceState, voiced: Boolean, now: Long = System.nanoTime(), gesture: () -> Boolean = { false }) {
        if (AnimalNow.used(next)) AnimalNow.activeAt = now
        if (next != lastState) {
            lastState = next
            phraseOn = false
            phraseDecided = false
        }
        if (next != FaceState.SPEAKING || !voiced || phraseDecided) return
        if (!AnimalNow.nods || gesture()) return
        phraseDecided = true
        phraseOn = true
        // A new answer's phrase ends: nothing from an earlier one carries over.
        phrase = phrase?.let { CritterPose.PauseRec(n = it.n) }
        aheadRec = aheadRec?.let { CritterPose.AheadRec(it.n, null) }
    }

    /**
     * On each drawn frame, [dt] seconds after the last: the pauses in the
     * owner's talking ([mic], the smoothed microphone) while listening, and
     * in Jarvis's real voice ([voice], null when none plays) while speaking;
     * and the focus stretch, handed on once Jarvis is idle again.
     */
    fun stepFrame(dt: Float, state: FaceState, mic: Float, voice: Float?, ahead: Float = -1f, now: Long = System.nanoTime()) {
        fun age(r: CritterPose.PauseRec?) = r?.let { CritterPose.PauseRec(0f, 0f, min(CritterPose.NEVER, it.ago + dt), it.n) }
        heard = if (state == FaceState.LISTENING) {
            CritterPose.pauseStep(heard, dt, mic, CritterPose.Pause.NOD_QUIET, CritterPose.Pause.NOD_GAP)
        } else {
            age(heard)
        }
        // Jarvis's phrase ends. [ahead] is what Speaker.mouthNow writes into the fifth
        // place: below 0, the clip has no track (the phone's own voice, or nothing
        // playing) and the finder listens to the level; otherwise the seconds until
        // the clip's next phrase end (NO_END when none is left), which is handed to
        // the pose ahead of time so the gesture peaks ON it (CritterPose.aheadStep).
        // The desktop's faces.html, the same rule.
        val pn = max(phrase?.n ?: 0, aheadRec?.n ?: 0)
        phrase = phrase?.let { if (it.n != pn) it.copy(n = pn) else it }
        aheadRec = aheadRec?.let { if (it.n != pn) it.copy(n = pn) else it }
        lookahead = state == FaceState.SPEAKING && phraseOn && ahead >= 0f
        aheadRec = CritterPose.aheadStep(
            aheadRec ?: if (pn > 0) CritterPose.AheadRec(pn, null) else null, dt,
            if (lookahead && ahead < NO_END / 2f) ahead else null,
        )
        phrase = if (state == FaceState.SPEAKING && phraseOn && !lookahead) {
            CritterPose.pauseStep(phrase, dt, voice ?: 0f, CritterPose.Pause.PHRASE_QUIET, CritterPose.Pause.PHRASE_GAP)
        } else {
            age(phrase)
        }
        AnimalNow.chatStep(state, now)
        val due = AnimalNow.focusEndDue
        if (due != 0L && state == FaceState.IDLE) {
            if ((now - due) / 1e9f <= AnimalNow.FOCUS_END_WAIT_S) focusEndAt = clock
            AnimalNow.focusEndDue = 0L
        }
    }

    // ---- Petting: a press held still for PET_HOLD_S, then moved to stroke ----

    /** A finger lands at [x] pixels across a face [width] wide. */
    fun petDown(x: Float, width: Float) {
        petDown = true
        petDownAt = clock
        petX0 = x
        petLastX = x
        petLastAt = clock
        petVx = 0f
        petTouchX = (x / max(1f, width)) * 2f - 1f
    }

    /**
     * The finger moved to [x]. Before the press has been held [PET_HOLD_S],
     * moving more than [slop] pixels makes it a drag (it turns the face, as
     * before) and it never pets. Returns whether it is stroking now - then
     * the caller must not turn the face with it.
     */
    fun petMove(x: Float, width: Float, slop: Float): Boolean {
        if (!petDown) return false
        if (!petting()) {
            if (abs(x - petX0) > slop) petDown = false
            return false
        }
        val half = max(1f, width / 2f)
        val dts = max(0.001f, (clock - petLastAt).toFloat())
        petVx += ((x - petLastX) / half / dts - petVx) * 0.5f
        petTouchX = (x / half - 1f).coerceIn(-1f, 1f)
        petLastX = x
        petLastAt = clock
        petMovedAt = clock
        return true
    }

    fun petUp() {
        petDown = false
    }

    /**
     * Whether the press is petting now: the Petting switch is on and it has
     * been held long enough. With the switch off a held press is an ordinary
     * press - a drag after it turns the face, as before - and the frame rate
     * is not raised for it.
     */
    fun petting(): Boolean = AnimalNow.petting && petDown && clock - petDownAt >= PET_HOLD_S

    /**
     * Whether a moment is playing that should be drawn at the full frame
     * rate (FaceHost.restFps): a fact's nod, a long answer's glow, the focus
     * stretch, a small reaction to the chat, or being stroked (while held, and easing out after). Each
     * only while its switch's weight is above 0; Still and serious moments
     * are the host's to rule out.
     */
    fun momentPlaying(now: Long = System.nanoTime()): Boolean {
        if (acksW > 0f) {
            if (AnimalNow.since(AnimalNow.factAt, now) < CritterPose.ACK_S) return true
            if (AnimalNow.since(AnimalNow.glowAt, now) < CritterPose.GLOW_S) return true
            val r = AnimalNow.watching
            if (r != null && r.chat && CritterPose.chatBusy(r.kind, (now / 1e9 - r.at).toFloat(), if (r.gone >= 0) (now / 1e9 - r.gone).toFloat() else -1f)) return true
        }
        if (focusBuddyW > 0f && focusEndAt >= 0.0 && clock - focusEndAt < CritterPose.FOCUS_END_S) return true
        return petW > 0f
    }

    /** Being stroked, or only just let go of. */
    fun petted(): Boolean = petW > 0f

    /**
     * A focus session has the idle happenings to itself: it is on and the
     * focus buddy works through it (the pose's focusOf, at full weight). The
     * happenings do not play then, so they do not keep the frame rate up.
     */
    fun focusQuiet(): Boolean {
        fun e(r: Float) = r * r * (3f - 2f * r)
        return e(focusW) * e(focusBuddyW) >= 0.99f
    }

    /**
     * What the pose is handed besides calm, serious and still (those three
     * are the host's), with [goodbye] and [hello] from a face switch. [now]
     * is [System.nanoTime], for the moments JarvisRuntime stamped.
     */
    fun opts(
        calm: Float, serious: Float, still: Float,
        goodbye: Float = 0f, hello: Float = 1f, now: Long = System.nanoTime(),
    ): CritterPose.Opts {
        fun e(r: Float) = r * r * (3f - 2f * r)
        val ph = phrase
        val hd = heard
        // An end handed over ahead of time is kept until its gesture has finished, also once the clip is over.
        val ar = aheadRec
        val useAhead = phraseOn && ar?.due != null && ar.due > -PHRASE_KEEP_S
        val secs = now / 1e9
        val video = CouncilWatch.step(AnimalNow.watching, secs)?.takeIf { CouncilWatch.live(it, secs) }
        return CritterPose.Opts(
            calm = calm, serious = serious, still = still,
            variety = 1f,
            cute = e(cuteW), nods = e(nodsW), focusBuddy = e(focusBuddyW), acks = e(acksW), petting = e(pettingW),
            focus = e(focusW),
            pet = e(petW), petX = petXs, petDir = petDirS,
            hello = hello, goodbye = goodbye,
            heard = hd?.ago ?: CritterPose.NEVER, heardN = hd?.n ?: -1,
            phraseEnd = if (phraseOn && !useAhead) ph?.ago ?: CritterPose.NEVER else CritterPose.NEVER,
            phraseN = if (!phraseOn) -1 else if (useAhead) ar!!.n else ph?.n ?: 0,
            phraseDue = if (useAhead) ar!!.due!! else Float.NaN,
            attention = e(attW),
            ackNod = AnimalNow.since(AnimalNow.factAt, now),
            ackGlow = AnimalNow.since(AnimalNow.glowAt, now),
            focusEnd = if (focusEndAt >= 0.0) (clock - focusEndAt).toFloat() else CritterPose.NEVER,
            watch = video?.kind ?: -1, watchAgo = if (video != null) (secs - video.at).toFloat() else CritterPose.NEVER,
            watchLevel = video?.level ?: 1, watchGone = if (video != null && video.gone >= 0) (secs - video.gone).toFloat() else CritterPose.NEVER,
            ackVideo = AnimalNow.ackVideo, watchChat = video?.chat == true,
        )
    }

    companion object {
        /** A press held this long pets (the phone's long press). */
        const val PET_HOLD_S = 0.5f
        const val PET_IN_S = 0.3f
        const val PET_OUT_S = 1f
        /** `Speaker.mouthNow`'s fifth number when a clip has a track but no phrase end left in it. */
        const val NO_END = 1e9f
        /** How long an end handed to the pose ahead of time stays in its opts (the desktop's PHRASE_KEEP_S). */
        const val PHRASE_KEEP_S = 2f
    }
}
