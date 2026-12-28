package com.jarvis.client.service

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.location.LocationManager

/**
 * Android's "the phone entered or left this place" for one automation, and the
 * Stop button on its timer ([PhoneAutomationAlerts]). Not exported: only what
 * this app itself asked for reaches it. It sends nothing and approves nothing.
 */
class PhoneAutomationReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val id = intent.getStringExtra(PhoneAutomationAlerts.EXTRA_ID) ?: return
        when (intent.action) {
            PhoneAutomationAlerts.ACTION_PLACE -> {
                if (!intent.hasExtra(LocationManager.KEY_PROXIMITY_ENTERING)) return
                val entering = intent.getBooleanExtra(LocationManager.KEY_PROXIMITY_ENTERING, false)
                PhoneAutomationAlerts.crossed(context, id, entering)
            }
            PhoneAutomationAlerts.ACTION_STOP -> PhoneAutomationAlerts.stop(context, id)
        }
    }
}
