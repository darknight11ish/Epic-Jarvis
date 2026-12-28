package com.jarvis.client.service

import android.Manifest
import android.annotation.SuppressLint
import android.app.Notification
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.location.LocationManager
import android.net.Uri
import android.util.Log
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import com.jarvis.client.MainActivity
import com.jarvis.client.R
import com.jarvis.client.data.AutomationTimer
import com.jarvis.client.data.PhoneAutomation
import com.jarvis.client.data.PhoneAutomationStore
import com.jarvis.client.data.PhoneAutomationWords
import com.jarvis.client.data.PhoneAutomations
import com.jarvis.client.offline.PhoneNotes
import com.jarvis.client.offline.PhoneToolsAndroid
import java.util.UUID

/**
 * The Android half of automations (2026-12-27; the rules are in
 * [PhoneAutomations]). Each approved one is one of Android's own proximity
 * alerts, the same kind place reminders use ([PlaceAlerts]), which needs no
 * Google service. What runs happens on this phone alone: a timer, a note, and
 * a notification saying what was done. Nothing is sent anywhere.
 *
 * A timer is Atlas's own, not the Clock app's: Android does not let an app open
 * the Clock app from the background, which is where this runs.
 */
object PhoneAutomationAlerts {
    private const val TAG = "PhoneAutomations"
    const val ACTION_PLACE = "com.jarvis.client.action.AUTOMATION_PLACE"
    const val ACTION_STOP = "com.jarvis.client.action.AUTOMATION_STOP"
    const val EXTRA_ID = "com.jarvis.client.extra.AUTOMATION_ID"

    private fun manager(context: Context): LocationManager? =
        ContextCompat.getSystemService(context, LocationManager::class.java)

    /** One broadcast per automation, told apart by its data address. */
    private fun pending(context: Context, id: String): PendingIntent =
        PendingIntent.getBroadcast(
            context,
            id.hashCode(),
            Intent(context, PhoneAutomationReceiver::class.java)
                .setAction(ACTION_PLACE)
                .setData(Uri.fromParts("jarvis-automation", id, null))
                .putExtra(EXTRA_ID, id),
            // MUTABLE because Android adds entering or leaving to it. Explicit,
            // so no other app can fill it in.
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_MUTABLE,
        )

    @SuppressLint("MissingPermission")
    private fun register(context: Context, a: PhoneAutomation) {
        if (!PlaceAlerts.canFindPlaces(context)) return
        val lm = manager(context) ?: return
        runCatching {
            lm.addProximityAlert(a.lat, a.lon, a.radiusM.toFloat(), -1L, pending(context, a.id))
        }.onFailure { Log.w(TAG, "could not watch one place", it) }
    }

    fun unregister(context: Context, id: String) {
        val lm = manager(context) ?: return
        runCatching { lm.removeProximityAlert(pending(context, id)) }
    }

    /** Is any automation watching a place? */
    fun any(context: Context): Boolean {
        val store = PhoneAutomationStore(context)
        return store.enabled && store.all().any { it.approved }
    }

    /**
     * At every app start, after a restart and after a change: Android forgets
     * the alerts and the timers, so they are handed back to it. Places are
     * watched even while automations are switched off, so that switching them
     * on again knows whether the phone is inside one; nothing runs while off.
     */
    fun registerAll(context: Context) {
        val store = PhoneAutomationStore(context)
        store.all().filter { it.approved }.forEach { register(context, it) }
        // Put right an "inside" left over from a leaving Android never said.
        if (store.all().any { it.approved && it.onArrive && it.inside }) {
            PlaceAlerts.currentSpot(context) { spot ->
                if (spot != null) {
                    val list = store.all()
                    val seen = list.map {
                        PhoneAutomations.seenAt(it, spot.latitude, spot.longitude, spot.accuracy.toDouble())
                    }
                    if (seen != list) store.save(seen)
                }
            }
        }
        val now = System.currentTimeMillis()
        // One that came due while the phone was off rings now; a day later it is dropped.
        val keep = store.timers().filter { it.atMs > now - 24L * 60L * 60L * 1000L }
        store.saveTimers(keep)
        keep.forEach { PhoneAlarms.armAutomationTimer(context, it.id, it.atMs) }
    }

    /** The phone entered or left one automation's place. */
    @Synchronized
    fun crossed(context: Context, id: String, entering: Boolean) {
        val store = PhoneAutomationStore(context)
        val list = store.all()
        val a = list.firstOrNull { it.id == id }
        if (a == null || !a.approved) {
            unregister(context, id)
            return
        }
        val (due, kept) = PhoneAutomations.crossed(a, entering)
        val runs = due && store.enabled
        if (runs && !a.everyTime) {
            store.save(PhoneAutomations.remove(list, id))
            unregister(context, id)
        } else {
            store.save(list.map { if (it.id == id) kept else it })
        }
        if (runs) run(context, a)
    }

    private fun run(context: Context, a: PhoneAutomation) {
        var said = PhoneAutomationWords.ranBody(a)
        when (a.kind) {
            PhoneAutomation.Kind.TIMER -> startTimer(context, a)
            PhoneAutomation.Kind.NOTE ->
                if (PhoneToolsAndroid.notes(context).add(a.text, System.currentTimeMillis()) == null) {
                    said = PhoneNotes.FULL
                }
            // A reminder is saved as a place reminder, so it never comes here.
            PhoneAutomation.Kind.REMIND -> Unit
        }
        post(context, "automation:${a.id}", PhoneAutomationWords.ranTitle(a), said, ring = false, stopId = null)
    }

    private fun startTimer(context: Context, a: PhoneAutomation) {
        val store = PhoneAutomationStore(context)
        val timer = AutomationTimer(
            id = UUID.randomUUID().toString(),
            atMs = System.currentTimeMillis() + a.seconds * 1000L,
            seconds = a.seconds,
            label = a.text,
        )
        store.saveTimers(store.timers() + timer)
        PhoneAlarms.armAutomationTimer(context, timer.id, timer.atMs)
    }

    /** One automation's timer came due. */
    @Synchronized
    fun timerDone(context: Context, id: String) {
        val store = PhoneAutomationStore(context)
        val timers = store.timers()
        val t = timers.firstOrNull { it.id == id } ?: return
        store.saveTimers(timers.filterNot { it.id == id })
        post(
            context, "automation-timer:$id", PhoneAutomationWords.RUN_TITLE_TIMER,
            PhoneAutomationWords.timerDone(t.seconds, t.label), ring = true, stopId = id,
        )
    }

    /** Stop on a ringing automation timer: take that one notification away. */
    fun stop(context: Context, id: String) {
        NotificationManagerCompat.from(context).cancel("automation-timer:$id", NotificationIds.PLACE_REMINDER)
    }

    private fun post(context: Context, tag: String, title: String, text: String, ring: Boolean, stopId: String?) {
        if (ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) !=
            PackageManager.PERMISSION_GRANTED
        ) {
            return
        }
        val channel = if (ring) ScheduleNotifier.ALARM_CHANNEL_ID else ScheduleNotifier.SCHEDULE_CHANNEL_ID
        val open = PendingIntent.getActivity(
            context,
            tag.hashCode(),
            Intent(context, MainActivity::class.java)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        val locked = NotificationCompat.Builder(context, channel)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(PhoneAutomationWords.NOTICE_LOCKED)
            .setLocalOnly(true)
            .build()
        val builder = NotificationCompat.Builder(context, channel)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(title)
            .setContentText(text)
            .setStyle(NotificationCompat.BigTextStyle().bigText(text))
            .setCategory(if (ring) NotificationCompat.CATEGORY_ALARM else NotificationCompat.CATEGORY_REMINDER)
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setVisibility(NotificationCompat.VISIBILITY_PRIVATE)
            .setPublicVersion(locked)
            // Where the owner is stays on this phone, so not on a watch either.
            .setLocalOnly(true)
            .setAutoCancel(true)
            .setContentIntent(open)
        if (stopId != null) {
            val stop = PendingIntent.getBroadcast(
                context,
                stopId.hashCode(),
                Intent(context, PhoneAutomationReceiver::class.java)
                    .setAction(ACTION_STOP)
                    .setData(Uri.fromParts("jarvis-automation-stop", stopId, null))
                    .putExtra(EXTRA_ID, stopId),
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
            )
            builder.addAction(0, "Stop", stop)
        }
        val n = builder.build()
        if (ring) n.flags = n.flags or Notification.FLAG_INSISTENT
        runCatching { NotificationManagerCompat.from(context).notify(tag, NotificationIds.PLACE_REMINDER, n) }
            .onFailure { Log.w(TAG, "could not post an automation", it) }
    }
}
