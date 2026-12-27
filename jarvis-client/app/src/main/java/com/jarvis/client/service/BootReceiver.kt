package com.jarvis.client.service

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.util.Log
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.data.WakeResume

/**
 * Restarts the link after a reboot or an app update.
 *
 * The service is otherwise only ever started by the button on the readiness
 * screen, so a phone rebooted overnight had no connection in the morning and
 * nothing on the device said so.
 *
 * `BOOT_COMPLETED` is a documented exemption to the background
 * foreground-service start restriction, which is why this works where the sticky
 * restart the system performs on its own does not.
 */
class BootReceiver : BroadcastReceiver() {

    override fun onReceive(context: Context, intent: Intent) {
        when (intent.action) {
            Intent.ACTION_BOOT_COMPLETED,
            Intent.ACTION_MY_PACKAGE_REPLACED,
            -> {
                // Only a paired phone has a link to restart. Unpaired, this
                // posted a foreground notification and looped on 401s until
                // the owner noticed - on a phone that had never been told a
                // desktop address. `isPaired()` needs the runtime, which is
                // not necessarily up in a receiver-only process start, so it
                // is initialised here first; it is cheap and idempotent.
                // Place reminders (2026-12-12) need no PC and no pairing:
                // Android forgets their alerts at a restart and an update, so
                // they are handed back to it here first.
                runCatching { PlaceAlerts.registerAll(context) }
                runCatching { PhoneAutomationAlerts.registerAll(context) }
                // The phone's own alarms (2026-12-24) ring with no PC, so they
                // too are set again before anything about pairing.
                runCatching { PhoneAlarms.rearm(context) }
                runCatching { JarvisRuntime.initialize(context) }
                if (!JarvisRuntime.isPaired()) {
                    Log.i(TAG, "not paired; nothing to restart after ${intent.action}")
                    return
                }
                Log.i(TAG, "restarting link after ${intent.action}")
                EventService.start(context)
                // "Hey Jarvis" is NOT restarted here - Android does not let
                // an app open the microphone from the background, and Jarvis
                // opens it only from the owner's tap anyway. If the owner had
                // it on, ONE quiet notification says so; its tap opens the
                // app, which starts listening from there (WakeResume).
                val wanted = runCatching { JarvisRuntime.settings.phoneListeningWanted }.getOrDefault(false)
                if (WakeResume.offer(intent.action, paired = true, wanted = wanted)) {
                    WakeResumeNotifier.post(context, intent.action)
                }
            }
        }
    }

    private companion object {
        const val TAG = "JarvisClientBoot"
    }
}
