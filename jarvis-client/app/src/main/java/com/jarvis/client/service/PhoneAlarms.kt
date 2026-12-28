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

    /*
     * The phone's OWN reminders (offline/MyDay.kt, 2026-12-27) are kept apart
     * from the copies of the PC's, under their own keys: a PC sync, the "ring
     * even when my PC is off" switch and unpairing never touch them.
     */
    private const val OWN_ENTRIES = "own_entries"
    private const val OWN_ZONE = "own_zone"
    private const val OWN_RUNG = "own_rung"
    private const val OWN_WORDS = "own_words"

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
        // The PC's words only: the phone's own reminders keep theirs.
        words(context)?.edit { remove(WORDS) }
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

    private fun ownEntries(context: Context) = PhoneRing.decodeEntries(times(context).getString(OWN_ENTRIES, null))
    private fun ownWords(context: Context) = PhoneRing.decodeWords(words(context)?.getString(OWN_WORDS, null))

    /**
     * Sets the alarms for the phone's own reminders, replacing what was set
     * for them before. [known] is every id still in "My day": for those, a
     * snooze is kept, and so is a time that has come but not yet been shown
     * (the app starts, and runs this, BEFORE the alarm that woke it is handled,
     * and before [rearm] after a restart) - with its words.
     */
    @Synchronized
    fun syncOwn(context: Context, rings: List<com.jarvis.client.offline.MyDay.Ring>, known: Set<String>) {
        if (!unlocked(context)) return
        val now = System.currentTimeMillis()
        val zone = java.time.ZoneId.systemDefault()
        val before = ownEntries(context)
        // Alarms are moments, reminders are clock readings. After a time zone
        // change, one whose clock time has already gone by here rings now (as
        // missed) instead of being dropped; the rest are set again below.
        val was = times(context).getString(OWN_ZONE, null)
            ?.let { runCatching { java.time.ZoneId.of(it) }.getOrNull() }
        val gone = if (was == null || was == zone) {
            emptyList()
        } else {
            before.filter { !it.here && it.atMs > now && it.jobId in known }
                .map {
                    val ms = com.jarvis.client.offline.MyDay.sameClock(it.atMs, was, zone)
                    PhoneRing.Entry(it.jobId, it.kind, ms / 1000.0, ms)
                }
                .filter { it.atMs <= now && it.atMs > now - 24L * 60L * 60L * 1000L }
        }
        val rung = rung(context)
        val kept = before.filter {
            com.jarvis.client.offline.MyDay.stillPending(it.jobId, it.atMs, it.here, known, now)
        }
        val plan = (
            rings.flatMap { ring ->
                ring.times.map { at ->
                    val ms = com.jarvis.client.offline.MyDay.toEpochMillis(at, zone)
                    PhoneRing.Entry(ring.id, "reminder", ms / 1000.0, ms)
                }
            }.filter {
                // Not a second time for the same clock time, after flying west.
                it.atMs > now && rungKey(it.jobId, it.atMs, zone) !in rung
            } + kept.filter { it.atMs > now }
            ).distinctBy { it.jobId to it.atMs }.sortedBy { it.atMs }.take(PhoneRing.MAX_ARMED)
        before.filter { it.atMs > now && it !in plan }.forEach { cancel(context, it) }
        (gone + plan).forEach { arm(context, it) }
        val said = ownWords(context).filterKeys { it in known } +
            rings.associate { it.id to PhoneRing.Words(kind = "reminder", text = it.text) }
        words(context)?.edit { putString(OWN_WORDS, PhoneRing.encodeWords(said)) }
        val stored = kept.filter { it.atMs <= now } + gone + plan
        times(context).edit {
            putString(OWN_ENTRIES, PhoneRing.encodeEntries(stored))
            putString(OWN_ZONE, zone.id)
        }
    }

    private fun rungKey(jobId: String, atMs: Long, zone: java.time.ZoneId) =
        "$jobId@${com.jarvis.client.offline.MyDay.localAt(atMs, zone)}"

    /** The job and clock time of the own reminders that have rung, newest last. */
    private fun rung(context: Context): List<String> =
        times(context).getString(OWN_RUNG, null)?.lines()?.filter { it.isNotEmpty() }.orEmpty()

    /** After a restart or an app update Android has forgotten the alarms. */
    @Synchronized
    fun rearm(context: Context) {
        val now = System.currentTimeMillis()
        ownEntries(context).filter { it.atMs > now - 24L * 60L * 60L * 1000L }.forEach { arm(context, it) }
        if (!enabled(context)) return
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
        if (jobId.startsWith(com.jarvis.client.offline.MyDay.ID_PREFIX)) {
            ringOwn(context, jobId, due, atMs)
            return
        }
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

    /** One of the phone's own reminders, or its morning briefing, is due. */
    private fun ringOwn(context: Context, jobId: String, due: Double, atMs: Long) {
        val left = ownEntries(context).filterNot { it.jobId == jobId && it.due == due }
        val told = (rung(context) + rungKey(jobId, atMs, java.time.ZoneId.systemDefault())).takeLast(100)
        times(context).edit {
            putString(OWN_ENTRIES, PhoneRing.encodeEntries(left))
            putString(OWN_RUNG, told.joinToString("\n"))
        }
        val late = System.currentTimeMillis() - atMs > PhoneRing.LATE_MS
        if (!unlocked(context)) {
            postBeforeUnlock(context, jobId, "reminder", late)
            return
        }
        runCatching { JarvisRuntime.initialize(context) }
        val private = com.jarvis.client.data.SecurityRules.notificationsLocked(
            JarvisRuntime.settings.security.value,
            com.jarvis.client.platform.DeviceSecure.isSecure(context),
        )
        val briefing = jobId == com.jarvis.client.offline.MyDay.BRIEFING_ID
        val words = ownWords(context)[jobId]
        var text = PhoneRing.body(words, "reminder", private)
        if (briefing && !private) {
            text = com.jarvis.client.offline.MyDay.briefing(
                com.jarvis.client.offline.MyDayAndroid.book(context).data(),
                java.time.LocalDate.now(),
            )
        }
        val clock = java.text.SimpleDateFormat("HH:mm", java.util.Locale.US).format(java.util.Date(atMs))
        ScheduleNotifier.post(
            context, jobId, "reminder",
            if (briefing) "Morning briefing" else Schedule.title("reminder"),
            if (late) Schedule.missedWords(clock, text) else text,
            Schedule.lockScreen("reminder"),
            quiet = late,
            scheduleKind = "reminder",
        )
        // Sets the next times of anything that repeats.
        com.jarvis.client.offline.MyDayAndroid.resync(context)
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
        if (jobId.startsWith(com.jarvis.client.offline.MyDay.ID_PREFIX)) {
            val at = System.currentTimeMillis() + Schedule.SNOOZE_SECONDS * 1000L
            val entry = PhoneRing.Entry(jobId, "reminder", at / 1000.0, at, here = true)
            val next = (ownEntries(context).filterNot { it.here && it.jobId == jobId } + entry).sortedBy { it.atMs }
            times(context).edit { putString(OWN_ENTRIES, PhoneRing.encodeEntries(next)) }
            arm(context, entry)
            return true
        }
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
