package com.jarvis.client

import android.app.KeyguardManager
import android.content.Intent
import android.graphics.Color
import android.media.AudioManager
import android.os.Bundle
import android.view.Gravity
import android.view.ViewGroup.LayoutParams
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.lifecycle.lifecycleScope
import com.jarvis.client.service.EventService
import com.jarvis.client.service.LiveService
import com.jarvis.client.assistant.AssistPanelActivity
import com.jarvis.client.voice.HeadsetStart
import com.jarvis.client.voice.WayAction
import com.jarvis.client.voice.WaysIn
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull

/**
 * Where a headset's voice-command press lands (`VOICE_COMMAND`).
 *
 * Not allowed to start: handed straight to [MainActivity], which does what it
 * always did. Unlocked and allowed: Live starts in the background and no
 * screen of Atlas is shown (the owner, 2026-12-28); this one is clear and
 * only exists so Android lets the microphone start. Locked and allowed
 * ([HeadsetStart.mayStartLocked]):
 * this small screen shows over the lock screen, starts Atlas Live and goes.
 * It is on screen only because Android lets an app start the microphone while
 * it is visible. It shows fixed words and one End button - nothing of the
 * owner's, and no way into the app without unlocking.
 */
class HeadsetActivity : ComponentActivity() {

    private var starting: Job? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val flags = intent?.flags ?: 0
        // Recents replaying an old press, or a re-created screen, is not a press.
        val replay = flags and Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY != 0 || savedInstanceState != null
        // The process may have been started by this very press.
        val ready = runCatching { JarvisRuntime.initialize(this) }.isSuccess
        val isLocked = ready && locked()
        // The assistant button's own choice, sent by this app only.
        val fromAssistant = InternalLaunch.proves(
            intent?.getStringExtra(InternalLaunch.EXTRA_PROOF),
            InternalLaunch.token(this),
        ) && intent?.getBooleanExtra(EXTRA_FROM_ASSISTANT, false) == true
        if (fromAssistant) {
            if (replay || !ready || isLocked || !assistantMayStart()) {
                forward(flags)
                return
            }
            startUnlocked { assistantMayStart() }
            return
        }
        if (ready && !replay) {
            val security = JarvisRuntime.settings.security.value
            when (WaysIn.headset(security.headsetStartsLive, security.headsetAction)) {
                WayAction.CHAT -> return open(flags, null)
                WayAction.LIVE_SCREEN -> return open(flags, MainActivity.ACTION_OPEN_LIVE)
                WayAction.LISTEN -> {
                    if (isLocked || !mayStartUnlocked()) return open(flags, MainActivity.ACTION_OPEN_LIVE)
                    startActivity(AssistPanelActivity.listenIntent(this))
                    finish()
                    return
                }
                WayAction.BACKGROUND -> Unit
            }
        }
        if (replay || !ready || !(if (isLocked) mayStartNow() else mayStartUnlocked())) {
            forward(flags)
            return
        }
        if (!isLocked) {
            startUnlocked { mayStartUnlocked() }
            return
        }
        setShowWhenLocked(true)
        setTurnScreenOn(true)
        val words = TextView(this).apply {
            text = HeadsetStart.STARTING
            textSize = 20f
            setTextColor(Color.WHITE)
            gravity = Gravity.CENTER
        }
        val end = Button(this).apply {
            text = "End Live"
            setOnClickListener {
                starting?.cancel()
                JarvisRuntime.liveEndNow()
                finish()
            }
        }
        setContentView(
            LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                gravity = Gravity.CENTER
                setBackgroundColor(Color.BLACK)
                setPadding(48, 48, 48, 48)
                addView(words, LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT))
                addView(end, LayoutParams(LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT))
            },
        )
        starting = lifecycleScope.launch {
            val failed = start(isLocked = true) { mayStartNow() }
            if (failed != null) words.text = failed
            delay(if (failed == null) SHOWN_MS else FAILED_SHOWN_MS)
            finish()
        }
    }

    /** Live with no screen of Atlas shown: a short note, then this leaves. */
    private fun startUnlocked(allowed: () -> Boolean) {
        Toast.makeText(this, HeadsetStart.STARTING_UNLOCKED, Toast.LENGTH_SHORT).show()
        starting = lifecycleScope.launch {
            val failed = start(isLocked = false, allowed = allowed)
            if (failed != null) {
                Toast.makeText(applicationContext, failed, Toast.LENGTH_LONG).show()
            }
            finish()
        }
    }

    /** Opens the app instead: its chat, or (with [action]) a screen of it. */
    private fun open(flags: Int, action: String?) {
        startActivity(
            Intent(this, MainActivity::class.java)
                .setAction(action)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP or flags),
        )
        finish()
    }

    private fun assistantMayStart(): Boolean {
        val security = JarvisRuntime.settings.security.value
        return security.assistantAction == WayAction.BACKGROUND && !security.appLock && !locked()
    }

    /** Starts Live. Null when the microphone is on, else what to show. */
    private suspend fun start(isLocked: Boolean, allowed: () -> Boolean): String? {
        if (!JarvisRuntime.isPaired()) return HeadsetStart.NOT_STARTED
        EventService.start(this)
        JarvisRuntime.startStream()
        withTimeoutOrNull(LINK_WAIT_MS) { JarvisRuntime.link.first { it == LinkState.CONNECTED } }
        // Checked again after the wait: the headset or the switch may have gone.
        if (!allowed()) return HeadsetStart.NOT_STARTED
        if (JarvisRuntime.liveOnHere()) return null
        JarvisRuntime.actionBlocker()?.let { return it }
        JarvisRuntime.liveStart(lockedPress = isLocked)?.let { return it }
        val on = withTimeoutOrNull(LISTEN_WAIT_MS) { LiveService.listening.first { it } } == true
        // No microphone, no session: nothing is left on at the PC.
        if (!on) JarvisRuntime.liveEndNow()
        return if (on) null else HeadsetStart.NOT_STARTED
    }

    /** Behind the lock screen, or the device locked. Unreadable counts as not: MainActivity then refuses. */
    private fun locked(): Boolean =
        getSystemService(KeyguardManager::class.java)?.let { it.isKeyguardLocked || it.isDeviceLocked } == true

    /** Unlocked: with App lock on, the app opens as before so it can ask. */
    private fun mayStartUnlocked(): Boolean {
        val security = JarvisRuntime.settings.security.value
        return HeadsetStart.mayStart(security.headsetStartsLive, false, security.appLock, devices())
    }

    private fun devices(): List<Int> = runCatching {
        getSystemService(AudioManager::class.java).availableCommunicationDevices.map { it.type }
    }.getOrDefault(emptyList())

    private fun mayStartNow(): Boolean {
        val security = JarvisRuntime.settings.security.value
        return HeadsetStart.mayStartLocked(security.headsetStartsLive, security.appLock, devices())
    }

    private fun forward(flags: Int) {
        startActivity(
            Intent(this, MainActivity::class.java)
                .setAction(Intent.ACTION_VOICE_COMMAND)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or (flags and Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY)),
        )
        finish()
    }

    companion object {
        const val EXTRA_FROM_ASSISTANT = "com.jarvis.client.extra.FROM_ASSISTANT"
        const val LINK_WAIT_MS = 8_000L
        const val LISTEN_WAIT_MS = 6_000L
        const val SHOWN_MS = 4_000L
        const val FAILED_SHOWN_MS = 6_000L
    }
}
