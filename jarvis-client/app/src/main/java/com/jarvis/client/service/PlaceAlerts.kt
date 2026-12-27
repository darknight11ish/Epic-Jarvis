package com.jarvis.client.service

import android.Manifest
import android.annotation.SuppressLint
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.location.Location
import android.location.LocationManager
import android.net.Uri
import android.util.Log
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import com.jarvis.client.MainActivity
import com.jarvis.client.R
import com.jarvis.client.data.PlaceReminder
import com.jarvis.client.data.PlaceReminderStore
import com.jarvis.client.data.PlaceReminders

/**
 * Place reminders on Android (2026-12-12; the rules are in [PlaceReminders]).
 *
 * Each reminder is one of Android's own proximity alerts
 * ([LocationManager.addProximityAlert]), which needs no Google service. The
 * phone decides when the place is reached or left and hands this app ONE
 * broadcast ([PlaceAlertReceiver]); the reminder is a notification on this
 * phone. No spot and no "arrived" ping is sent anywhere.
 *
 * Android forgets proximity alerts at a restart and when the app is updated,
 * so [registerAll] runs at every app start and from [BootReceiver].
 */
object PlaceAlerts {
    private const val TAG = "PlaceAlerts"
    const val ACTION = "com.jarvis.client.action.PLACE_REMINDER"
    const val EXTRA_ID = "com.jarvis.client.extra.PLACE_REMINDER_ID"

    fun canFindPlaces(context: Context): Boolean =
        granted(context, Manifest.permission.ACCESS_FINE_LOCATION)

    fun canWatchAllTheTime(context: Context): Boolean =
        granted(context, Manifest.permission.ACCESS_BACKGROUND_LOCATION)

    private fun granted(context: Context, p: String): Boolean =
        ContextCompat.checkSelfPermission(context, p) == PackageManager.PERMISSION_GRANTED

    private fun manager(context: Context): LocationManager? =
        ContextCompat.getSystemService(context, LocationManager::class.java)

    /** One broadcast per reminder, told apart by its data address. */
    private fun pending(context: Context, id: String): PendingIntent =
        PendingIntent.getBroadcast(
            context,
            id.hashCode(),
            Intent(context, PlaceAlertReceiver::class.java)
                .setAction(ACTION)
                .setData(Uri.fromParts("jarvis-place", id, null))
                .putExtra(EXTRA_ID, id),
            // MUTABLE because Android adds whether the phone is entering or
            // leaving the place to this intent. It is explicit (it names this
            // app's own receiver), so no other app can fill it in.
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_MUTABLE,
        )

    @SuppressLint("MissingPermission")
    fun register(context: Context, r: PlaceReminder): Boolean {
        if (!canFindPlaces(context)) return false
        val lm = manager(context) ?: return false
        return runCatching {
            lm.addProximityAlert(r.lat, r.lon, r.radiusM.toFloat(), -1L, pending(context, r.id))
        }.onFailure { Log.w(TAG, "could not watch one place", it) }.isSuccess
    }

    fun unregister(context: Context, id: String) {
        val lm = manager(context) ?: return
        runCatching { lm.removeProximityAlert(pending(context, id)) }
    }

    /** Is any reminder tied to a place saved? */
    fun any(context: Context): Boolean = PlaceReminderStore(context).all().isNotEmpty()

    fun registerAll(context: Context) {
        PlaceReminderStore(context).all().forEach { register(context, it) }
    }

    /**
     * Where the phone is right now, once, or null. Asked only from the owner's
     * tap on Save, and the answer is used for that one reminder.
     */
    @SuppressLint("MissingPermission")
    fun currentSpot(context: Context, done: (Location?) -> Unit) {
        val lm = manager(context)
        if (lm == null || !canFindPlaces(context)) {
            done(null)
            return
        }
        val provider = listOf(LocationManager.FUSED_PROVIDER, LocationManager.GPS_PROVIDER, LocationManager.NETWORK_PROVIDER)
            .firstOrNull { runCatching { lm.isProviderEnabled(it) }.getOrDefault(false) }
        if (provider == null) {
            done(null)
            return
        }
        runCatching {
            lm.getCurrentLocation(provider, null, ContextCompat.getMainExecutor(context)) { done(it) }
        }.onFailure {
            Log.w(TAG, "could not ask where the phone is", it)
            done(null)
        }
    }

    /** The reminder itself, on the reminders channel. A locked phone shows only that one went off. */
    fun post(context: Context, r: PlaceReminder): Boolean {
        if (!granted(context, Manifest.permission.POST_NOTIFICATIONS)) return false
        val open = PendingIntent.getActivity(
            context,
            r.id.hashCode(),
            Intent(context, MainActivity::class.java)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        val locked = NotificationCompat.Builder(context, ScheduleNotifier.SCHEDULE_CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(PlaceReminders.NOTICE_LOCKED)
            .setLocalOnly(true)
            .build()
        val n = NotificationCompat.Builder(context, ScheduleNotifier.SCHEDULE_CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(PlaceReminders.title(r))
            .setContentText(r.what)
            .setStyle(NotificationCompat.BigTextStyle().bigText(r.what))
            .setCategory(NotificationCompat.CATEGORY_REMINDER)
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setVisibility(NotificationCompat.VISIBILITY_PRIVATE)
            .setPublicVersion(locked)
            // Where the owner is stays on this phone, so not on a watch either.
            .setLocalOnly(true)
            .setAutoCancel(true)
            .setContentIntent(open)
            .build()
        return runCatching {
            NotificationManagerCompat.from(context).notify("place:${r.id}", NotificationIds.PLACE_REMINDER, n)
        }.onFailure { Log.w(TAG, "could not post a place reminder", it) }.isSuccess
    }
}
