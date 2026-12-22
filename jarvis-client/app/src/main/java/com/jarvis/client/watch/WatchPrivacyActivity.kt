// APPLE-WATCH-BRIDGE (docs/APPLE-WATCH-BRIDGE.md). Delete this folder to remove it.
package com.jarvis.client.watch

import android.app.Activity
import android.os.Bundle
import android.widget.ScrollView
import android.widget.TextView

/**
 * The "privacy policy" page Android's Health Connect requires an app to have
 * before it may ask for health permissions. Reached only from Health Connect's
 * own screens. Words only; it reads nothing.
 */
class WatchPrivacyActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val pad = (24 * resources.displayMetrics.density).toInt()
        val text = TextView(this).apply {
            textSize = 16f
            setPadding(pad, pad * 2, pad, pad)
            text = WHY
        }
        setContentView(ScrollView(this).apply { addView(text) })
    }

    private companion object {
        const val WHY = "Atlas and your health data\n\n" +
            "If you turn on Apple Watch readings, Atlas receives readings that your iPhone sends " +
            "to this phone and writes them into Health Connect. Atlas only writes. It never reads " +
            "your health records.\n\n" +
            "Atlas keeps a short list of the last 14 days on this phone so the Apple Watch screen " +
            "can show what arrived. Nothing is sent to your PC, to any AI model or to the internet.\n\n" +
            "You can remove everything from the Apple Watch screen: Settings, Devices, Apple Watch."
    }
}
