package com.jarvis.client.data

/**
 * "Floating Atlas" (Settings -> This app): a small Atlas avatar that stays
 * on screen while using other apps, so the owner can talk to Atlas without
 * switching back to it. Voice only - it never shows a text box, and it is
 * never a way to approve a card, and its only settings are its own size,
 * movement, Atlas Live and Turn off (the double-tap menu); holding it is the talk
 * button ([FloatingTalk]); it otherwise only listens, shows
 * whether Atlas is reachable, and opens the real app (`docs/JARVIS-API.md`
 * section 56).
 *
 * Off by default (this project's house style for anything new). Turned on it
 * is [OVERLAY]: a window drawn on top of every app (`TYPE_APPLICATION_OVERLAY`),
 * gated behind the owner granting "draw over other apps"
 * (`Settings.ACTION_MANAGE_OVERLAY_PERMISSION`) - explained in plain words
 * before that system screen opens, in [FloatingAvatarPlate.kt].
 *
 * There was a second choice, "Bubble" (Android's chat-bubble notification),
 * removed 2026-12-27 at the owner's choice: Android only bubbles a chat-style
 * notification, and ours is the listening service's status line, so it never
 * appeared. A phone that had picked it reads as [OVERLAY].
 *
 * Saved on this phone only ([ClientSettings.floatingAvatar]), like every
 * other display setting - nothing about it is sent to the PC.
 */
enum class FloatingAvatarMode(val wire: String, val label: String) {
    OFF("off", "Off"),
    OVERLAY("overlay", "Overlay"),
    ;

    companion object {
        /** "bubble" is what a phone saved before the Bubble choice was removed. */
        fun fromWire(s: String?): FloatingAvatarMode =
            if (s == "bubble") OVERLAY else entries.firstOrNull { it.wire == s } ?: OFF
    }
}

/**
 * Whether [FloatingAvatarMode] should show real content (the link's state, a
 * short "listening"/"heard you" status) or stay neutral - no words, no
 * status, just an idle mark.
 *
 * Always `true`: App lock does not change what this surface shows (owner's
 * decision, 2026-09-27, cross-cutting audit finding #7 - matching the
 * desktop's own floating face, whose surfaceState keeps showing link,
 * approval and error state regardless of App lock). What it shows is only
 * connectivity and "am I listening right now" - never a word Atlas heard,
 * said or is about, never an approval's own text, and there is no button to
 * act on any of it - so showing it while locked reveals nothing the desktop
 * doesn't already, and the widget and tray already show this much on the
 * PC while locked too.
 *
 * Tapping it always opens the real app, whose own App-lock screen decides
 * next - this only decides what the small floating surface itself may say
 * before that tap. The parameter is kept (rather than dropping it and every
 * caller's App lock argument) so a caller reads as "this is where App lock
 * was considered", not as if App lock was never thought about here.
 */
@Suppress("UNUSED_PARAMETER")
fun floatingAvatarShowsContent(appLockOn: Boolean): Boolean = true

/**
 * How big the Overlay's small floating icon is ([FloatingAvatarMode.OVERLAY]).
 * The owner's pick of 2026-12-16: "a small animated icon you can resize in
 * chat". Four steps, the same count as the desktop's floating face
 * (`windows.rs` FLOATING_SIZES), and Medium is the 56 dp the icon always was,
 * so a phone that never chose looks exactly as before. Even Small stays a
 * comfortable tap target.
 *
 * The wire names are the ones the PC sends for "make the floating icon
 * bigger" (`jarvis_settings_registry.py` FLOATING_SIZE_CHOICES), so one word
 * means the same size on both apps.
 */
enum class FloatingIconSize(val wire: String, val dp: Int, val label: String) {
    SMALL("small", 40, "Small"),
    MEDIUM("medium", 56, "Medium"),
    LARGE("large", 72, "Large"),
    HUGE("huge", 88, "Extra large"),
    ;

    /** One size up (`by = 1`) or down (`by = -1`); null past either end. */
    fun step(by: Int): FloatingIconSize? = entries.getOrNull(ordinal + by)

    companion object {
        val DEFAULT = MEDIUM

        fun fromWire(s: String?): FloatingIconSize = entries.firstOrNull { it.wire == s } ?: DEFAULT

        /**
         * The size a chat request asks for, from [now]: a named size, or one
         * step "bigger" / "smaller". Null when it is already at that end, or
         * the word is not one of the six.
         */
        fun forChat(value: String, now: FloatingIconSize): FloatingIconSize? = when (value) {
            "bigger" -> now.step(1)
            "smaller" -> now.step(-1)
            else -> entries.firstOrNull { it.wire == value }
        }
    }
}

/**
 * How the small floating icon moves: still, a slow breath while it listens,
 * or a quicker pulse while it heard you or Atlas is working. It only ever
 * shrinks a little from full size ([low]), never grows past it, so nothing
 * is clipped by its own small window.
 */
enum class FloatingMotion(val low: Float, val periodMs: Long) {
    STILL(1f, 0L),
    BREATHE(0.92f, 2_400L),
    PULSE(0.84f, 900L),
}

/**
 * Which [FloatingMotion] the icon shows. Still when the owner turned motion
 * off, or Android's own "Remove animations" is on ([animatorsOn] false) -
 * that switch is for people who find movement hard, and it wins.
 */
fun floatingMotion(
    motionOn: Boolean,
    animatorsOn: Boolean,
    listening: Boolean,
    heard: Boolean,
    working: Boolean,
): FloatingMotion = when {
    !motionOn || !animatorsOn -> FloatingMotion.STILL
    heard || working -> FloatingMotion.PULSE
    listening -> FloatingMotion.BREATHE
    else -> FloatingMotion.STILL
}

/**
 * Talking to the floating figure (the owner's requests of 2026-12-25): a hold
 * is the same talk button as Home's, and Atlas Live runs behind the figure. In
 * both the PC writes the words down and the same checks apply. Pure, so it is
 * tested without a phone.
 */
object FloatingTalk {
    const val LISTENING = "Listening\u2026 let go to send"
    const val LISTENING_TAP = "Listening\u2026 it sends when you pause"
    const val LOCKED = "Unlock the phone to talk to Atlas."
    const val APP_LOCK = "App lock is on. Open Atlas and unlock it, then talk."
    const val NO_MIC = "Allow the microphone first: open Atlas and tap its mic button once."
    const val NO_PC = "Atlas can\u2019t reach your PC right now, so it can\u2019t hear you."
    const val BLOCKED =
        "Android would not let Atlas use the microphone from here. Open Atlas and use its mic button."

    /** A real microphone is never exactly silent; this long of nothing is Android muting it. */
    const val SILENT_AFTER_MS = 800L

    /** Sliding this far from where the finger went down means "do not send". */
    const val SLIDE_AWAY_DP = 96

    /** Why a hold may not open the microphone, or null when it may. */
    fun refusal(
        phoneLocked: Boolean,
        appWouldLock: Boolean,
        micAllowed: Boolean,
        pcAnswered: Boolean,
        canTalk: Boolean,
        cannotWhy: String,
        // The same gate as Home's talk button: a link that is down takes
        // nothing, unless this phone hears the words itself while the PC is away.
        linkUp: Boolean = true,
        phoneHearsAway: Boolean = false,
    ): String? = when {
        phoneLocked -> LOCKED
        appWouldLock -> APP_LOCK
        !micAllowed -> NO_MIC
        !linkUp && !phoneHearsAway -> NO_PC
        linkUp && pcAnswered && !canTalk -> cannotWhy.ifBlank { "Talking to Atlas is not set up on your PC." }
        else -> null
    }

    fun heardNothing(loudest: Float, heldMs: Long): Boolean = loudest <= 0f && heldMs >= SILENT_AFTER_MS

    /**
     * Why the recorder is not running, when it says so itself: it can refuse
     * faster than the figure looks, so "never seen recording" is no sign.
     * [notRecording] is the mark a queued clip carries while it records.
     */
    fun endedWith(recording: Boolean, notice: String?, notRecording: String): String? =
        notice?.takeIf { !recording && it != notRecording }

    /** What the figure is doing in Atlas Live. */
    enum class Live { LISTENING, THINKING, SPEAKING, WAITING }

    /**
     * What the figure acts out outside Atlas Live, from what this phone itself
     * knows (the field test of 2026-12-31: after a hold-to-talk it did not
     * change). Null: nothing of this phone's is going on, so the PC's own
     * state shows. [calm]: the PC says nothing that must not be covered - no
     * card, no error, no cut link.
     */
    fun working(calm: Boolean, hearing: Boolean, thinking: Boolean, speaking: Boolean): Live? = when {
        !calm -> null
        speaking -> Live.SPEAKING
        thinking -> Live.THINKING
        hearing -> Live.LISTENING
        else -> null
    }

    /**
     * Whether the service behind the floating figure still has a reason to be
     * up. [hanging]: "Hang out on my screen", null while it is not read yet.
     */
    fun stillWanted(canDraw: Boolean, iconOn: Boolean, hanging: Boolean?, hangClosed: Boolean): Boolean =
        canDraw && (iconOn || (hanging != false && !hangClosed))

    /** [micOpen]: Live has the microphone open on this phone right now. */
    fun live(speaking: Boolean, thinking: Boolean, micOpen: Boolean): Live = when {
        speaking -> Live.SPEAKING
        thinking -> Live.THINKING
        micOpen -> Live.LISTENING
        else -> Live.WAITING
    }

    /** The line under the figure: fixed words, and why it paused. Never anything said. */
    fun liveWords(now: Live, micOpen: Boolean, why: String): String {
        val doing = when (now) {
            Live.LISTENING -> "Listening"
            Live.THINKING -> "Thinking"
            Live.SPEAKING -> "Speaking"
            Live.WAITING -> why.ifBlank { "Starting\u2026" }
        }
        return (if (micOpen) "\uD83D\uDD34 Mic on" else "Mic off") + " \u00b7 " + doing
    }
}

/**
 * Dragging the floating icon onto the Close circle at the bottom middle of the
 * screen turns it off (the owner's request of 2026-12-23). Pure, so it is
 * tested without a phone. All numbers are screen pixels.
 */
object FloatingClose {
    fun over(
        fingerX: Float,
        fingerY: Float,
        screenWidth: Int,
        screenHeight: Int,
        fromBottom: Int,
        reach: Int,
    ): Boolean {
        val dx = fingerX - screenWidth / 2f
        val dy = fingerY - (screenHeight - fromBottom)
        return dx * dx + dy * dy <= reach.toFloat() * reach
    }
}

/**
 * The icon's size, 0..1, [ms] into its motion: down to [FloatingMotion.low]
 * and back, eased at both ends. The same curve the animator it replaces drew;
 * worked out here so it can be drawn at [FLOATING_FPS] rather than at the
 * screen's own rate, which on a 120 Hz phone was four times the drawing for a
 * change of a pixel or two.
 */
fun floatingScale(move: FloatingMotion, ms: Long): Float {
    if (move == FloatingMotion.STILL) return 1f
    val at = (ms % move.periodMs).toDouble() / move.periodMs
    return (1.0 - (1.0 - move.low) * (1.0 - kotlin.math.cos(2 * Math.PI * at)) / 2.0).toFloat()
}

/** The most times a second anything in the floating window is drawn. */
const val FLOATING_FPS = 30

/**
 * Whether anyone could see a window over other apps: the phone is awake
 * ([interactive] is false with the screen off AND on the always-on display)
 * and unlocked (Android hides such windows behind the lock screen).
 */
fun floatingInSight(interactive: Boolean, locked: Boolean): Boolean = interactive && !locked
