package com.jarvis.client.service

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

/**
 * The phone's own alarm went off, or the phone has restarted and is still
 * locked ([PhoneAlarms]). `directBootAware` in the manifest, so both work
 * before the first unlock. Not exported: only this app's own PendingIntents and
 * Android's protected restart broadcast reach it.
 *
 * It only rings, stops or sets alarms. It sends nothing and approves nothing.
 */
class PhoneAlarmReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        when (intent.action) {
            Intent.ACTION_LOCKED_BOOT_COMPLETED -> PhoneAlarms.rearm(context)
            PhoneAlarms.ACTION_RING -> PhoneAlarms.ring(
                context,
                intent.getStringExtra(PhoneAlarms.EXTRA_JOB_ID) ?: return,
                intent.getStringExtra(PhoneAlarms.EXTRA_KIND) ?: return,
                intent.getDoubleExtra(PhoneAlarms.EXTRA_DUE, 0.0),
                intent.getLongExtra(PhoneAlarms.EXTRA_AT, 0L),
            )
            PhoneAlarms.ACTION_AUTOMATION_TIMER -> PhoneAutomationAlerts.timerDone(
                context, intent.getStringExtra(PhoneAlarms.EXTRA_JOB_ID) ?: return,
            )
            PhoneAlarms.ACTION_STOP -> ScheduleNotifier.stopRinging(
                context, intent.getStringExtra(PhoneAlarms.EXTRA_JOB_ID),
            )
        }
    }
}
