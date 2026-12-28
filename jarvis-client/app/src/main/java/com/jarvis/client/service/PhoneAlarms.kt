package com.jarvis.client.service

import android.Manifest
import android.app.AlarmManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.SharedPreferences
import android.content.pm.PackageManager
import android.net.Uri
import android.os.UserManager
import android.util.Log
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import androidx.core.content.edit
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.MainActivity
import com.jarvis.client.R
import com.jarvis.client.net.PhoneRing
import com.jarvis.client.net.Schedule

/**
 * Android's own alarms for the phone's copy of the PC's timers, alarms and
 * reminders (the owner's yes of 2026-12-24). The rules are in [PhoneRing].
 *
 * THE ONE PLACE IN THE APP WITH AN EXACT ALARM. `UpcomingTest` holds every
 * other file to none. The permission is `USE_EXACT_ALARM`, which Android grants
 * to an alarm app at install with nothing to tap; it needs no Google services,
 * so it works on GrapheneOS.
 *
 * TWO STORES. Times, job ids and kinds are in device-protected storage, which
 * opens straight after a restart, so an alarm still rings before the first
 * unlock (GrapheneOS restarts a phone left locked). The owner's words are in
 * ordinary storage, which stays shut until that unlock: a ring before it says
 * only what kind of thing is due.
 */
object PhoneAlarms {
    private const val TAG = "PhoneAlarms"
    private const val FILE = "jarvis-phone-alarms"
    private const val WORDS_FILE = "jarvis-phone-alarm-words"
    private const val ON = "on"
    private const val ENTRIES = "entries"
    private const val SHOWN = "shown"
    private const val OFFSET = "offset_ms"
    private const val WORDS = "words"

    const val ACTION_RING = "com.jarvis.client.PHONE_RING"
    const val ACTION_STOP = "com.jarvis.client.PHONE_RING_STOP"
    const val ACTION_AUTOMATION_TIMER = "com.jarvis.client.AUTOMATION_TIMER"
    const val EXTRA_JOB_ID = "job"
    const val EXTRA_KIND = "kind"
    const val EXTRA_DUE = "due"
    const val EXTRA_AT = "at"

    /** A ring before the first unlock stops by itself after this long. */
    private const val LOCKED_RING_MS = 10L * 60L * 1000L

    private fun times(context: Context): SharedPreferences =
        context.applicationContext.createDeviceProtectedStorageContext()
            .getSharedPreferences(FILE, Context.MODE_PRIVATE)

    private fun words(context: Context): SharedPreferences? =
        if (!unlocked(context)) null
        else context.applicationContext.getSharedPreferences(WORDS_FILE, Context.MODE_PRIVATE)

    private fun unlocked(context: Context): Boolean =
        context.getSystemService(UserManager::class.java)?.isUserUnlocked != false

    private fun entries(context: Context) = PhoneRing.decodeEntries(times(context).getString(ENTRIES, null))
    private fun shown(context: Context) = PhoneRing.decodeShown(times(context).getString(SHOWN, null))
    private fun wordMap(context: Context) = PhoneRing.decodeWords(words(context)?.getString(WORDS, null))

    /** On unless the owner switched it off (Reminders screen, this phone only). */
    fun enabled(context: Context): Boolean = times(context).getBoolean(ON, true)

    @Synchronized
    fun setEnabled(context: Context, on: Boolean) {
        if (!on) clear(context)
        times(context).edit { putBoolean(ON, on) }
    }

    /** Forget every copy and cancel every alarm: switched off, or unpaired. */
    @Synchronized
    fun clear(context: Context) {
        entries(context).forEach { cancel(context, it) }
        times(context).edit { remove(ENTRIES); remove(SHOWN); remove(OFFSET) }
        words(context)?.edit { clear() }
    }

    /** A `GET /api/schedule` that succeeded: the copy now matches the PC. */
    @Synchronized
    fun sync(context: Context, view: Schedule.View, elsewhere: List<Pair<String, Double>> = emptyList()) {
        if (!enabled(context) || !unlocked(context)) return
        val now = System.currentTimeMillis()
        val before = entries(context)
        val plan = PhoneRing.plan(view, now, before, elsewhere)
        // An alarm already due is left alone: Android may be delivering it now.
        before.filter { it.atMs > now && it !in plan }.forEach { cancel(context, it) }
        plan.take(PhoneRing.MAX_ARMED).forEach { arm(context, it) }
        words(context)?.edit { putString(WORDS, PhoneRing.encodeWords(PhoneRing.words(view, wordMap(context), plan))) }
        times(context).edit {
            putString(ENTRIES, PhoneRing.encodeEntries(plan))
            putLong(OFFSET, PhoneRing.offsetMs(view.now, now))
        }
    }

    /** After a restart or an app update Android has forgotten the alarms. */
    @Synchronized
    fun rearm(context: Context) {
        if (!enabled(context)) return
        val now = System.currentTimeMillis()
        // Something due while the phone was off goes off at once, and [ring]
        // turns it into a quiet "missed" note. A day later it is dropped.
        val keep = entries(context).filter { it.atMs > now - 24L * 60L * 60L * 1000L }
        keep.take(PhoneRing.MAX_ARMED).forEach { arm(context, it) }
        times(context).edit { putString(ENTRIES, PhoneRing.encodeEntries(keep)) }
    }

    private fun intent(context: Context, e: PhoneRing.Entry): Intent =
        Intent(context, PhoneAlarmReceiver::class.java)
            .setAction(ACTION_RING)
            .setData(Uri.fromParts("jarvis-ring", "${e.jobId}@${e.due.toLong()}", null))

    private fun pending(context: Context, e: PhoneRing.Entry): PendingIntent =
        PendingIntent.getBroadcast(
            context,
            0,
            intent(context, e)
                .putExtra(EXTRA_JOB_ID, e.jobId)
                .putExtra(EXTRA_KIND, e.kind)
                .putExtra(EXTRA_DUE, e.due)
                .putExtra(EXTRA_AT, e.atMs),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )

    private fun cancel(context: Context, e: PhoneRing.Entry) {
        runCatching {
            context.getSystemService(AlarmManager::class.java)?.cancel(pending(context, e))
        }
    }

    private fun arm(context: Context, e: PhoneRing.Entry) {
        val manager = context.getSystemService(AlarmManager::class.java) ?: return
        val pi = pending(context, e)
        runCatching {
            if (!manager.canScheduleExactAlarms()) {
                // Not expected with USE_EXACT_ALARM. Late is better than never.
                manager.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, e.atMs, pi)
            } else if (e.kind == "reminder") {
                manager.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, e.atMs, pi)
            } else {
                // An alarm or a timer: shown as the phone's next alarm, and
                // never held back by battery saving.
                val show = PendingIntent.getActivity(
                    context, 0, Intent(context, MainActivity::class.java),
                    PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
                )
                manager.setAlarmClock(AlarmManager.AlarmClockInfo(e.atMs, show), pi)
            }
        }.onFailure { Log.w(TAG, "could not set an alarm for a ${e.kind}", it) }
    }

    /**
     * A timer started by one of the phone's automations (2026-12-27;
     * [PhoneAutomationAlerts]). It is kept here because this is the one place
     * with an exact alarm, and it rings whether or not the PC's copies do.
     */
    fun armAutomationTimer(context: Context, id: String, atMs: Long) {
        val manager = context.getSystemService(AlarmManager::class.java) ?: return
        val pi = PendingIntent.getBroadcast(
            context,
            0,
            Intent(context, PhoneAlarmReceiver::class.java)
                .setAction(ACTION_AUTOMATION_TIMER)
                .setData(Uri.fromParts("jarvis-automation-timer", id, null))
                .putExtra(EXTRA_JOB_ID, id),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        runCatching {
            if (!manager.canScheduleExactAlarms()) {
                manager.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, atMs, pi)
            } else {
                manager.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, atMs, pi)
            }
        }.onFailure { Log.w(TAG, "could not set an automation's timer", it) }
    }

    /** One of this phone's alarms went off. */
    @Synchronized
    fun ring(context: Context, jobId: String, kind: String, due: Double, atMs: Long) {
        if (!enabled(context)) return
        val told = shown(context)
        val left = entries(context).filterNot { it.jobId == jobId && it.due == due }
        times(context).edit { putString(ENTRIES, PhoneRing.encodeEntries(left)) }
        // The next ones beyond the hundred that were set.
        left.take(PhoneRing.MAX_ARMED).forEach { arm(context, it) }
        if (PhoneRing.told(told, jobId, due, null)) return
        times(context).edit { putString(SHOWN, PhoneRing.encodeShown(PhoneRing.remember(told, jobId, due))) }
        val late = System.currentTimeMillis() - atMs > PhoneRing.LATE_MS
        if (!unlocked(context)) {
            postBeforeUnlock(context, jobId, kind, late)
            return
        }
        runCatching { JarvisRuntime.initialize(context) }
        val words = wordMap(context)[jobId]
        val private = com.jarvis.client.data.SecurityRules.notificationsLocked(
            JarvisRuntime.settings.security.value,
            com.jarvis.client.platform.DeviceSecure.isSecure(context),
        )
        val text = PhoneRing.body(words, kind, private)
        val clock = java.text.SimpleDateFormat("HH:mm", java.util.Locale.US).format(java.util.Date(atMs))
        ScheduleNotifier.post(
            context, jobId, kind, Schedule.title(kind),
            if (late) Schedule.missedWords(clock, text) else text,
            words?.lockScreen?.takeIf { it.isNotEmpty() } ?: Schedule.lockScreen(kind),
            ring = Schedule.rings(kind, urgent = false),
            quiet = late,
            scheduleKind = kind,
            // "Turn off" changes the PC, so it is only offered while it is there.
            repeats = words?.repeats == true && JarvisRuntime.linkLive(),
        )
    }

    /**
     * A ring between a restart and the first unlock: the kind only, and a Stop
     * that needs nothing from the rest of the app.
     */
    private fun postBeforeUnlock(context: Context, jobId: String, kind: String, late: Boolean) {
        val rings = !late && Schedule.rings(kind, urgent = false)
        val stop = PendingIntent.getBroadcast(
            context,
            0,
            Intent(context, PhoneAlarmReceiver::class.java)
                .setAction(ACTION_STOP)
                .setData(Uri.fromParts("jarvis-ring", jobId, null))
                .putExtra(EXTRA_JOB_ID, jobId),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        val channel = if (rings) ScheduleNotifier.ALARM_CHANNEL_ID else ScheduleNotifier.SCHEDULE_CHANNEL_ID
        val n = NotificationCompat.Builder(context, channel)
            // Stays on this phone: the watch setting cannot be read yet.
            .setLocalOnly(true)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(Schedule.title(kind))
            .setContentText(Schedule.lockScreen(kind))
            .setCategory(NotificationCompat.CATEGORY_ALARM)
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setSilent(late)
            .setAutoCancel(true)
            .setTimeoutAfter(if (rings) LOCKED_RING_MS else 0L)
            .addExtras(
                android.os.Bundle().apply {
                    putString(ScheduleNotifier.EXTRA_JOB_ID, jobId)
                    putString(ScheduleNotifier.EXTRA_SCHEDULE_KIND, kind)
                },
            )
            .addAction(0, ScheduleNotifier.STOP, stop)
            .build()
        if (rings) n.flags = n.flags or android.app.Notification.FLAG_INSISTENT
        if (ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) !=
            PackageManager.PERMISSION_GRANTED
        ) return
        runCatching { NotificationManagerCompat.from(context).notify(jobId, ScheduleNotifier.NOTIFICATION_ID, n) }
            .onFailure { Log.w(TAG, "could not post a $kind before the first unlock", it) }
    }

    /**
     * The PC says a job went off. Decides what the phone should do with that,
     * and writes the time down so this phone's own alarm stays quiet.
     */
    @Synchronized
    fun pcFired(
        context: Context,
        jobId: String,
        kind: String,
        firedDue: Double?,
        firedAt: Double?,
        late: Boolean,
    ): PhoneRing.PcNotice {
        if (kind !in PhoneRing.KINDS || !enabled(context)) return PhoneRing.PcNotice.POST
        val told = shown(context)
        val already = PhoneRing.told(told, jobId, firedDue, firedAt)
        val showing = ScheduleNotifier.posted(context).any { it.first == jobId }
        val due = firedDue ?: firedAt
        if (!already && due != null) {
            val left = entries(context)
            val same = left.filter { PhoneRing.told(listOf(PhoneRing.Shown(jobId, it.due)), it.jobId, firedDue, firedAt) }
            same.forEach { cancel(context, it) }
            times(context).edit {
                putString(SHOWN, PhoneRing.encodeShown(PhoneRing.remember(told, jobId, due)))
                putString(ENTRIES, PhoneRing.encodeEntries(left - same.toSet()))
            }
        }
        return PhoneRing.pcNotice(already, showing, late, Schedule.rings(kind, urgent = false))
    }

    /**
     * Snooze while the PC is out of reach: ten more minutes on this phone only.
     * @return false when there is no copy of this job to snooze.
     */
    @Synchronized
    fun snoozeHere(context: Context, jobId: String): Boolean {
        if (!enabled(context)) return false
        val words = wordMap(context)[jobId] ?: return false
        val at = System.currentTimeMillis() + Schedule.SNOOZE_SECONDS * 1000L
        val due = (at - times(context).getLong(OFFSET, 0L)) / 1000.0
        val entry = PhoneRing.Entry(jobId, words.kind, due, at, here = true)
        val next = (entries(context).filterNot { it.here && it.jobId == jobId } + entry).sortedBy { it.atMs }
        times(context).edit { putString(ENTRIES, PhoneRing.encodeEntries(next)) }
        arm(context, entry)
        return true
    }
}
