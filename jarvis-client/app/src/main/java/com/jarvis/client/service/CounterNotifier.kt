package com.jarvis.client.service

import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import androidx.core.app.NotificationCompat
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.MainActivity
import com.jarvis.client.R
import com.jarvis.client.net.DayCounters

/**
 * A day counter's milestone, shown as one quiet notification (2026-12-12;
 * [DayCounters], `jarvis_day_counters.py`). The PC decided the day and the time
 * (after 10:00, outside its quiet hours); this only draws it. Tagged with the
 * counter's id, so a replayed event replaces its own notice. No buttons: a
 * milestone asks for nothing. While the phone hides private things on its lock
 * screen, the counter's name stays off it.
 */
object CounterNotifier {
    const val CHANNEL_ID = "jarvis_counters"

    fun post(context: Context, m: DayCounters.Milestone, locked: Boolean) {
        runCatching {
            val (title, body) = DayCounters.notification(m, locked)
            val manager = context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
            val public = NotificationCompat.Builder(context, CHANNEL_ID)
                .setSmallIcon(R.drawable.ic_notification)
                .setContentTitle(title)
                .setContentText(DayCounters.LOCK_SCREEN)
                .setLocalOnly(!JarvisRuntime.watchNotificationsAllowed())
                .build()
            val notice = NotificationCompat.Builder(context, CHANNEL_ID)
                .setSmallIcon(R.drawable.ic_notification)
                .setContentTitle(title)
                .setContentText(body)
                .setPriority(NotificationCompat.PRIORITY_LOW)
                .setCategory(NotificationCompat.CATEGORY_REMINDER)
                .setAutoCancel(true)
                .setVisibility(NotificationCompat.VISIBILITY_PRIVATE)
                .setPublicVersion(public)
                .setContentIntent(open(context))
                .setLocalOnly(!JarvisRuntime.watchNotificationsAllowed())
                .build()
            manager.notify("counter:${m.id}", NotificationIds.COUNTER, notice)
        }
    }

    private fun open(context: Context): PendingIntent =
        PendingIntent.getActivity(
            context,
            NotificationIds.COUNTER,
            Intent(context, MainActivity::class.java)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
}
