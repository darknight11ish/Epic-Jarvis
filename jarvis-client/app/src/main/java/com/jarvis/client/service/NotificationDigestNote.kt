package com.jarvis.client.service

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import androidx.core.app.NotificationCompat
import androidx.core.content.edit
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import com.jarvis.client.MainActivity
import com.jarvis.client.R
import com.jarvis.client.data.CapturedNotifications
import com.jarvis.client.data.NotificationDigest
import java.time.ZoneId
import java.util.concurrent.TimeUnit

/**
 * The daily notification digest's own switch and time, kept on this phone
 * only (2026-12-13). OFF by default, like every new setting: the owner turns
 * it on in Settings, Phone notifications, or by saying "turn on the daily
 * digest" in chat. Nothing about it reaches the PC.
 */
class NotificationDigestSettings(context: Context) {
    private val prefs = context.applicationContext
        .getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    val dailyOn: Boolean get() = prefs.getBoolean(KEY_ON, false)
    val time: NotificationDigest.Time
        get() = NotificationDigest.Time.fromWire(prefs.getString(KEY_TIME, null))

    fun setDailyOn(on: Boolean) = prefs.edit { putBoolean(KEY_ON, on) }
    fun setTime(time: NotificationDigest.Time) = prefs.edit { putString(KEY_TIME, time.wire) }

    companion object {
        const val PREFS = "jarvis_notification_digest"
        const val KEY_ON = "daily_on"
        const val KEY_TIME = "daily_time"
    }
}

/**
 * The once-a-day note. A periodic WorkManager job (no exact alarm, the same
 * reason as [UpcomingNudge]), so it may arrive a few minutes after the hour.
 */
object NotificationDigestNote {
    const val CHANNEL = "notification-digest"
    const val WORK_NAME = "jarvis-notification-digest"

    /**
     * Make the schedule match the switch: on, one daily job starting at the
     * next chosen hour (REPLACE, so a new time takes effect at once); off, the
     * job is cancelled. Called after every change and when Settings opens.
     */
    fun apply(context: Context) {
        val settings = NotificationDigestSettings(context)
        try {
            val work = WorkManager.getInstance(context.applicationContext)
            if (!settings.dailyOn) {
                work.cancelUniqueWork(WORK_NAME)
                return
            }
            val delay = NotificationDigest.delayUntil(
                settings.time, System.currentTimeMillis(), ZoneId.systemDefault(),
            )
            val request = PeriodicWorkRequestBuilder<NotificationDigestWorker>(1, TimeUnit.DAYS)
                .setInitialDelay(delay, TimeUnit.MILLISECONDS)
                .build()
            work.enqueueUniquePeriodicWork(WORK_NAME, ExistingPeriodicWorkPolicy.REPLACE, request)
        } catch (e: Exception) {
            // Without WorkManager the digest still answers in chat; only the note is gone.
        }
    }

    /**
     * [com.jarvis.client.data.ClientSettings]'s own file and key for its cached
     * copy of the PC's "read phone notifications" switch. Its names are private
     * there, so they are repeated here and `NotificationDigestTest` pins that
     * they still match.
     */
    const val CLIENT_PREFS = "jarvis_client"
    const val KEY_PHONE_NOTIFICATIONS = "phone_notifications"

    /**
     * True when the PC's "read phone notifications" switch was last heard as
     * on. Read from the file rather than [com.jarvis.client.JarvisRuntime],
     * because a background job may run before the app has started.
     */
    fun readingOn(context: Context): Boolean =
        context.applicationContext
            .getSharedPreferences(CLIENT_PREFS, Context.MODE_PRIVATE)
            .getBoolean(KEY_PHONE_NOTIFICATIONS, false)
}

/** Counts the last day's kept notifications and posts one quiet note, or nothing. */
class NotificationDigestWorker(
    context: Context,
    params: WorkerParameters,
) : CoroutineWorker(context, params) {

    override suspend fun doWork(): Result {
        val app = applicationContext
        if (!NotificationDigestSettings(app).dailyOn) return Result.success()
        // Reading off means nothing is kept, so there is nothing to count.
        if (!NotificationDigestNote.readingOn(app)) return Result.success()
        val groups = NotificationDigest.group(
            CapturedNotifications(app).recent(), System.currentTimeMillis(),
        )
        // Nothing came in: no note at all, rather than a note that says so.
        if (groups.isEmpty()) return Result.success()
        post(app, groups)
        return Result.success()
    }

    private fun post(context: Context, groups: List<NotificationDigest.AppCount>) {
        try {
            val manager = context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
            manager.createNotificationChannel(
                NotificationChannel(
                    NotificationDigestNote.CHANNEL,
                    context.getString(R.string.channel_digest_name),
                    NotificationManager.IMPORTANCE_LOW,
                ).apply { description = context.getString(R.string.channel_digest_desc) }
            )
            val open = PendingIntent.getActivity(
                context,
                NotificationDigestNote.WORK_NAME.hashCode(),
                Intent(context, MainActivity::class.java)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP),
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
            )
            // A locked phone shows the count only, never which apps.
            val locked = NotificationCompat.Builder(context, NotificationDigestNote.CHANNEL)
                .setSmallIcon(R.drawable.ic_notification)
                .setContentTitle("Notification digest")
                .setLocalOnly(true)
                .build()
            val note = NotificationCompat.Builder(context, NotificationDigestNote.CHANNEL)
                .setSmallIcon(R.drawable.ic_notification)
                .setContentTitle(NotificationDigest.noteTitle(groups))
                .setContentText(NotificationDigest.noteBody(groups))
                .setOnlyAlertOnce(true)
                .setAutoCancel(true)
                .setContentIntent(open)
                .setVisibility(NotificationCompat.VISIBILITY_PRIVATE)
                .setPublicVersion(locked)
                // Never mirrored to a watch: it is about other apps' notifications,
                // which stay on this phone (the owner rule).
                .setLocalOnly(true)
                .build()
            manager.notify(NotificationDigestNote.WORK_NAME.hashCode(), note)
        } catch (e: SecurityException) {
            // Android's notification permission is off: nothing to show, nothing kept.
        } catch (e: Exception) {
            // Never crash a background job over a note.
        }
    }
}
