package com.jarvis.client.service

import android.Manifest
import android.app.ActivityManager
import android.app.KeyguardManager
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.provider.Settings
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.R
import com.jarvis.client.data.FloatingAvatarMode
import com.jarvis.client.net.WatchAlong
import kotlinx.coroutines.delay

/**
 * This phone's own steps of a one-sentence "watch this video with me" request
 * (backend jarvis_watch_along.py, 2026-12-25). Only ever run after the owner's
 * yes on the card that listed them.
 *
 * It opens nothing but a YouTube video built from an 11-character id, turns on
 * the same small floating icon Settings does, and never asks for or works
 * around Android's "draw over other apps": without it, it says so.
 */
object WatchSteps {
    private const val CHANNEL_ID = "jarvis_watch_video"
    private const val ICON_WAIT_MS = 300L
    private const val ICON_WAITS = 10

    /** (what became of opening, what became of the icon); null for a step not asked. */
    suspend fun run(context: Context, steps: WatchAlong.Steps): Pair<String?, String?> {
        val icon = if (steps.icon) showIcon(context) else null
        val open = steps.videoId.takeIf { it.isNotEmpty() }?.let { open(context, it) }
        return open to icon
    }

    private suspend fun showIcon(context: Context): String {
        // Saved either way, as "turn on the floating icon" already does: the
        // icon appears once Android's permission is given.
        JarvisRuntime.settings.setFloatingAvatar(FloatingAvatarMode.OVERLAY)
        if (!Settings.canDrawOverlays(context)) return "permission"
        AvatarOverlayService.start(context)
        repeat(ICON_WAITS) {
            if (AvatarOverlayService.running.value) return "shown"
            delay(ICON_WAIT_MS)
        }
        return "failed"
    }

    private fun open(context: Context, videoId: String): String {
        val address = WatchAlong.videoAddress(videoId) ?: return "failed"
        val view = Intent(Intent.ACTION_VIEW, Uri.parse(address)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        val me = ActivityManager.RunningAppProcessInfo().also { ActivityManager.getMyMemoryState(it) }
        val how = WatchAlong.howToOpen(
            locked = context.getSystemService(KeyguardManager::class.java)?.isKeyguardLocked != false,
            inFront = me.importance == ActivityManager.RunningAppProcessInfo.IMPORTANCE_FOREGROUND,
            drawOverApps = Settings.canDrawOverlays(context),
        )
        if (how == "open") {
            return if (runCatching { context.startActivity(view) }.isSuccess) "opened" else "failed"
        }
        val tap = PendingIntent.getActivity(
            context, NotificationIds.WATCH_VIDEO, view,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        return if (notify(context, "Tap to open the video", "You asked to watch it with Atlas.", tap)) {
            "tap"
        } else {
            "failed"
        }
    }

    /** The video ended and its questions are ready. No word from the video is shown. */
    fun sayFinished(context: Context) {
        notify(context, "The video has finished", "Your questions are ready. Say \"quiz me\".", null)
    }

    private fun notify(context: Context, title: String, text: String, tap: PendingIntent?): Boolean {
        if (ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) !=
            PackageManager.PERMISSION_GRANTED
        ) {
            return false
        }
        val manager = ContextCompat.getSystemService(context, NotificationManager::class.java) ?: return false
        return runCatching {
            manager.createNotificationChannel(
                NotificationChannel(CHANNEL_ID, "Watching a video together", NotificationManager.IMPORTANCE_HIGH),
            )
            val builder = NotificationCompat.Builder(context, CHANNEL_ID)
                .setLocalOnly(true)
                .setSmallIcon(R.drawable.ic_notification)
                .setContentTitle(title)
                .setContentText(text)
                .setAutoCancel(true)
                .setSilent(JarvisRuntime.phoneQuietNow())
            if (tap != null) builder.setContentIntent(tap)
            NotificationManagerCompat.from(context).notify(NotificationIds.WATCH_VIDEO, builder.build())
        }.isSuccess
    }
}
