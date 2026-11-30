package com.jarvis.client.service

import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.Context
import androidx.core.app.NotificationCompat
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import com.jarvis.client.JarvisRuntime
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
 * sentence the screen shows about that. `AlarmManager.setExact` and
 * `setAlarmClock` are deliberately absent from this app - the screen's own
 * tests pin that - because an exact alarm here would be a promise this nudge
 * cannot keep and a permission the owner never asked for.
 *
 * It reads the CACHED copy (the same document the screen shows), so the worker
 * needs no network, no token and no live PC; a nudge is skipped when the cache
 * is older than [MAX_CACHE_AGE_MS] (a day) rather than nagging from stale data.
 */
object UpcomingNudge {
    const val CHANNEL = "upcoming-nudge"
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
        val due = doc.all.filter { row ->
            !row.overdue && dueMillis(row.dueIso)?.let {
                it > 0L && it <= System.currentTimeMillis() + UpcomingNudge.LEAD_MS
            } == true
        }
        if (due.isEmpty()) return Result.success()
        post(applicationContext, due)
        return Result.success()
    }

    /** "YYYY-MM-DDTHH:MM:SS" in the PC's own local time, as the read sent it. */
    private fun dueMillis(iso: String): Long? = try {
        val t = iso.replace('T', ' ').take(19)
        val fmt = java.text.SimpleDateFormat("yyyy-MM-dd HH:mm:ss", java.util.Locale.US)
        fmt.parse(t)?.time
    } catch (e: Exception) {
        null
    }

    private fun post(context: Context, rows: List<Upcoming.Row>) {
        try {
            val manager = context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
            manager.createNotificationChannel(
                NotificationChannel(
                    UpcomingNudge.CHANNEL,
                    "Coming up soon",
                    NotificationManager.IMPORTANCE_DEFAULT,
                )
            )
            val first = rows.first()
            val title = if (rows.size == 1) "Coming up soon" else "${rows.size} things coming up"
            val body = first.text.ifBlank { first.kind }
            val notification = NotificationCompat.Builder(context, UpcomingNudge.CHANNEL)
                .setSmallIcon(android.R.drawable.ic_popup_reminder)
                .setContentTitle(title)
                .setContentText(body)
                .setOnlyAlertOnce(true)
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
