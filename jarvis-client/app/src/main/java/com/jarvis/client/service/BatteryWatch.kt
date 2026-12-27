package com.jarvis.client.service

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.BatteryManager
import android.os.Build
import android.util.Log
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.MainActivity
import com.jarvis.client.R
import com.jarvis.client.net.BatteryRules
import com.jarvis.client.platform.PlatformReadiness
import com.jarvis.client.platform.PowerWatch
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.launch

/**
 * The phone's battery, watched once for the whole app, and the two quiet
 * notices about it (net/BatteryRules holds the decisions). Nothing here
 * changes an Android setting: only the owner can.
 */
object BatteryWatch {
    private const val TAG = "JarvisBattery"
    private const val CHANNEL_ID = "atlas-battery"

    private data class Power(val saver: Boolean = false, val percent: Int = -1, val charging: Boolean = false)

    private val power = MutableStateFlow(Power())

    private val _saving = MutableStateFlow(false)

    /** Battery saving is in force, under the owner's own choice of when. */
    val saving: StateFlow<Boolean> = _saving.asStateFlow()

    @Volatile private var started = false

    /** "Hey Atlas" should rest: saving is in force and the owner chose that it pauses. */
    fun listeningShouldRest(): Boolean =
        _saving.value && JarvisRuntime.settings.batteryPauseWake.value

    @Synchronized
    fun start(context: Context, scope: CoroutineScope) {
        if (started) return
        started = true
        val app = context.applicationContext
        val st = JarvisRuntime.settings
        var saverWas: Boolean? = null
        runCatching {
            PowerWatch.watch(app) { saver, _ ->
                power.value = power.value.copy(saver = saver)
                _saving.value = now()
                // Only a change is news: not the state found at start-up.
                if (saverWas == false && saver) saverCameOn(app)
                if (saverWas == true && !saver) cancel(app, NotificationIds.BATTERY_SAVER)
                saverWas = saver
            }
        }
        val receiver = object : BroadcastReceiver() {
            override fun onReceive(c: Context?, intent: Intent?) {
                read(intent)
                _saving.value = now()
            }
        }
        runCatching {
            ContextCompat.registerReceiver(
                app,
                receiver,
                IntentFilter(Intent.ACTION_BATTERY_CHANGED),
                ContextCompat.RECEIVER_NOT_EXPORTED,
            )?.let { read(it) }
        }.onFailure { Log.w(TAG, "battery level changes will not be seen", it) }
        scope.launch {
            combine(st.batteryMode, power) { _, _ -> now() }.collect { _saving.value = it }
        }
    }

    private fun read(intent: Intent?) {
        intent ?: return
        val level = intent.getIntExtra(BatteryManager.EXTRA_LEVEL, -1)
        val scale = intent.getIntExtra(BatteryManager.EXTRA_SCALE, -1)
        val percent = if (level < 0 || scale <= 0) -1 else level * 100 / scale
        val charging = intent.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) != 0
        power.value = power.value.copy(percent = percent, charging = charging)
    }

    private fun now(): Boolean {
        val p = power.value
        return BatteryRules.saving(JarvisRuntime.settings.batteryMode.value, p.saver, p.percent, p.charging)
    }

    private fun saverCameOn(context: Context) {
        val st = JarvisRuntime.settings
        if (!st.batteryNotice.value) return
        val places = runCatching {
            PlaceAlerts.canFindPlaces(context) &&
                (PlaceAlerts.any(context) || PhoneAutomationAlerts.any(context))
        }
            .getOrDefault(false)
        val listening = runCatching { st.phoneListeningWanted }.getOrDefault(false)
        val text = BatteryRules.saverNotice(places, listening, listeningShouldRest()) ?: return
        post(context, NotificationIds.BATTERY_SAVER, "Battery Saver is on", text)
    }

    /**
     * After a restart, an update or a start: has something reset the owner's
     * battery setup? One quiet line, once per change.
     */
    fun checkSetup(context: Context) {
        runCatching {
            val st = JarvisRuntime.settings
            val allowed = PlatformReadiness.batteryExempt(context)
            val build = Build.FINGERPRINT.orEmpty()
            val remind = BatteryRules.shouldRemind(
                st.batteryBuild, build, st.batteryWasAllowed, allowed, st.batterySetupDone,
            )
            st.batteryBuild = build
            st.batteryWasAllowed = allowed
            if (remind && st.batteryUpdateCheck.value) {
                post(
                    context,
                    NotificationIds.BATTERY_SETUP,
                    "Check Atlas's battery settings",
                    "An update or a change may have reset them. The steps are on Atlas's checks screen.",
                )
            }
        }.onFailure { Log.w(TAG, "could not check the battery setup", it) }
    }

    private fun post(context: Context, id: Int, title: String, text: String) {
        runCatching {
            val manager = NotificationManagerCompat.from(context)
            if (!manager.areNotificationsEnabled()) return
            ContextCompat.getSystemService(context, NotificationManager::class.java)
                ?.createNotificationChannel(
                    NotificationChannel(CHANNEL_ID, "Battery", NotificationManager.IMPORTANCE_LOW)
                        .apply { description = "Quiet notes about battery settings" },
                )
            val open = PendingIntent.getActivity(
                context,
                id,
                Intent(context, MainActivity::class.java)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP),
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
            )
            val notification = NotificationCompat.Builder(context, CHANNEL_ID)
                .setLocalOnly(!JarvisRuntime.watchNotificationsAllowed())
                .setSmallIcon(R.drawable.ic_notification)
                .setContentTitle(title)
                .setContentText(text)
                .setStyle(NotificationCompat.BigTextStyle().bigText(text))
                .setPriority(NotificationCompat.PRIORITY_LOW)
                .setAutoCancel(true)
                .setContentIntent(open)
                .build()
            manager.notify(id, notification)
        }.onFailure { Log.w(TAG, "could not post a battery note", it) }
    }

    private fun cancel(context: Context, id: Int) {
        runCatching { NotificationManagerCompat.from(context).cancel(id) }
    }
}
