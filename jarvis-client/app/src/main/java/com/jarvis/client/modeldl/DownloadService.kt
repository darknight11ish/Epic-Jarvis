package com.jarvis.client.modeldl

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import android.os.PowerManager
import android.util.Log
import com.jarvis.client.InternalLaunch
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.MainActivity
import com.jarvis.client.R
import com.jarvis.client.service.LiveChip
import com.jarvis.client.service.NotificationIds
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * Keeps a download the owner started going with the app out of sight, and
 * shows its progress in one notification (2026-12-31, "Download status").
 *
 * It downloads nothing itself: [ModelDownloadAndroid] and [SpeechModelDownload]
 * do, in this same process. This service only stops Android freezing that
 * process while one runs (a foreground service of type dataSync, plus a wake
 * lock so the screen going off does not pause it), and ends when both are done.
 *
 * If Android stops the app anyway (force stop, restart, very low memory), the
 * download is lost: nothing restarts it, and the owner taps Download again.
 */
class DownloadService : Service() {

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private var watching: Job? = null
    private var wake: PowerManager.WakeLock? = null
    private var lastStartId = 0

    /** What was downloading while this service watched, so only its end is announced. */
    private var sawModel = false
    private var sawSpeech = false

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        lastStartId = startId
        val manager = getSystemService(NotificationManager::class.java)
        manager.createNotificationChannel(
            NotificationChannel(CHANNEL_ID, CHANNEL_NAME, NotificationManager.IMPORTANCE_LOW),
        )
        manager.cancel(NotificationIds.PHONE_DOWNLOAD_ENDED)
        val first = active()
        try {
            startForeground(
                NotificationIds.PHONE_DOWNLOAD,
                notification(first ?: DownloadNow.Nothing),
                ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC,
            )
        } catch (e: Throwable) {
            Log.w(TAG, "could not run in the foreground: ${e.javaClass.simpleName}")
            stopSelf()
            return START_NOT_STICKY
        }
        if (wake == null) {
            wake = getSystemService(PowerManager::class.java)
                ?.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "Atlas:download")
                ?.apply { setReferenceCounted(false); acquire(WAKE_LIMIT_MS) }
        }
        if (watching?.isActive != true) {
            watching = scope.launch {
                var shown: String? = null
                while (true) {
                    val now = active() ?: break
                    if (ModelDownloadAndroid.now() is DownloadNow.Running) sawModel = true
                    if (SpeechModelDownload.now() is DownloadNow.Running) sawSpeech = true
                    val plan = plan(now, locked(), System.nanoTime() / 1_000_000)
                    // Posted only when it reads differently, so it is not redrawn for nothing.
                    if (plan.toString() != shown) {
                        shown = plan.toString()
                        runCatching { manager.notify(NotificationIds.PHONE_DOWNLOAD, build(plan)) }
                    }
                    delay(1_000)
                }
                ended(manager)
                sawModel = false
                sawSpeech = false
                stopForeground(STOP_FOREGROUND_REMOVE)
                // Not a newer start that is still on its way in.
                stopSelf(lastStartId)
            }
        }
        return START_NOT_STICKY
    }

    /** Android 15 and later limits a dataSync service to six hours a day. */
    override fun onTimeout(startId: Int, fgsType: Int) {
        stopSelf()
    }

    override fun onDestroy() {
        scope.cancel()
        wake?.let { if (it.isHeld) it.release() }
        wake = null
        super.onDestroy()
    }

    private fun active(): DownloadNow? = listOf(ModelDownloadAndroid.now(), SpeechModelDownload.now())
        .firstOrNull { it is DownloadNow.Running || it is DownloadNow.Checking }

    private fun locked(): Boolean = JarvisRuntime.notificationsLockedNow()

    private fun notification(now: DownloadNow): Notification =
        build(plan(now, locked(), System.nanoTime() / 1_000_000))

    /** One line when it ends; nothing after the owner's own Cancel. */
    private fun ended(manager: NotificationManager) {
        val words = listOfNotNull(
            ModelDownloadAndroid.now().takeIf { sawModel },
            SpeechModelDownload.now().takeIf { sawSpeech },
        )
            .filterIsInstance<DownloadNow.Ended>().map { it.words }
            .firstOrNull() ?: return
        if (words == ModelDownloadWords.CANCELLED) return
        val shown = if (locked()) ENDED_PRIVATE else words
        runCatching {
            manager.notify(
                NotificationIds.PHONE_DOWNLOAD_ENDED,
                base(ENDED_PRIVATE).setContentText(shown)
                    .setStyle(Notification.BigTextStyle().bigText(shown))
                    .setAutoCancel(true)
                    .build(),
            )
        }
    }

    private fun base(title: String): Notification.Builder = Notification.Builder(this, CHANNEL_ID)
        .setSmallIcon(R.drawable.ic_notification)
        .setContentTitle(title)
        .setLocalOnly(true)
        .setOnlyAlertOnce(true)
        .setVisibility(Notification.VISIBILITY_PRIVATE)
        .setPublicVersion(
            Notification.Builder(this, CHANNEL_ID)
                .setSmallIcon(R.drawable.ic_notification)
                .setContentTitle(title)
                .build(),
        )
        .setContentIntent(
            PendingIntent.getActivity(
                this,
                NotificationIds.PHONE_DOWNLOAD,
                InternalLaunch.stamp(this, Intent(this, MainActivity::class.java))
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP),
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
            ),
        )

    private fun build(plan: Plan): Notification {
        val builder = base(plan.title).setOngoing(true).setContentText(plan.text)
        val percent = plan.percent
        if (Build.VERSION.SDK_INT >= 36) {
            val style = Notification.ProgressStyle()
                .addProgressSegment(Notification.ProgressStyle.Segment(100))
            if (percent == null) style.setProgressIndeterminate(true) else style.setProgress(percent)
            builder.setStyle(style)
        } else {
            builder.setProgress(100, percent ?: 0, percent == null)
        }
        val plain = builder.build()
        // The status-bar chip (Android 16+), never on a redacted phone.
        val chip = plan.chip ?: return plain
        return LiveChip.apply(this, plain, LiveChip.Plan(chip))
    }

    /** What the notification says. Pure, so the privacy rule is testable. */
    data class Plan(val title: String, val text: String, val percent: Int?, val chip: String?)

    companion object {
        private const val TAG = "JarvisDownload"
        private const val CHANNEL_ID = "jarvis_download"
        private const val CHANNEL_NAME = "Downloads on this phone"
        private const val WAKE_LIMIT_MS = 6L * 60 * 60 * 1000
        const val TITLE_PRIVATE = "Atlas is downloading a file"
        const val ENDED_PRIVATE = "Atlas's download has ended"

        /**
         * [locked] is `SecurityRules.notificationsLocked`: then no file name,
         * size or speed, and no chip - only the bar, as for [LiveChip].
         */
        fun plan(now: DownloadNow, locked: Boolean, nowMillis: Long): Plan {
            val running = now as? DownloadNow.Running
            val percent = running?.total?.takeIf { it > 0 }
                ?.let { (running.copied * 100 / it).toInt().coerceIn(0, 100) }
            if (locked) return Plan(TITLE_PRIVATE, "", percent, null)
            return when {
                running != null -> Plan(
                    "Downloading ${running.name}",
                    ModelDownloadWords.progress(running.copied, running.total).removePrefix("Downloading: ") +
                        running.pace?.words(nowMillis)?.let { " $it." }.orEmpty(),
                    percent,
                    percent?.let { "$it%" },
                )
                now is DownloadNow.Checking -> Plan("Checking ${now.name}", "", null, null)
                else -> Plan(TITLE_PRIVATE, "", null, null)
            }
        }

        /**
         * Called as a download starts. If Android will not allow it (the app
         * is already out of sight), the download still runs, just unprotected.
         */
        fun start(context: Context) {
            runCatching { context.startForegroundService(Intent(context, DownloadService::class.java)) }
                .onFailure { Log.w(TAG, "could not start: ${it.javaClass.simpleName}") }
        }
    }
}
