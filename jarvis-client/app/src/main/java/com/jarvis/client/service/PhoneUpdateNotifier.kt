package com.jarvis.client.service

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.util.Log
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import com.jarvis.client.InternalLaunch
import com.jarvis.client.MainActivity
import com.jarvis.client.R
import com.jarvis.client.net.PhoneAppUpdate

/**
 * "Update my phone" asked on the PC: one notification on this phone whose tap
 * opens Atlas and runs the same check, download and Android install prompt as
 * typing the words here. Posting it downloads nothing. The tap carries this
 * app's own proof ([InternalLaunch]), so no other app can start it.
 */
object PhoneUpdateNotifier {
    private const val TAG = "PhoneUpdateNotifier"
    private const val CHANNEL_ID = "jarvis_phone_update"

    fun post(context: Context) {
        if (ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) !=
            PackageManager.PERMISSION_GRANTED
        ) {
            return
        }
        ContextCompat.getSystemService(context, NotificationManager::class.java)?.let { manager ->
            runCatching {
                manager.createNotificationChannel(
                    NotificationChannel(CHANNEL_ID, "Updating this phone", NotificationManager.IMPORTANCE_HIGH),
                )
            }
        }
        val open = PendingIntent.getActivity(
            context,
            NotificationIds.PHONE_UPDATE,
            InternalLaunch.stamp(context, Intent(context, MainActivity::class.java))
                .setAction(MainActivity.ACTION_UPDATE_PHONE)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        val n = NotificationCompat.Builder(context, CHANNEL_ID)
            .setLocalOnly(true)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(PhoneAppUpdate.OFFER_TITLE)
            .setContentText(PhoneAppUpdate.OFFER_TEXT)
            .setStyle(NotificationCompat.BigTextStyle().bigText(PhoneAppUpdate.OFFER_TEXT))
            .setAutoCancel(true)
            .setContentIntent(open)
            .build()
        runCatching { NotificationManagerCompat.from(context).notify(NotificationIds.PHONE_UPDATE, n) }
            .onFailure { Log.w(TAG, "could not post the update offer", it) }
    }
}
