package com.jarvis.client.service

import android.app.Notification
import android.content.Context
import android.os.Build
import android.util.Log
import com.jarvis.client.Activity
import com.jarvis.client.LinkState
import com.jarvis.client.net.JobRecord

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
 * NOT MEASURED. Written without a phone or an Android 16+ emulator in hand: the
 * tests below prove WHEN a chip is asked for and that nothing private can be in
 * it. That Android really promotes it, and how the chip looks on the Pixel 11,
 * is a field check for the owner's phone (docs/ARCHITECTURE.md section 8).
 */
object LiveChip {

    /** Live Updates arrived with Android 16 (API 36). Older phones get no chip. */
    const val MIN_SDK = 36

    /** The chip is narrow (about 96 dp on Android's own page), so keep it short. */
    const val MAX_CHIP_CHARS = 12

    /**
     * What to ask Android to show.
     *
     * @param chipText a fixed, short phrase. Built only from [plan]'s own words
     *   and a count, so it can never carry anything the PC read.
     */
    data class Plan(val chipText: String)

    // ------------------------------- live job progress (2026-12-12) ----
    // The owner's pick: "Live job progress on the phone's lock screen and
    // status bar". A background job the owner approved (a long download, a
    // build, a sweep through a folder) now shows on the same ongoing link
    // notification: how many are running, and how far along the one job is
    // when there is exactly one and the PC says. Counts and a percent only -
    // never a job's label, which can name a file or a person.

    /**
     * What the link notification says about background jobs right now.
     *
     * @param running how many jobs are in the "running" state. Queued ones wait
     *   and are not counted, so the number is what is moving.
     * @param percent 0..100 when exactly one job runs and the PC sent its
     *   progress; null otherwise (two jobs at different points have no one
     *   honest percent, and open-ended work has none at all).
     */
    data class JobsNow(val running: Int, val percent: Int?)

    /** The job rows' state word for "moving now" (`Jobs.stateWords`). */
    const val RUNNING = "running"

    /** [JobsNow] for [jobs], or null when none is running. Pure. */
    fun jobsNow(jobs: List<JobRecord>): JobsNow? {
        val running = jobs.filter { it.state == RUNNING }
        if (running.isEmpty()) return null
        val percent = running.singleOrNull()?.progress
            ?.takeIf { !it.isNaN() }
            ?.let { (it.coerceIn(0f, 1f) * 100).toInt() }
        return JobsNow(running.size, percent)
    }

    /**
     * The link notification's own line for [jobs]: "1 job running, 40% done",
     * "1 job running" or "3 jobs running". A count and a number only, so it is
     * the same on a redacted phone as on an open one.
     */
    fun jobsLine(jobs: JobsNow): String = when {
        jobs.running == 1 && jobs.percent != null -> "1 job running, ${jobs.percent}% done"
        jobs.running == 1 -> "1 job running"
        else -> "${jobs.running} jobs running"
    }

    /** The chip's words for [jobs]: "Job 40%", "1 job", "3 jobs" or "9+ jobs". */
    fun jobsChip(jobs: JobsNow): String = when {
        jobs.running == 1 && jobs.percent != null -> "Job ${jobs.percent}%"
        jobs.running == 1 -> "1 job"
        jobs.running > 9 -> "9+ jobs"
        else -> "${jobs.running} jobs"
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
     * @param jobs the background jobs running now ([jobsNow]). Comes after a
     *   waiting card and before thinking or working: a job's progress says
     *   more than "Working", which it usually is at the same time.
     */
    fun plan(
        link: LinkState,
        activity: Activity,
        pending: Int,
        locked: Boolean,
        sdk: Int = Build.VERSION.SDK_INT,
        jobs: JobsNow? = null,
    ): Plan? {
        if (sdk < MIN_SDK) return null
        if (locked) return null
        if (link != LinkState.CONNECTED) return null
        return when {
            pending > 9 -> Plan("9+ waiting")
            pending > 0 -> Plan("$pending waiting")
            jobs != null && jobs.running > 0 -> Plan(jobsChip(jobs))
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
            builder.build()
        } catch (e: Throwable) {
            // Not an error worth a crash: the plain notification is what the
            // owner had yesterday. One line in logcat, no text from the notification.
            Log.i(TAG, "live chip not applied: ${e.javaClass.simpleName}")
            notification
        }

    private const val TAG = "JarvisLiveChip"
}
