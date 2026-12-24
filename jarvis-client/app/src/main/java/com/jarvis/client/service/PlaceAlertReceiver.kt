package com.jarvis.client.service

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.location.LocationManager
import com.jarvis.client.data.PlaceReminderStore
import com.jarvis.client.data.PlaceReminders

/**
 * Android's "the phone entered or left this place" for one place reminder
 * (2026-12-12; [PlaceAlerts]). Not exported: only the alert this app itself
 * asked for reaches it. It posts the reminder on this phone and, for a
 * one-time reminder, removes it. It sends nothing anywhere.
 */
class PlaceAlertReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != PlaceAlerts.ACTION) return
        val id = intent.getStringExtra(PlaceAlerts.EXTRA_ID) ?: return
        if (!intent.hasExtra(LocationManager.KEY_PROXIMITY_ENTERING)) return
        val entering = intent.getBooleanExtra(LocationManager.KEY_PROXIMITY_ENTERING, false)
        val store = PlaceReminderStore(context)
        val list = store.all()
        val r = list.firstOrNull { it.id == id }
        if (r == null) {
            // Deleted on the phone while Android still held the alert.
            PlaceAlerts.unregister(context, id)
            return
        }
        if (!PlaceReminders.goesOff(r, entering)) return
        PlaceAlerts.post(context, r)
        if (!r.repeat) {
            store.save(PlaceReminders.afterGoingOff(list, r))
            PlaceAlerts.unregister(context, id)
        }
    }
}
