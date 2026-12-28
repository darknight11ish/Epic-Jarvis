package com.jarvis.client.service

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import androidx.core.app.NotificationCompat
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.MainActivity
import com.jarvis.client.R
import com.jarvis.client.data.UpcomingCache
import com.jarvis.client.net.Upcoming
import java.util.concurrent.TimeUnit

/**
 * The phone's own quiet nudge about what is coming (2026-11-30, PR-S2).
 *
 * WHY IT IS WORKMANAGER AND NOT AN ALARM. Android asks for a separate, scary
 * permission for "exact" alarms, and an exact alarm is for something that must
 * ring at a second (the Clock app). This is a quiet reminder about a list, so
 * it is a PERIODIC WorkManager job: Android batches it with the phone's other
 * work and may run it a minute or two late. [Upcoming.NUDGE_LEEWAY] is the
 * sentence the screen shows about that. The exact alarms the app does set
 * ([PhoneAlarms], 2026-12-24) are for the moment something is due, not for
 * this early heads-up, and `UpcomingTest` holds every other file to none.
 *
 * It reads the CACHED copy (the same document the screen shows), so the worker
 * needs no network, no token and no live PC; a nudge is skipped when the cache
 * is older than [MAX_CACHE_AGE_MS] (a day) rather than nagging from stale data.
 */
object UpcomingNudge {
    /**
     * LOW, so the nudge really is quiet (2026-12-12). It replaced
     * [OLD_CHANNEL], which was made at DEFAULT and so made a sound; Android
     * never lets an app lower a channel it already made, so the old one is
     * deleted and this one is new.
     */
    const val CHANNEL = "upcoming-nudge-quiet"
    const val OLD_CHANNEL = "upcoming-nudge"
    const val WORK_NAME = "jarvis-upcoming-nudge"

    /** Do not nudge from a cache older than a day: it is not "coming up". */
    const val MAX_CACHE_AGE_MS = 24L * 60L * 60L * 1000L

    /** How soon before a job it nudges (a periodic job cannot be precise). */
    const val LEAD_MS = 15L * 60L * 1000L

    /**
     * Make sure the ONE periodic nudge exists. KEEP, so every visit to the
     * screen does not restart the schedule; a re-install or a cleared data
     * directory simply re-creates it.
     */
    fun ensure(context: Context) {
        try {
            val request = PeriodicWorkRequestBuilder<UpcomingNudgeWorker>(15, TimeUnit.MINUTES)
                .setConstraints(
                    Constraints.Builder()
                        .setRequiredNetworkType(NetworkType.NOT_REQUIRED)
                        .build()
                )
                .build()
            WorkManager.getInstance(context.applicationContext)
                .enqueueUniquePeriodicWork(
                    WORK_NAME,
                    ExistingPeriodicWorkPolicy.KEEP,
                    request,
                )
        } catch (e: Exception) {
            // Without WorkManager the list still works; only the nudge is gone.
        }
    }
}

/** Reads the cached list and says, quietly, what is nearly due. */
class UpcomingNudgeWorker(
    context: Context,
    params: WorkerParameters,
) : CoroutineWorker(context, params) {

    override suspend fun doWork(): Result {
        val cached = UpcomingCache.load(applicationContext) ?: return Result.success()
        val (savedAt, doc) = cached
        if (System.currentTimeMillis() - savedAt > UpcomingNudge.MAX_CACHE_AGE_MS) {
            return Result.success()
        }
        val due = Upcoming.nudgeRows(
            doc,
            System.currentTimeMillis(),
            UpcomingNudge.LEAD_MS,
            UpcomingCache.nudged(applicationContext),
        )
        if (due.isEmpty()) return Result.success()
        post(applicationContext, due)
        UpcomingCache.rememberNudged(applicationContext, doc, due.map(Upcoming::nudgeKey))
        return Result.success()
    }

    private fun post(context: Context, rows: List<Upcoming.Row>) {
        try {
            val manager = context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
            manager.deleteNotificationChannel(UpcomingNudge.OLD_CHANNEL)
            manager.createNotificationChannel(
                NotificationChannel(
                    UpcomingNudge.CHANNEL,
                    context.getString(R.string.channel_upcoming_name),
                    NotificationManager.IMPORTANCE_LOW,
                ).apply {
                    description = context.getString(R.string.channel_upcoming_desc)
                }
            )
            val first = rows.first()
            val title = if (rows.size == 1) "Coming up soon" else "${rows.size} things coming up"
            val body = first.text.ifBlank { first.kind }
            // A tap opens Atlas (the list is one screen away), the same plain
            // tap-through a reminder has. Nothing here acts on anything.
            val open = PendingIntent.getActivity(
                context,
                UpcomingNudge.WORK_NAME.hashCode(),
                Intent(context, MainActivity::class.java)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP),
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
            )
            // A locked phone shows the count only, never the item's words.
            val locked = NotificationCompat.Builder(context, UpcomingNudge.CHANNEL)
                .setSmallIcon(R.drawable.ic_notification)
                .setContentTitle(title)
                .setLocalOnly(!JarvisRuntime.watchNotificationsAllowed())
                .build()
            val notification = NotificationCompat.Builder(context, UpcomingNudge.CHANNEL)
                .setSmallIcon(R.drawable.ic_notification)
                .setContentTitle(title)
                .setContentText(body)
                .setOnlyAlertOnce(true)
                // Gone once the last item it names is due, so it does not sit
                // beside that item's own notification.
                .setTimeoutAfter(
                    (rows.mapNotNull(Upcoming::dueMillis).maxOrNull() ?: 0L)
                        .minus(System.currentTimeMillis())
                        .coerceAtLeast(60_000L),
                )
                .setAutoCancel(true)
                .setContentIntent(open)
                .setVisibility(NotificationCompat.VISIBILITY_PRIVATE)
                .setPublicVersion(locked)
                // Phone quiet hours (PhoneQuiet): still shown, never a sound.
                .setSilent(JarvisRuntime.phoneQuietNow())
                // Every notification stays on this phone unless the owner
                // turned on watch sharing (the same one source of truth as
                // every other builder in the app).
                .setLocalOnly(!JarvisRuntime.watchNotificationsAllowed())
                .build()
            manager.notify(UpcomingNudge.WORK_NAME.hashCode(), notification)
        } catch (e: Exception) {
            // A nudge that cannot be posted must not fail the list.
        }
    }
}
