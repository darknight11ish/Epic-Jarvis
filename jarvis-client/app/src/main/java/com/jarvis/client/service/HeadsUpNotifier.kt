package com.jarvis.client.service

import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import androidx.core.app.NotificationCompat
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.MainActivity
import com.jarvis.client.R
import com.jarvis.client.net.HeadsUp

/**
 * One "heads up" notification ([HeadsUp]). It has no Approve or Deny button on
 * purpose: tapping it opens Atlas, where each card is still answered by itself.
 */
object HeadsUpNotifier {
    const val CHANNEL_ID = "jarvis_heads_up"

    fun post(context: Context, told: HeadsUp.Told, locked: Boolean) {
        runCatching {
            val manager = context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
            val id = if (told.offPlan) NotificationIds.HEADS_UP_OFF_PLAN else NotificationIds.HEADS_UP
            val body = if (locked) HeadsUp.LOCK_SCREEN else told.line
            val public = NotificationCompat.Builder(context, CHANNEL_ID)
                .setSmallIcon(R.drawable.ic_notification)
                .setContentTitle(told.title)
                .setContentText(HeadsUp.LOCK_SCREEN)
                .setLocalOnly(!JarvisRuntime.watchNotificationsAllowed())
                .build()
            val open = PendingIntent.getActivity(
                context,
                id,
                Intent(context, MainActivity::class.java)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP),
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
            )
            val notice = NotificationCompat.Builder(context, CHANNEL_ID)
                .setSmallIcon(R.drawable.ic_notification)
                .setContentTitle(told.title)
                .setContentText(body)
                .setStyle(NotificationCompat.BigTextStyle().bigText(body))
                .setPriority(NotificationCompat.PRIORITY_DEFAULT)
                .setCategory(NotificationCompat.CATEGORY_STATUS)
                .setAutoCancel(true)
                .setVisibility(NotificationCompat.VISIBILITY_PRIVATE)
                .setPublicVersion(public)
                .setContentIntent(open)
                .setLocalOnly(!JarvisRuntime.watchNotificationsAllowed())
                .build()
            manager.notify(id, notice)
        }
    }
}
