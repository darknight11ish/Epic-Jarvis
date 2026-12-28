package com.jarvis.client.car

import android.content.Context

/** The car reader's two settings, kept on this phone only. Off until turned on. */
class CarSettings(context: Context) {
    private val prefs = context.applicationContext.getSharedPreferences("car_reader", Context.MODE_PRIVATE)

    var on: Boolean
        get() = prefs.getBoolean("on", false)
        set(value) = prefs.edit().putBoolean("on", value).apply()

    /** The chosen plug's Bluetooth address, or null before one is picked. */
    var plug: String?
        get() = prefs.getString("plug", null)
        set(value) = prefs.edit().putString("plug", value).apply()

    var plugName: String?
        get() = prefs.getString("plug_name", null)
        set(value) = prefs.edit().putString("plug_name", value).apply()
}
