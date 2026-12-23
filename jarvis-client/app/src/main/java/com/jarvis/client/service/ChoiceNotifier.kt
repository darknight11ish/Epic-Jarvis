package com.jarvis.client.service

import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import androidx.core.app.NotificationCompat
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.MainActivity
import com.jarvis.client.R
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull

/**
 * "Atlas has a question for you" (the owner, 2026-12-22: "give me a
 * notification when you have multiple choice"; the PC's `choice` event,
 * backend/jarvis_face_extras.py `choice_waiting`).
 *
 * The event says only THAT something waits and how many options it has, so
 * that is all a notification can say - never the question. One notice, on its
 * own channel; it goes away when the question has
 * been answered on any device. It is a question, not an approval: nothing can
 * be answered from the notification, a tap opens the app. The switch is the
 * PC's ("Tell me when a choice is waiting").
 */
object ChoiceNotifier {
    const val EVENT = "choice"
    const val CHANNEL_ID = "jarvis_choices"
    const val TITLE = "Atlas has a question for you"

    /** How many options wait (0: it was answered), or null when unreadable. */
    fun waiting(data: JsonElement?): Int? {
        val o = data as? JsonObject ?: return null
        return when ((o["state"] as? JsonPrimitive)?.contentOrNull) {
            "waiting" -> (o["n"] as? JsonPrimitive)?.intOrNull?.coerceIn(1, 9)
            "gone" -> 0
            else -> null
        }
    }

    fun words(n: Int): String = if (n > 1) "$n things to pick from. Tap to answer." else "Tap to answer."

    fun post(context: Context, n: Int) {
        runCatching {
            val open = PendingIntent.getActivity(
                context,
                NotificationIds.CHOICE,
                Intent(context, MainActivity::class.java)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP),
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
            )
            val notice = NotificationCompat.Builder(context, CHANNEL_ID)
                .setSmallIcon(R.drawable.ic_notification)
                .setContentTitle(TITLE)
                .setContentText(words(n))
                .setCategory(NotificationCompat.CATEGORY_MESSAGE)
                .setPriority(NotificationCompat.PRIORITY_DEFAULT)
                .setOnlyAlertOnce(true)
                .setAutoCancel(true)
                .setSilent(JarvisRuntime.phoneQuietNow())
                .setLocalOnly(!JarvisRuntime.watchNotificationsAllowed())
                .setContentIntent(open)
                .build()
            manager(context).notify(NotificationIds.CHOICE, notice)
        }
    }

    fun cancel(context: Context) {
        runCatching { manager(context).cancel(NotificationIds.CHOICE) }
    }

    private fun manager(context: Context) =
        context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
}
