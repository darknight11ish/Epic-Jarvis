package com.jarvis.client.service

import android.app.Notification
import android.content.Context
import android.os.Build
import android.util.Log
import com.jarvis.client.Activity
import com.jarvis.client.LinkState

/**
 * The "live chip": Android's Live Updates, used for the ONE notification Atlas
 * already keeps while it is connected ([EventService]'s link notification).
 * (The owner's pick on 2026-12-06: "Live progress chip on the phone".)
 *
 * WHAT IT DOES. On Android 16 and later a notification that is ongoing, has a
 * title and asks to be promoted can show a small chip in the status bar and a
 * bigger card on the lock screen and the always-on display, with no app open.
 * Atlas asks for that ONLY while something is really going on - a card is
 * waiting for the owner's yes, or Atlas is thinking or working - so the chip
 * answers "is it doing something, and is it waiting for me?" without opening
 * the app. When nothing is going on the notification is exactly what it was
 * before: a quiet line in the drawer.
 *
 * WHAT IT NEVER DOES.
 *  - It adds no notification, no id and no channel. It upgrades the existing
 *    one, so it cannot post twice and cannot outlive the link service.
 *  - It adds no words of its own beyond [Plan.chipText], a fixed, short phrase
 *    built from a count or an activity name. Never a card's title, a tool's
 *    name, a file name or anything the PC read - the same generic words the
 *    notification's own line already says.
 *  - It asks for nothing on a phone where the notification is redacted: when
 *    App lock, "Hide memory lists and chat history" or a phone with no secure
 *    lock screen is in force (`SecurityRules.notificationsLocked`), [plan]
 *    answers null and nothing is promoted. The lock screen is where a chip is
 *    most visible, so that floor comes first.
 *  - It has no button, no approve and no intent of its own. Tapping it opens
 *    Atlas, like the line it replaces. Approving still happens on a card.
 *  - It needs no switch of Atlas's own. Android has one per app (Settings,
 *    Notifications, Live Updates), which is the same split the owner chose for
 *    every other notification on 2026-10-09 ("Android decides whether this
 *    phone shows it"). Turned off there, Android just shows the plain line.
 *
 * WHY REFLECTION. This app builds against androidx.core 1.15.0, whose
 * NotificationCompat has no promotion call, and compile SDK 36's android.jar
 * is not guaranteed to carry the newer platform names. The two platform
 * methods are looked up by name on the running phone instead, and if either is
 * missing - an older Android, an OEM build - the original notification is
 * returned untouched. A chip that fails to appear is harmless; a crash in the
 * link service's foreground notification would not be.
 *
 * COLOUR (2026-12-12). On Android 17 the line under the chip is also
 * coloured with Android's own fixed-meaning colours: orange while a card waits
 * for the owner, blue while Atlas is thinking or working ([Tone], [colour]).
 * Same words, same rules, same switch in Android's settings.
 *
 * NOT MEASURED. Written without a phone or an Android 16+ emulator in hand: the
 * tests below prove WHEN a chip is asked for and that nothing private can be in
 * it. That Android really promotes it, and how the chip looks on the Pixel 11,
 * is a field check for the owner's phone (docs/ARCHITECTURE.md section 8).
 */
object LiveChip {

    /** Live Updates arrived with Android 16 (API 36). Older phones get no chip. */
    const val MIN_SDK = 36

    /** Android 17 (API 37) adds colours with a fixed meaning to Live Updates. */
    const val SEMANTIC_SDK = 37

    /** The chip is narrow (about 96 dp on Android's own page), so keep it short. */
    const val MAX_CHIP_CHARS = 12

    /**
     * What to ask Android to show.
     *
     * @param chipText a fixed, short phrase. Built only from [plan]'s own words
     *   and a count, so it can never carry anything the PC read.
     */
    data class Plan(val chipText: String, val tone: Tone = Tone.INFO)

    /**
     * The colour Android 17 gives the notification's line while it is promoted
     * (Android's "semantic colours", 2026-12-12). Two only, because only two
     * meanings apply: something waits for the owner (orange, Android's
     * "caution"), or Atlas is busy and nothing is needed (blue, "info"). Green
     * and red are never used: Atlas has no "you are safe" or "danger" state to
     * show on a lock screen. Older Android ignores it.
     */
    enum class Tone(val platformField: String) {
        CAUTION("SEMANTIC_STYLE_CAUTION"),
        INFO("SEMANTIC_STYLE_INFO"),
    }

    /**
     * Whether to ask for a chip right now, and with which words. Pure: it reads
     * only its arguments, so the rules are testable with no phone.
     *
     * @param link the event stream's state. Anything but CONNECTED answers
     *   null: "Offline" and "Reconnecting" are not an activity to follow.
     * @param activity what Atlas is doing. Only THINKING and WORKING count;
     *   listening, speaking and paused are the owner's own turn or a standstill.
     * @param pending how many cards wait for the owner's yes. Wins over activity,
     *   because "something needs you" is the useful part of the chip.
     * @param locked `SecurityRules.notificationsLocked`'s answer for this phone
     *   right now. True answers null, always.
     * @param sdk the phone's Android API level.
     */
    fun plan(
        link: LinkState,
        activity: Activity,
        pending: Int,
        locked: Boolean,
        sdk: Int = Build.VERSION.SDK_INT,
    ): Plan? {
        if (sdk < MIN_SDK) return null
        if (locked) return null
        if (link != LinkState.CONNECTED) return null
        return when {
            pending > 9 -> Plan("9+ waiting", Tone.CAUTION)
            pending > 0 -> Plan("$pending waiting", Tone.CAUTION)
            activity == Activity.THINKING -> Plan("Thinking")
            activity == Activity.WORKING -> Plan("Working")
            else -> null
        }
    }

    /**
     * [notification] with the promotion request and the chip words added, or
     * [notification] itself, untouched, when anything about that fails.
     *
     * The notification must already meet Android's rules: ongoing, a title, no
     * custom layout, no group summary, not colorized, a channel above
     * IMPORTANCE_MIN. The link notification does (channel `jarvis_link` is
     * IMPORTANCE_LOW). Whether the owner has Live Updates switched off for
     * Atlas in Android's settings is Android's decision, not this file's.
     */
    fun apply(context: Context, notification: Notification, plan: Plan): Notification =
        try {
            val builder = Notification.Builder.recoverBuilder(context, notification)
            val type = Notification.Builder::class.java
            type.getMethod("setRequestPromotedOngoing", java.lang.Boolean.TYPE)
                .invoke(builder, true)
            type.getMethod("setShortCriticalText", String::class.java)
                .invoke(builder, plan.chipText)
            colour(builder, notification, plan.tone)
            builder.build()
        } catch (e: Throwable) {
            // Not an error worth a crash: the plain notification is what the
            // owner had yesterday. One line in logcat, no text from the notification.
            Log.i(TAG, "live chip not applied: ${e.javaClass.simpleName}")
            notification
        }

    /**
     * On Android 17 and later, gives the notification's existing line the
     * [tone]'s colour by wrapping it in the platform's semantic-style span
     * (`Notification.createSemanticStyleAnnotation`). The WORDS are not
     * changed: the same line, coloured. Looked up by name like the promotion
     * call above; on an older phone, or if any name is missing, nothing is
     * coloured and the chip is applied exactly as before.
     */
    internal fun colour(
        builder: Notification.Builder,
        notification: Notification,
        tone: Tone,
        sdk: Int = Build.VERSION.SDK_INT,
    ) {
        if (sdk < SEMANTIC_SDK) return
        try {
            val line = notification.extras?.getCharSequence(Notification.EXTRA_TEXT)
            if (line.isNullOrEmpty()) return
            val style = Notification::class.java.getField(tone.platformField).getInt(null)
            val span = Notification::class.java
                .getMethod("createSemanticStyleAnnotation", Integer.TYPE)
                .invoke(null, style) ?: return
            val coloured = android.text.SpannableStringBuilder(line)
            coloured.setSpan(span, 0, coloured.length, android.text.Spanned.SPAN_INCLUSIVE_EXCLUSIVE)
            builder.setContentText(coloured)
        } catch (e: Throwable) {
            Log.i(TAG, "live chip colour not applied: ${e.javaClass.simpleName}")
        }
    }

    private const val TAG = "JarvisLiveChip"
}
