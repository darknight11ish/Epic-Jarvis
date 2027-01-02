package com.jarvis.client

import android.app.Application
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.media.AudioAttributes
import android.media.RingtoneManager
import android.os.UserManager
import androidx.core.content.ContextCompat
import com.jarvis.client.platform.CrashLog
import com.jarvis.client.platform.GpuProbe
import com.jarvis.client.service.ApprovalNotifier
import com.jarvis.client.service.EventService
import com.jarvis.client.service.ScheduleNotifier

class JarvisApp : Application() {
    override fun onCreate() {
        super.onCreate()
        // Before any window exists: every one of them animates at the chosen speed.
        com.jarvis.client.platform.AnimationClock.install(this)

        // Since 2026-12-24 one receiver (the phone's own alarms) runs before the
        // first unlock after a restart. Nearly everything below reads storage
        // that is still shut then, so it waits for the unlock. The notification
        // channels made before the restart are still there.
        if (getSystemService(UserManager::class.java)?.isUserUnlocked == false) {
            ContextCompat.registerReceiver(
                this,
                object : BroadcastReceiver() {
                    override fun onReceive(context: Context, intent: Intent) {
                        unregisterReceiver(this)
                        setUp()
                    }
                },
                IntentFilter(Intent.ACTION_USER_UNLOCKED),
                ContextCompat.RECEIVER_NOT_EXPORTED,
            )
            return
        }
        setUp()
    }

    private fun setUp() {

        // First, before anything that could fail. A startup crash in a
        // sideloaded app otherwise leaves nothing behind but "it closed".
        CrashLog.install(this) {
            runCatching {
                if (JarvisRuntime.isInitialized) JarvisRuntime.tokens.token() else null
            }.getOrNull()
        }

        // This phone's own facts - model, Android version, screen, app version -
        // read once here so every request can carry them in `X-Jarvis-Device`
        // (the owner's "be more phone specific in the answers", 2026-11-15).
        // Nothing personal is in them and nothing leaves the device unasked: the
        // line only reaches the owner's own PC. A failure is ignored, because a
        // request without the header is exactly what this app sent before.
        runCatching { com.jarvis.client.net.DeviceFacts.initialise(this) }

        // And the other half of the same question: a hang raises nothing, so
        // the handler above never runs and the owner is told nothing at all.
        // Android's own record of it is turned into the same note, before any
        // screen reads it. On this phone only; nothing leaves the device.
        CrashLog.recordHangIfAny(this)

        // L6: an older build could have left captured notifications in a plain
        // preferences blob. Move (or remove) it at every start, not only when a
        // new notification happens to arrive - and never let a failure here
        // stop the app starting.
        runCatching { com.jarvis.client.data.CapturedNotifications(this).migrateLegacyAtStartup() }

        // Asks the graphics driver what it is, on a background thread, so a
        // software renderer (an emulator) has the face at Low before it first
        // draws. Once per process; see GpuProbe.
        GpuProbe.start()

        // Half a model left by a download or copy that Android stopped. Nothing
        // can go on from it, and no screen shows it (localai/ModelStore.kt).
        kotlin.concurrent.thread(name = "half-models") {
            runCatching { com.jarvis.client.localai.ModelStoreAndroid.forApp(this).sweepHalfFiles() }
        }

        // Atlas in the share sheet's top row ("reach Atlas anywhere").
        com.jarvis.client.platform.ShareShortcut.publish(this)

        // Place reminders (2026-12-12): Android forgets proximity alerts when the
        // app is updated, so the saved ones are handed back at every start.
        // Nothing is asked and nothing leaves the phone.
        runCatching { com.jarvis.client.service.PlaceAlerts.registerAll(this) }
        // The same for the automations and their timers (2026-12-27).
        runCatching { com.jarvis.client.service.PhoneAutomationAlerts.registerAll(this) }

        // The phone's own reminders and briefing (offline/MyDay.kt), set again
        // at every start; a repeat only has its next few times armed at once.
        com.jarvis.client.offline.MyDayAndroid.resync(this)

        val manager = ContextCompat.getSystemService(this, NotificationManager::class.java)
            ?: return

        manager.createNotificationChannel(
            NotificationChannel(
                EventService.CHANNEL_ID,
                getString(R.string.channel_link_name),
                // IMPORTANCE_LOW: the link notification is a status line, not an
                // alert. It is ongoing and permanent, so anything higher would
                // make the app a constant interruption about nothing.
                NotificationManager.IMPORTANCE_LOW,
            ).apply {
                description = getString(R.string.channel_link_desc)
                setShowBadge(false)
            },
        )

        // Separate channel, and separately importance-controlled, so the link
        // line can stay silent for ever while a decision still makes a sound.
        // One channel could not do both, which is how the app ended up
        // announcing nothing at all.
        manager.createNotificationChannel(
            NotificationChannel(
                ApprovalNotifier.CHANNEL_ID,
                getString(R.string.channel_approval_name),
                // HIGH, not MAX: it makes a sound and heads-up, it does not take
                // over the screen. Nothing Atlas asks for is worth a full-screen
                // intent, and an item that claims to be urgent is exactly the one
                // that should not be able to demand the whole display.
                NotificationManager.IMPORTANCE_HIGH,
            ).apply {
                description = getString(R.string.channel_approval_desc)
                setShowBadge(true)
                enableVibration(true)
            },
        )

        // A second approval channel, because on Android 8 and later whether a
        // notification interrupts is a property of the CHANNEL, not of the
        // notification. `setPriority` is only a sorting hint inside a channel.
        // So "heavy interrupts, normal waits to be found" cannot be a flag on
        // the post; it has to be two channels, and the routing happens in
        // ApprovalNotifier via PendingItem.shouldInterrupt.
        //
        // LOW rather than DEFAULT: DEFAULT still makes a sound, and the whole
        // point of this channel is the approvals that should not. Nothing is
        // lost by being silent - the foreground service's own status line
        // already shows a running count of what is waiting, so a quiet
        // approval is visible in two places without having made a noise.
        //
        // A NEW id rather than lowering the existing channel, because an
        // app cannot lower a channel's importance once it has been created -
        // that belongs to the person, not the app - so a rename in place would
        // have silently kept HIGH for everyone who already has the app.
        manager.createNotificationChannel(
            NotificationChannel(
                ApprovalNotifier.QUIET_CHANNEL_ID,
                getString(R.string.channel_approval_quiet_name),
                NotificationManager.IMPORTANCE_LOW,
            ).apply {
                description = getString(R.string.channel_approval_quiet_desc)
                setShowBadge(true)
            },
        )

        // Alarms and urgent "tell me when"s (2026-09-25: "alarms that keep
        // ringing"; ScheduleNotifier.postRinging). Its own channel because the
        // sound belongs to the channel: the ALARM sound, with alarm usage, so
        // Do Not Disturb treats it as an alarm (let through when the phone
        // allows alarms - the default) rather than as a message. Nothing here
        // asks to override Do Not Disturb itself. Still no full-screen intent.
        manager.createNotificationChannel(
            NotificationChannel(
                ScheduleNotifier.ALARM_CHANNEL_ID,
                getString(R.string.channel_alarm_name),
                NotificationManager.IMPORTANCE_HIGH,
            ).apply {
                description = getString(R.string.channel_alarm_desc)
                setShowBadge(true)
                enableVibration(true)
                vibrationPattern = longArrayOf(0, 600, 400, 600)
                val sound = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_ALARM)
                    ?: RingtoneManager.getDefaultUri(RingtoneManager.TYPE_NOTIFICATION)
                setSound(
                    sound,
                    AudioAttributes.Builder()
                        .setUsage(AudioAttributes.USAGE_ALARM)
                        .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                        .build(),
                )
            },
        )

        // Dedicated channel for timers, scheduled reminders, and morning briefings
        // (owner decision 2026-09-30). Its own channel so silencing or tuning
        // reminders does not affect approvals and vice versa.
        manager.createNotificationChannel(
            NotificationChannel(
                ScheduleNotifier.SCHEDULE_CHANNEL_ID,
                getString(R.string.channel_schedule_name),
                NotificationManager.IMPORTANCE_HIGH,
            ).apply {
                description = getString(R.string.channel_schedule_desc)
                setShowBadge(true)
                enableVibration(true)
            },
        )

        // "Atlas has a question for you" (2026-12-22): a sound, never a pop-up.
        manager.createNotificationChannel(
            NotificationChannel(
                com.jarvis.client.service.ChoiceNotifier.CHANNEL_ID,
                getString(R.string.channel_choices_name),
                NotificationManager.IMPORTANCE_DEFAULT,
            ).apply {
                description = getString(R.string.channel_choices_desc)
                setShowBadge(true)
            },
        )

        // Finished background tasks (2026-12-12): LOW, so a task ending shows
        // in the shade without a sound or a pop-up. A new channel, because
        // Android never lets an app lower a channel it already made - these
        // used to post on the HIGH reminders channel above.
        manager.createNotificationChannel(
            NotificationChannel(
                ScheduleNotifier.JOB_DONE_CHANNEL_ID,
                getString(R.string.channel_jobs_done_name),
                NotificationManager.IMPORTANCE_LOW,
            ).apply {
                description = getString(R.string.channel_jobs_done_desc)
                setShowBadge(true)
            },
        )

        // Hands-free (the owner's request, 2026-11-04): the card read out and
        // the answer window. HIGH, like approvals and for the same reason - the
        // one thing this channel carries is a decision waiting for an answer -
        // but a SEPARATE channel, so silencing it never silences approvals, and
        // silencing approvals never leaves a card read out in a room with no
        // notification to look at.
        manager.createNotificationChannel(
            NotificationChannel(
                com.jarvis.client.service.HandsfreeService.CHANNEL_ID,
                getString(R.string.channel_handsfree_name),
                NotificationManager.IMPORTANCE_HIGH,
            ).apply {
                description = getString(R.string.channel_handsfree_desc)
                setShowBadge(true)
                enableVibration(true)
            },
        )

        // Quotes (the owner, 2026-12-12: "randomly choose one and present it in
        // a notification on my phone"). DEFAULT, not HIGH: a quote is nice to
        // see, never urgent, and never a decision. Its own channel so the owner
        // can silence quotes alone in Android's settings.
        manager.createNotificationChannel(
            NotificationChannel(
                com.jarvis.client.service.QuoteNotifier.CHANNEL_ID,
                getString(R.string.channel_quotes_name),
                NotificationManager.IMPORTANCE_DEFAULT,
            ).apply {
                description = getString(R.string.channel_quotes_desc)
                setShowBadge(false)
            },
        )

        // Day counters' milestone notes (2026-12-12): LOW, so a note sits in
        // the shade without a sound. Its own channel so it can be silenced alone.
        manager.createNotificationChannel(
            NotificationChannel(
                com.jarvis.client.service.CounterNotifier.CHANNEL_ID,
                getString(R.string.channel_counters_name),
                NotificationManager.IMPORTANCE_LOW,
            ).apply {
                description = getString(R.string.channel_counters_desc)
                setShowBadge(false)
            },
        )
    }
}
