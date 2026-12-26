package com.jarvis.client

import android.os.Bundle
import android.view.WindowManager
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.lifecycle.lifecycleScope
import com.jarvis.client.service.EventService
import com.jarvis.client.voice.HeadsetStart
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull

/**
 * Starts Atlas Live from the floating figure's menu without opening Atlas (the
 * owner, 2026-12-25). Android lets an app start the microphone only while one
 * of its screens is visible, so this is one that shows nothing: clear, takes no
 * touch, its own task, gone as soon as Live is listening. Not exported - only
 * the figure starts it, and only unlocked and past App lock.
 */
class FigureLiveActivity : ComponentActivity() {

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(
            WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE or WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE,
        )
        if (savedInstanceState != null || runCatching { JarvisRuntime.initialize(this) }.isFailure) {
            finish()
            return
        }
        lifecycleScope.launch {
            start()?.let { Toast.makeText(applicationContext, it, Toast.LENGTH_LONG).show() }
            finish()
        }
    }

    /** Null when Live is on, else why not. */
    private suspend fun start(): String? {
        if (!JarvisRuntime.isPaired()) return HeadsetStart.NOT_STARTED
        if (JarvisRuntime.link.value != LinkState.CONNECTED) {
            EventService.start(this)
            JarvisRuntime.startStream()
            withTimeoutOrNull(LINK_WAIT_MS) { JarvisRuntime.link.first { it == LinkState.CONNECTED } }
        }
        if (JarvisRuntime.liveOnHere()) return null
        return JarvisRuntime.liveStart()
    }

    private companion object {
        const val LINK_WAIT_MS = 8_000L
    }
}
