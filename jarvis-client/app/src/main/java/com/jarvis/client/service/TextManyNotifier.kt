package com.jarvis.client.service

import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.R
import com.jarvis.client.TextManyActivity
import com.jarvis.client.net.TextMany

/** "A list of people to text is ready." Generic words: no name, number or message. */
object TextManyNotifier {
    private const val ID = 7412

    fun post(context: Context) {
        val open = PendingIntent.getActivity(
            context,
            ID,
            Intent(context, TextManyActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        val notice = NotificationCompat.Builder(context, ApprovalNotifier.CHANNEL_ID)
            .setLocalOnly(!JarvisRuntime.watchNotificationsAllowed())
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(TextMany.NOTICE_TITLE)
            .setContentText(TextMany.NOTICE_BODY)
            .setContentIntent(open)
            .setAutoCancel(true)
            .build()
        // Without the notification permission this throws or does nothing; the
        // PC has already said to open the phone.
        runCatching { NotificationManagerCompat.from(context).notify(ID, notice) }
    }
}
