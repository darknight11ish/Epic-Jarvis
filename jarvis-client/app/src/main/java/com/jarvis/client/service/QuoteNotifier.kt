package com.jarvis.client.service

import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.core.app.NotificationCompat
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.MainActivity
import com.jarvis.client.R
import com.jarvis.client.net.Quotes

/**
 * One quote, shown as a notification (2026-12-12; [Quotes], `jarvis_quotes.py`).
 *
 * The PC chose the quote and the time; this only draws it. ONE notice id
 * ([NotificationIds.QUOTE]), so a new quote replaces the last one instead of a
 * pile building up while the phone sat in a pocket. Two buttons:
 *  - Another: asks the PC for the next quote from the same no-repeat list;
 *  - Favorite: marks THIS quote (its id travels with the button).
 * Neither changes anything Atlas can do, so neither raises an approval card -
 * but both still wait for a live link (rule 4) in [EventService].
 *
 * While the phone hides private things on its lock screen, the words are
 * [Quotes.LOCK_SCREEN] only: the owner's list is his own words.
 */
object QuoteNotifier {
    const val CHANNEL_ID = "jarvis_quotes"
    const val EXTRA_QUOTE_ID = "com.jarvis.client.extra.QUOTE_ID"

    fun post(context: Context, sent: Quotes.Sent, locked: Boolean) {
        runCatching {
            val (title, body) = Quotes.notification(sent, locked)
            val manager = context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
            val public = NotificationCompat.Builder(context, CHANNEL_ID)
                .setSmallIcon(R.drawable.ic_notification)
                .setContentTitle(title)
                .setContentText(Quotes.LOCK_SCREEN)
                .setLocalOnly(!JarvisRuntime.watchNotificationsAllowed())
                .build()
            val builder = NotificationCompat.Builder(context, CHANNEL_ID)
                .setSmallIcon(R.drawable.ic_notification)
                .setContentTitle(title)
                .setContentText(body)
                .setStyle(NotificationCompat.BigTextStyle().bigText(body))
                .setPriority(NotificationCompat.PRIORITY_DEFAULT)
                .setCategory(NotificationCompat.CATEGORY_RECOMMENDATION)
                .setAutoCancel(true)
                .setOnlyAlertOnce(false)
                .setVisibility(NotificationCompat.VISIBILITY_PRIVATE)
                .setPublicVersion(public)
                .setContentIntent(open(context))
                .setLocalOnly(!JarvisRuntime.watchNotificationsAllowed())
                .addAction(0, Quotes.ANOTHER, action(context, EventService.ACTION_QUOTE_ANOTHER, sent.id, 1))
            if (!sent.favorite) {
                builder.addAction(0, Quotes.FAVORITE, action(context, EventService.ACTION_QUOTE_FAVORITE, sent.id, 2))
            }
            manager.notify(NotificationIds.QUOTE, builder.build())
        }
    }

    fun cancel(context: Context) {
        runCatching {
            (context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager)
                .cancel(NotificationIds.QUOTE)
        }
    }

    private fun action(context: Context, act: String, id: String, code: Int): PendingIntent =
        PendingIntent.getService(
            context,
            code,
            Intent(context, EventService::class.java)
                .setAction(act)
                .setData(Uri.fromParts("jarvis-quote", id, null))
                .putExtra(EXTRA_QUOTE_ID, id),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )

    private fun open(context: Context): PendingIntent =
        PendingIntent.getActivity(
            context,
            NotificationIds.QUOTE,
            Intent(context, MainActivity::class.java)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
}
