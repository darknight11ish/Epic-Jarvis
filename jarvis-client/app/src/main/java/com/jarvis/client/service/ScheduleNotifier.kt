package com.jarvis.client.service

import android.Manifest
import android.app.Notification
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.util.Log
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.MainActivity
import com.jarvis.client.R
import com.jarvis.client.net.NotificationStyle

/**
 * A timer, an alarm or a reminder that went off on the PC, shown on the phone
 * (the owner's decisions of 2026-09-25; docs/JARVIS-API.md section 21).
 *
 * Two things call this: the PC's `schedule` event while the phone is connected
 * ([com.jarvis.client.JarvisRuntime.onScheduleEvent]), and since 2026-12-24 the
 * phone's own alarm for its copy of the same job ([PhoneAlarms]), which is how
 * it rings with the PC off. [PhoneAlarms] keeps the two from ringing twice.
 *
 * On its own channel, [SCHEDULE_CHANNEL_ID] ("Reminders and timers" - the
 * owner's decision of 2026-09-30), NOT the approval channel
 * ([ApprovalNotifier.CHANNEL_ID], `jarvis_approval`): an alarm or an urgent
 * "tell me when" goes on `jarvis_alarm` instead. It is a channel that makes a
 * sound, with the same lock-screen rule an approval has: the locked screen
 * shows only what KIND of thing is due ("Atlas: a reminder is due."), never
 * its words; the words need the phone unlocked. While App lock or "Hide
 * memory lists and chat history" is on, the notification itself says only the
 * kind, too - the caller decides that
 * ([com.jarvis.client.net.Schedule.notification]).
 *
 * SNOOZE (2026-09-25): a timer, alarm or reminder carries one action,
 * "Snooze 10 minutes" ([com.jarvis.client.net.Schedule.SNOOZE]) - never
 * Approve, never "all". It goes to [EventService] (ACTION_SNOOZE), which
 * waits for the link like a notification's Deny and then sends ONE snooze,
 * held on a stale link ([com.jarvis.client.JarvisRuntime.scheduleAct]). A
 * snooze is not an approval: it only sets the same thing to go off once
 * more, later, on the PC, and needs no card. The locked screen's version
 * ([locked]) has no action at all.
 *
 * ONE notification id, 0x3100, told apart by a TAG - the job's key (its id,
 * or `id#match@...` for a "tell me when" match). Android keys a
 * notification by (tag, id), so each job has its own, the same after the
 * app process restarts: a new alarm never replaces one still showing, and a
 * Snooze or Stop pressed on a notification from before a restart still
 * finds its own (bug audit 2026-09-26, #3 - the numbers used to be handed
 * out in memory and started again from the first after a restart). Below
 * [ApprovalNotifier]'s range, whose restore() cancels anything of ours it
 * finds at or above 0x4B00, and below the two services' own. Each
 * notification's buttons carry the key as their intent's data, so two
 * notifications' PendingIntents are never taken for the same one.
 */
object ScheduleNotifier {
    private const val TAG = "ScheduleNotifier"

    /** The one id every schedule notification has; its tag tells them apart. */
    const val NOTIFICATION_ID = NotificationIds.SCHEDULE

    /** Dedicated channel for reminders, timers, and briefings (owner decision, 2026-09-30). */
    const val SCHEDULE_CHANNEL_ID = "jarvis_schedule"

    /**
     * Finished background jobs (2026-12-12). Their own LOW channel: a finished
     * job is a status line the owner did not ask to be woken for, and on the
     * HIGH reminders channel it popped up and made a sound every time.
     */
    const val JOB_DONE_CHANNEL_ID = "jarvis_jobs_done"

    /** The kinds that carry a Snooze (jarvis_schedule.SNOOZABLE). */
    private val SNOOZABLE = com.jarvis.client.net.Schedule.SNOOZABLE

    /**
     * Every "went off" notification Android says is still up, as (tag, job id).
     *
     * Read from Android itself rather than from a set kept here, so a
     * notification posted by an EARLIER process is seen too - that is exactly
     * the case that bit the owner on 2026-10-11 (the job was deleted on the PC
     * while the phone kept ringing, and nothing on this side knew).
     *
     * Only notifications this app posted on [NOTIFICATION_ID], carrying a
     * schedule kind and a job id. An approval card, the Jarvis link, "Live
     * ended" and every other notification are a different id, and a morning
     * briefing's notice carries no kind, so none of them is ever touched.
     */
    fun posted(context: Context): List<Pair<String, String>> {
        val manager = NotificationManagerCompat.from(context)
        val out = ArrayList<Pair<String, String>>()
        runCatching {
            for (s in manager.activeNotifications) {
                if (s.id != NOTIFICATION_ID) continue
                val tag = s.tag ?: continue
                // Only a job "going off": a briefing's notice carries no kind
                // and is never reconciled away.
                if (s.notification.extras.getString(EXTRA_SCHEDULE_KIND).isNullOrEmpty()) continue
                // The job's own id: for a timer, alarm or reminder it is the
                // job id; for a "tell me when" MATCH it is the composed
                // `id#match@…` key, whose job is the id before the separator.
                val key = s.notification.extras.getString(EXTRA_JOB_ID) ?: continue
                if (key.isEmpty()) continue
                out.add(tag to com.jarvis.client.net.Schedule.jobIdFromTag(key))
            }
        }.onFailure { Log.w(TAG, "could not read the live notifications", it) }
        return out
    }

    /** The job id a Snooze action carries. */
    const val EXTRA_JOB_ID = "com.jarvis.client.extra.JOB_ID"

    /**
     * The notification's own tag, carried by Stop, and since 2026-11-03 by
     * Answer too: a routine posts one notice PER PART, each with its own tag
     * (`id#step2@…`), so answering or stopping one must take away exactly that
     * one.
     */
    const val EXTRA_TAG = "com.jarvis.client.extra.NOTIFICATION_TAG"

    /**
     * The PC's kind word for a schedule notification ("timer", "alarm",
     * "reminder", "tellme"), put on the notification by [post] and read back
     * by [posted] to tell a job "going off" apart from every other notice this
     * app posts on the same id (a morning briefing carries no kind).
     */
    const val EXTRA_SCHEDULE_KIND = "com.jarvis.client.extra.SCHEDULE_KIND"

    /**
     * Takes one job's "went off" notification away: after a Snooze went
     * through, and when the PC says the job changed - snoozed, deleted or
     * done somewhere else (bug audit #1). A ringing one stops with it.
     *
     * [tag] names the exact notification when it is not the job id (a
     * "tell me when" match's own key, whose job is the id before the
     * `#match@` separator).
     */
    fun cancel(context: Context, jobId: String, tag: String = jobId) {
        runCatching { NotificationManagerCompat.from(context).cancel(tag, NOTIFICATION_ID) }
    }

    /**
     * Takes away EVERY "went off" notification for ONE job: the row's own, and
     * since 2026-11-03 each PART's (`id#step2@…`).
     *
     * The one caller that needs it is a job CHANGED on the PC - snoozed,
     * deleted or done there, by voice or in Coming up - and the same job acted
     * on here. A routine posts one notice per part, so cancelling only the tag
     * that is the bare job id would leave the parts' notices behind until the
     * next schedule read's reconcile pass. What is read and cancelled is
     * Android's own list ([posted]), never a set kept in memory, so a notice
     * from an earlier process is reached too.
     */
    fun cancelAll(context: Context, jobId: String) {
        cancel(context, jobId)
        for ((tag, id) in posted(context)) {
            if (id == jobId) cancel(context, jobId, tag)
        }
    }

    /**
     * The tag of ONE part's notice for [jobId], when Android says one is up
     * (2026-11-03), or null.
     *
     * A routine's parts are tagged `id#step2@…`, so answering part 2 from the
     * ROW (where nothing carries the notification's own tag) can still take away
     * exactly that part's notice and leave part 3's alone. Read from Android's
     * own list, never from a set kept here, so a notice posted by an earlier
     * process is found too.
     */
    fun tagForPart(context: Context, jobId: String, step: Int): String? =
        posted(context).firstOrNull { (tag, id) ->
            id == jobId && tag.startsWith("$jobId#step$step@")
        }?.first

    /** Distinct per key, so no two notifications share a PendingIntent. */
    private fun keyData(key: String): Uri = Uri.fromParts("jarvis-schedule", key, null)

    private fun allowed(context: Context): Boolean =
        ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) ==
            PackageManager.PERMISSION_GRANTED

    /**
     * Shows one job that went off. [title] and [text] come from
     * [com.jarvis.client.net.Schedule.notification]; [lockScreen] is the
     * kind's lock-screen words, the only thing a locked phone shows.
     *
     * @return whether the notification was actually handed to Android. False
     *   means it was not shown at all: POST_NOTIFICATIONS is not granted, or
     *   Android refused to post it. Nothing that shows a job going off reads
     *   this - the one caller that does is the "Send test" button on Settings
     *   -> Phone notifications, which used to set its own success flag
     *   whatever happened (Android audit 2026-10-08). It said "Test
     *   notification sent." in exactly the state where every approval
     *   notification is dropped too ([ApprovalNotifier] counts those as
     *   silenced), so the one control meant to check the phone's alerts
     *   reported success in the state they never work in.
     */
    fun post(
        context: Context,
        jobId: String,
        kind: String,
        title: String,
        text: String,
        lockScreen: String,
        /** A morning briefing: the tap opens Mind, where the briefing is. */
        openBriefing: Boolean = false,
        /**
         * Keep ringing until seen: an alarm, or an urgent "tell me when"
         * ([com.jarvis.client.net.Schedule.rings]). Then it goes on the alarm
         * channel ([ALARM_CHANNEL_ID]), its sound and vibration repeat
         * (`FLAG_INSISTENT`) until the notification is opened, pulled down,
         * tapped, stopped or swiped away. It is marked ongoing, which keeps it
         * from being swiped away on Android 13; Android 14 and later let any
         * such notification be swiped away (which also stops it).
         */
        ring: Boolean = false,
        /** Several notices for one job ("every time"): one each, not one replacing the last. */
        key: String = jobId,
        /**
         * Heard more than ten minutes after it went off (the owner's decision
         * of 2026-09-26): no sound, no ringing and no Snooze - a notice of
         * when it was missed ([com.jarvis.client.net.Schedule.missedWords]).
         */
        quiet: Boolean = false,
        /**
         * Goes by itself after this long, ringing or not ("ring my phone",
         * 2026-09-28: [com.jarvis.client.net.FindPhone.ringMillis]). Null: it
         * stays until seen, as an alarm does.
         */
        timeoutMs: Long? = null,
        /**
         * A SCHEDULE notification, in the words the PC used for its kind
         * ("timer", "alarm", "reminder", "tellme") - empty for anything that
         * is not one (a morning briefing). It is put on the notification, and
         * [posted] hands back only the ones that carry it, so
         * `JarvisRuntime.reconcileScheduleNotifications` can never take away a
         * briefing's notice because its job is not in `GET /api/schedule`.
         */
        scheduleKind: String = "",
        /**
         * The question this reminder asks (2026-11-02), or null for every
         * reminder that does not. Its buttons become the notification's
         * actions, in the owner's own words: pressing one is a LOG, not an
         * approval - no card, like ticking a to-do item - and the answer is
         * only taken with the phone unlocked, because it writes a personal
         * record.
         *
         * THREE is the ceiling. Android draws at most three actions, and the
         * PC refuses a fourth (`jarvis_schedule.MAX_ASK_BUTTONS`), so a
         * question's buttons REPLACE this notification's own Snooze and Stop:
         * an ask reminder carries exactly the buttons the owner wrote. Nothing
         * rings here - an ask is a reminder, and a reminder never rings - so no
         * Stop is lost.
         */
        ask: com.jarvis.client.net.Schedule.Ask? = null,
        /** A repeating job: its notification also offers [TURN_OFF]. */
        repeats: Boolean = false,
        /**
         * WHICH PART of a routine this notification is about (2026-11-03), or
         * null for every ordinary job. Each part is its own notice - its own
         * tag ([key]) and its own buttons - and pressing one sends that part's
         * index with the answer ([JarvisRuntime.scheduleAnswer]), so "part 2's
         * Done" can never tick off part 3.
         */
        step: Int? = null,
        /**
         * This time was already told here by the phone's own alarm
         * ([PhoneAlarms]): the PC's copy replaces the words and buttons
         * without a second sound.
         */
        again: Boolean = false,
    ): Boolean {
        if (!allowed(context)) {
            Log.w(TAG, "POST_NOTIFICATIONS is not granted, so a $kind that went off is not shown")
            return false
        }
        if (ring && !quiet) {
            return postRinging(
                context, key, jobId, kind, title, text, lockScreen, openBriefing, timeoutMs, scheduleKind, repeats,
            )
        }
        // The owner's notification style (2026-10-30) is used for a reminder,
        // timer or alarm that has just gone off - never for a briefing, and
        // never for the quiet "you missed it" notice, which deliberately has no
        // action and no fuss. While [locked] the plain layout is used, so the
        // hidden/most-private case looks exactly as it did before.
        val locked = com.jarvis.client.data.SecurityRules.notificationsLocked(
            JarvisRuntime.settings.security.value,
            com.jarvis.client.platform.DeviceSecure.isSecure(context),
        )
        val n = NotificationCompat.Builder(context, SCHEDULE_CHANNEL_ID)
            // Stays on this phone unless the owner turned on "Show
            // notifications on a compatible watch" (Brain, off by default) -
            // Android bridges notifications to a paired device otherwise.
            .setLocalOnly(!JarvisRuntime.watchNotificationsAllowed())
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(title)
            .setContentText(text)
            .setStyle(NotificationCompat.BigTextStyle().bigText(text))
            .setCategory(
                when (kind) {
                    "alarm" -> NotificationCompat.CATEGORY_ALARM
                    in com.jarvis.client.net.Schedule.NOTICES -> NotificationCompat.CATEGORY_STATUS
                    else -> NotificationCompat.CATEGORY_REMINDER
                },
            )
            // Never a full-screen intent: this is a notification, not the
            // phone's own alarm clock.
            .setPriority(NotificationCompat.PRIORITY_DEFAULT)
            .setVisibility(NotificationCompat.VISIBILITY_PRIVATE)
            .setPublicVersion(locked(context, lockScreen))
            .setAutoCancel(true)
            // Phone quiet hours (PhoneQuiet): during the PC's quiet window an
            // everyday reminder, timer or briefing notice still arrives, but
            // silently. An alarm never goes quiet, here or on the PC.
            .setSilent(quiet || again || (kind != "alarm" && JarvisRuntime.phoneQuietNow()))
            .setOnlyAlertOnce(again)
            .setContentIntent(open(context, key, openBriefing))
            // The job this notification belongs to, on the notification
            // itself: `posted` reads it back so a notification whose job the
            // PC no longer lists can be taken away even after a restart.
            .addExtras(
                android.os.Bundle().apply {
                    putString(EXTRA_JOB_ID, jobId)
                    putString(EXTRA_SCHEDULE_KIND, scheduleKind)
                },
            )
            .apply {
                if (ask != null && !quiet && ask.buttons.isNotEmpty()) {
                    // The owner's own buttons, in his own words and his own
                    // order. ONE action each; the index is what is sent, never
                    // the label, so a re-worded button cannot be answered by
                    // accident. A routine's part carries its own index too, so
                    // the PC knows WHICH part was answered.
                    ask.buttons.forEachIndexed { index, button ->
                        addAction(
                            R.drawable.ic_notification,
                            button.label,
                            answerIntent(context, jobId, key, index, step),
                        )
                    }
                } else if (kind in SNOOZABLE && !openBriefing && !quiet) {
                    addAction(
                        R.drawable.ic_notification,
                        com.jarvis.client.net.Schedule.SNOOZE,
                        snoozeIntent(context, jobId, key),
                    )
                }
                // A way to take this notification away without opening
                // anything (the owner's report of 2026-10-11: on the desktop
                // "theres not turn off alarm, only a snooze", and the same
                // shape was measured here - a timer's notification carried
                // Snooze and nothing else, so it could only be snoozed or
                // tapped through into the app). Stop is the ringing path's own
                // button: it silences and removes exactly this notification
                // and does nothing else. The quiet/late notice below keeps NO
                // action - that is the owner's decision of 2026-09-26.
                //
                // A question keeps three actions at most, so Stop is not added
                // beside them: Android draws three, and the owner's own three
                // buttons are what he wrote. Swiping the notification away and
                // the content tap still close it.
                if (!quiet && !openBriefing && ask == null) {
                    if (repeats && kind in SNOOZABLE) {
                        addAction(0, TURN_OFF, turnOffIntent(context, jobId, key))
                    }
                    // A status notice is swiped away; it has nothing to stop.
                    if (kind !in com.jarvis.client.net.Schedule.NOTICES) {
                        addAction(0, STOP, stopIntent(context, key))
                    }
                }
            }
            // A reminder/timer that went off may be drawn in the owner's own
            // style (2026-10-30). A no-op unless one is live for reminders and
            // the phone is not hiding content; it changes only how the words
            // are drawn, never the Snooze/Stop actions or the tap-through.
            .apply {
                if (!quiet && !openBriefing && scheduleKind.isNotEmpty()) {
                    StyledNotification.apply(
                        this, context, NotificationStyle.Kind.REMINDER, title, text, locked,
                    )
                }
            }
            .build()
        return runCatching { NotificationManagerCompat.from(context).notify(key, NOTIFICATION_ID, n) }
            .onFailure { Log.w(TAG, "could not post a $kind that went off", it) }
            .isSuccess
    }

    /**
     * A background job that ENDED (2026-11-16), on its own quiet channel
     * ([JOB_DONE_CHANNEL_ID], "Finished tasks", LOW since 2026-12-12 - it used
     * to share the HIGH reminders channel and so popped up and made a sound),
     * and on its own notification id ([NotificationIds.JOB_DONE]) because
     * [posted] reconciles that channel's job-keyed posts against
     * `GET /api/schedule`, and a background job is not in that list - sharing
     * the number would let the next schedule read cancel this notice.
     *
     * WHAT IT SAYS: the job's label and its state, and never the result, the
     * params or the error text ([com.jarvis.client.net.Jobs.notification]).
     * While App lock or "Hide memory lists" is on, [lockScreen] is the only
     * thing a locked phone shows, and it names the kind of thing and nothing
     * about the job itself.
     *
     * The TAG is `Jobs.doneKey(jobId, state)`, so a replayed event after a
     * reconnect - or the PC's durable outbox re-announcing after a restart -
     * REPLACES this notice instead of posting a second one, even across an app
     * restart (Android keys a notification by tag and id).
     *
     * @return whether Android actually took it: false when POST_NOTIFICATIONS
     *   is not granted, or Android refused. Nothing that reports a job reads
     *   this (the same rule [post] states); a notice that could not be shown
     *   must not change what the app says about the job.
     */
    fun postJobDone(
        context: Context,
        jobId: String,
        state: String,
        title: String,
        text: String,
        lockScreen: String,
    ): Boolean {
        if (!allowed(context)) {
            Log.w(TAG, "POST_NOTIFICATIONS is not granted, so a finished job is not shown")
            return false
        }
        val tag = com.jarvis.client.net.Jobs.doneKey(jobId, state)
        val n = NotificationCompat.Builder(context, JOB_DONE_CHANNEL_ID)
            .setLocalOnly(!JarvisRuntime.watchNotificationsAllowed())
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(title)
            .setContentText(text)
            .setStyle(NotificationCompat.BigTextStyle().bigText(text))
            // A status line, never an alarm: it does not ring, does not repeat
            // and is not ongoing. The owner did not ask to be woken.
            .setCategory(NotificationCompat.CATEGORY_STATUS)
            .setPriority(NotificationCompat.PRIORITY_LOW)
            .setVisibility(NotificationCompat.VISIBILITY_PRIVATE)
            .setPublicVersion(locked(context, lockScreen))
            .setAutoCancel(true)
            // Phone quiet hours (PhoneQuiet): a finished job at 3 AM waits in
            // the shade without a sound.
            .setSilent(JarvisRuntime.phoneQuietNow())
            .setContentIntent(openWork(context, tag))
            .apply {
                // Reply to Atlas from here (2026-12-12): only while the notice
                // itself is not hidden, and only after the phone is unlocked.
                if (JarvisRuntime.notificationReplyOffered()) addAction(replyAction(context, tag, title))
            }
            .build()
        return runCatching {
            NotificationManagerCompat.from(context).notify(tag, NotificationIds.JOB_DONE, n)
        }
            .onFailure { Log.w(TAG, "could not post the notice for a finished job", it) }
            .isSuccess
    }

    /** The title a Reply carries, so the reply can say what it answers. */
    const val EXTRA_REPLY_TITLE = "com.jarvis.client.extra.REPLY_TITLE"

    /**
     * The Reply button on a finished job's notice
     * ([com.jarvis.client.net.NotificationReply]). The box's words go to
     * [EventService] (ACTION_REPLY), which sends them to Atlas as a chat
     * message. The intent is explicit and MUTABLE because Android has to add
     * the typed words to it; nothing else on it can change what it does. The
     * button needs the phone unlocked first, and it shows no app screen.
     */
    private fun replyAction(context: Context, tag: String, title: String): NotificationCompat.Action {
        val input = androidx.core.app.RemoteInput.Builder(com.jarvis.client.net.NotificationReply.RESULT_KEY)
            .setLabel(com.jarvis.client.net.NotificationReply.HINT)
            .build()
        val intent = Intent(context, EventService::class.java)
            .setAction(EventService.ACTION_REPLY)
            .setData(keyData(tag))
            .putExtra(EXTRA_TAG, tag)
            .putExtra(EXTRA_REPLY_TITLE, title)
        val pending = PendingIntent.getService(
            context,
            tag.hashCode(),
            intent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_MUTABLE,
        )
        return NotificationCompat.Action.Builder(0, com.jarvis.client.net.NotificationReply.LABEL, pending)
            .addRemoteInput(input)
            .setAllowGeneratedReplies(false)
            .setSemanticAction(NotificationCompat.Action.SEMANTIC_ACTION_REPLY)
            .setShowsUserInterface(false)
            .setAuthenticationRequired(true)
            .build()
    }

    /**
     * A Live errand asked on this phone ended while Live was not on here
     * (2026-12-19, voice/LiveErrands.kt). The PC's fixed words only - never
     * the question and never the answer, which are in the chat. Tapping it
     * opens the app; it answers nothing and approves nothing.
     */
    fun postErrandDone(
        context: Context,
        errandId: String,
        title: String,
        text: String,
        lockScreen: String,
    ): Boolean {
        if (!allowed(context)) return false
        val tag = "errand:$errandId"
        val open = PendingIntent.getActivity(
            context,
            tag.hashCode(),
            Intent(context, MainActivity::class.java)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        val n = NotificationCompat.Builder(context, JOB_DONE_CHANNEL_ID)
            .setLocalOnly(!JarvisRuntime.watchNotificationsAllowed())
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(title)
            .setContentText(text)
            .setCategory(NotificationCompat.CATEGORY_STATUS)
            .setPriority(NotificationCompat.PRIORITY_LOW)
            .setVisibility(NotificationCompat.VISIBILITY_PRIVATE)
            .setPublicVersion(locked(context, lockScreen))
            .setAutoCancel(true)
            .setContentIntent(open)
            .build()
        return runCatching {
            NotificationManagerCompat.from(context).notify(tag, NotificationIds.JOB_DONE, n)
            true
        }.getOrElse {
            Log.w(TAG, "could not show a finished errand", it)
            false
        }
    }

    /**
     * After a Reply: the same notice, now saying what happened to the reply
     * and with no Reply box, because Android keeps showing a spinner until the
     * notice changes. Atlas's answer is never put here; it is in the app.
     */
    fun postReplyOutcome(context: Context, tag: String, title: String, words: String) {
        if (!allowed(context)) return
        val n = NotificationCompat.Builder(context, SCHEDULE_CHANNEL_ID)
            .setLocalOnly(!JarvisRuntime.watchNotificationsAllowed())
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(title.ifBlank { context.getString(R.string.app_name) })
            .setContentText(words)
            .setStyle(NotificationCompat.BigTextStyle().bigText(words))
            .setCategory(NotificationCompat.CATEGORY_STATUS)
            .setPriority(NotificationCompat.PRIORITY_DEFAULT)
            .setVisibility(NotificationCompat.VISIBILITY_PRIVATE)
            .setPublicVersion(locked(context, context.getString(R.string.app_name)))
            .setOnlyAlertOnce(true)
            .setAutoCancel(true)
            .setContentIntent(openWork(context, tag))
            .build()
        runCatching { NotificationManagerCompat.from(context).notify(tag, NotificationIds.JOB_DONE, n) }
            .onFailure { Log.w(TAG, "could not update a notice after a reply", it) }
    }

    /**
     * The one action a finished job's notice has: tapping it opens the app at
     * its Work pane, where the result already is and was never sent here. It
     * answers nothing and approves nothing - the same navigation-only shape
     * every other tap-through in this file has.
     */
    private fun openWork(context: Context, tag: String): PendingIntent =
        PendingIntent.getActivity(
            context,
            tag.hashCode(),
            Intent(context, MainActivity::class.java)
                .setAction(MainActivity.ACTION_OPEN_WORK)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )

    /**
     * The one that keeps ringing. Still never a full-screen intent, and still
     * the lock-screen rule: a locked phone shows only [lockScreen]. Its
     * button is Stop - it silences and removes this notification and does
     * nothing else - and, on an alarm going off, Snooze beside it (the same
     * one-off copy ten minutes later as on a quiet notification). Nothing
     * here can approve anything.
     *
     * Do Not Disturb: nothing here overrides it. The channel's sound is an
     * ALARM sound (`USAGE_ALARM`) and the notification is `CATEGORY_ALARM`,
     * and Android lets alarms through Do Not Disturb by default (Settings ->
     * Do Not Disturb -> Alarms), so it rings unless the owner turned that off.
     *
     * @return [post]'s own answer: false when Android refused to post it.
     */
    private fun postRinging(
        context: Context,
        key: String,
        jobId: String,
        kind: String,
        title: String,
        text: String,
        lockScreen: String,
        openBriefing: Boolean,
        timeoutMs: Long? = null,
        scheduleKind: String = "",
        repeats: Boolean = false,
    ): Boolean {
        val n = NotificationCompat.Builder(context, ALARM_CHANNEL_ID)
            // Stays on this phone unless the owner turned on "Show
            // notifications on a compatible watch" (Brain, off by default) -
            // Android bridges notifications to a paired device otherwise.
            .setLocalOnly(!JarvisRuntime.watchNotificationsAllowed())
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(title)
            .setContentText(text)
            .setStyle(NotificationCompat.BigTextStyle().bigText(text))
            .setCategory(NotificationCompat.CATEGORY_ALARM)
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setVisibility(NotificationCompat.VISIBILITY_PRIVATE)
            .setPublicVersion(locked(context, lockScreen))
            .setOngoing(true)
            .setAutoCancel(true)
            .setContentIntent(open(context, key, openBriefing))
            .addExtras(
                android.os.Bundle().apply {
                    putString(EXTRA_JOB_ID, jobId)
                    putString(EXTRA_SCHEDULE_KIND, scheduleKind)
                },
            )
            .addAction(0, STOP, stopIntent(context, key))
            .apply {
                // "Ring my phone": it stops by itself after its time.
                if (timeoutMs != null && timeoutMs > 0) setTimeoutAfter(timeoutMs)
                if (kind in SNOOZABLE && !openBriefing) {
                    addAction(
                        R.drawable.ic_notification,
                        com.jarvis.client.net.Schedule.SNOOZE,
                        snoozeIntent(context, jobId, key),
                    )
                }
                if (repeats && kind in SNOOZABLE) {
                    addAction(0, TURN_OFF, turnOffIntent(context, jobId, key))
                }
            }
            .build()
        n.flags = n.flags or Notification.FLAG_INSISTENT
        return runCatching { NotificationManagerCompat.from(context).notify(key, NOTIFICATION_ID, n) }
            .onFailure { Log.w(TAG, "could not post a ringing $kind", it) }
            .isSuccess
    }

    /**
     * Turn off, on a repeating job only: to [EventService], which pauses it on
     * the PC. It can be resumed in Coming up.
     */
    private fun turnOffIntent(context: Context, jobId: String, key: String): PendingIntent =
        PendingIntent.getService(
            context,
            0,
            Intent(context, EventService::class.java)
                .setAction(EventService.ACTION_TURN_OFF_JOB)
                .setData(keyData(key))
                .putExtra(EXTRA_JOB_ID, jobId)
                .putExtra(EXTRA_TAG, key),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )

    /**
     * Stop: to [EventService], which cancels this one notification and tells
     * the PC this time is over (`{"do": "stop"}`).
     */
    private fun stopIntent(context: Context, key: String): PendingIntent =
        PendingIntent.getService(
            context,
            0,
            Intent(context, EventService::class.java)
                .setAction(EventService.ACTION_STOP_RINGING)
                .setData(keyData(key))
                .putExtra(EXTRA_TAG, key),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )

    /** Stops one ringing notification (the Stop button): the one with this tag, nothing else. */
    fun stopRinging(context: Context, tag: String?) {
        if (tag.isNullOrEmpty()) return
        runCatching { NotificationManagerCompat.from(context).cancel(tag, NOTIFICATION_ID) }
    }

    /**
     * The tags of every notification of ours that is RINGING now: on the
     * alarm channel and still insistent ([postRinging]). Read from Android's
     * own list, so one posted by an earlier process counts too. For the quick
     * phrase "Stop" (voice/QuickStop.kt), which is armed only while this is
     * not empty. A ringing notice whose sound the owner already silenced by
     * pulling the shade down is still listed (Android keeps the flag), so a
     * "stop" then takes it away - which is what its Stop button would do.
     */
    fun ringingTags(context: Context): List<String> = runCatching {
        NotificationManagerCompat.from(context).activeNotifications
            .filter { s ->
                s.id == NOTIFICATION_ID &&
                    s.notification.channelId == ALARM_CHANNEL_ID &&
                    (s.notification.flags and Notification.FLAG_INSISTENT) != 0
            }
            .mapNotNull { it.tag }
    }.getOrElse {
        Log.w(TAG, "could not read the live notifications", it)
        emptyList()
    }

    /**
     * The quick phrase "Stop": exactly what each ringing notice's own Stop
     * button does, for every one ringing now: it goes from this phone and the
     * PC is told this time is over. Nothing is decided. Returns how many were
     * stopped.
     */
    fun stopAllRinging(context: Context): Int {
        val tags = ringingTags(context)
        for (tag in tags) {
            stopRinging(context, tag)
            runCatching {
                context.startService(
                    Intent(context, EventService::class.java)
                        .setAction(EventService.ACTION_STOP_RINGING)
                        .putExtra(EXTRA_TAG, tag),
                )
            }.onFailure { Log.w(TAG, "could not tell the PC a ring was stopped", it) }
        }
        return tags.size
    }

    /** The alarm channel (JarvisApp creates it): alarms and urgent "tell me when"s. */
    const val ALARM_CHANNEL_ID = "jarvis_alarm"
    const val STOP = "Stop"

    /** The button that pauses a repeating job on the PC. */
    private const val TURN_OFF = "Turn off"

    private fun locked(context: Context, lockScreen: String): Notification =
        NotificationCompat.Builder(context, SCHEDULE_CHANNEL_ID)
            // Stays on this phone unless the owner turned on "Show
            // notifications on a compatible watch" (Brain, off by default) -
            // Android bridges notifications to a paired device otherwise.
            .setLocalOnly(!JarvisRuntime.watchNotificationsAllowed())
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(context.getString(R.string.app_name))
            .setContentText(lockScreen)
            .setVisibility(NotificationCompat.VISIBILITY_PUBLIC)
            .build()

    private fun snoozeIntent(context: Context, jobId: String, key: String): PendingIntent {
        val intent = Intent(context, EventService::class.java)
            .setAction(EventService.ACTION_SNOOZE)
            .setData(keyData(key))
            .putExtra(EXTRA_JOB_ID, jobId)
        return PendingIntent.getService(
            context,
            0,
            intent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
    }

    /**
     * The job id an Answer carries - the same extra Snooze uses.
     *
     * The button's INDEX is [EXTRA_BUTTON] and never its label: the PC reads the
     * question and its buttons back from its own row, so a page - or a
     * notification - can never name what is written. A routine's part adds
     * [EXTRA_STEP], its index inside the same row, for the same reason.
     *
     * The notification's own TAG travels too (2026-11-03): one routine now posts
     * one notice PER PART, so answering part 2 must take away part 2's notice
     * and not part 1's.
     */
    const val EXTRA_BUTTON = "com.jarvis.client.extra.BUTTON_INDEX"

    /** WHICH PART of a routine an Answer carries (2026-11-03); absent for an ordinary job. */
    const val EXTRA_STEP = "com.jarvis.client.extra.STEP_INDEX"

    /**
     * One of a question's buttons, pressed. To [EventService], which waits for
     * the link like Snooze does and then sends ONE answer
     * ([com.jarvis.client.JarvisRuntime.scheduleAnswer]). The notification's own
     * data carries the job's key, so two questions' PendingIntents are never
     * taken for the same one, and the same question's three buttons are told
     * apart by the request code, which is the button's index.
     */
    private fun answerIntent(context: Context, jobId: String, key: String,
                             index: Int, step: Int? = null): PendingIntent {
        val intent = Intent(context, EventService::class.java)
            .setAction(EventService.ACTION_ANSWER)
            .setData(keyData(key))
            .putExtra(EXTRA_JOB_ID, jobId)
            .putExtra(EXTRA_BUTTON, index)
            .putExtra(EXTRA_TAG, key)
        if (step != null) intent.putExtra(EXTRA_STEP, step)
        return PendingIntent.getService(
            context,
            index + 1,
            intent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
    }

    private fun open(context: Context, key: String, openBriefing: Boolean): PendingIntent {
        val intent = Intent(context, MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
        if (openBriefing) intent.action = MainActivity.ACTION_OPEN_BRIEFING
        return PendingIntent.getActivity(
            context,
            key.hashCode(),
            intent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
    }
}
