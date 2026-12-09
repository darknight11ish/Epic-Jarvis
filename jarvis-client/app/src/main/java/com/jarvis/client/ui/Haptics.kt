package com.jarvis.client.ui

import android.content.Context
import android.media.AudioManager
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager
import android.provider.Settings

/**
 * The phone's small buzz language (2026-12-08). Every cue has ONE fixed pattern so
 * the owner learns them by feel. Uses only core Android (no Google services), so it
 * works on GrapheneOS. The owner chooses Off / Light / Normal / Strong.
 *
 * It never buzzes when: the choice is Off, the system's "Touch feedback" switch is
 * off, or the ringer is silent. Short buzzes only - nothing runs in the background.
 */
enum class HapticLevel(val key: String, val label: String, val scale: Float) {
    OFF("off", "Off", 0f),
    LIGHT("light", "Light", 0.45f),
    NORMAL("normal", "Normal", 0.75f),
    STRONG("strong", "Strong", 1f);

    companion object {
        val DEFAULT = NORMAL
        fun from(key: String?): HapticLevel = entries.firstOrNull { it.key == key } ?: DEFAULT
    }
}

enum class HapticCue(
    /** Alternating pause, buzz, pause, buzz ... in milliseconds (first is a pause). */
    val timings: LongArray,
    /** Strength 1-255 per entry (0 for pauses), before the level is applied. */
    val strength: IntArray,
) {
    APPROVAL_NEEDED(longArrayOf(0, 25, 70, 25), intArrayOf(0, 200, 0, 200)),
    APPROVED(longArrayOf(0, 40), intArrayOf(0, 230)),
    DENIED(longArrayOf(0, 90), intArrayOf(0, 140)),
    LISTENING_START(longArrayOf(0, 15, 30, 30), intArrayOf(0, 90, 0, 190)),
    LISTENING_STOP(longArrayOf(0, 30, 30, 15), intArrayOf(0, 190, 0, 90)),
    ERROR(longArrayOf(0, 30, 60, 30, 60, 30), intArrayOf(0, 220, 0, 220, 0, 220)),
    REMINDER(longArrayOf(0, 50, 120, 50), intArrayOf(0, 170, 0, 170));

    /** The strengths with the owner's level applied; never 0 for a buzz at a level above Off. */
    fun scaled(level: HapticLevel): IntArray = IntArray(strength.size) {
        if (strength[it] == 0) 0 else (strength[it] * level.scale).toInt().coerceIn(1, 255)
    }
}

object Haptics {
    @Volatile private var appContext: Context? = null
    @Volatile private var level: () -> HapticLevel = { HapticLevel.DEFAULT }

    /** True while the app's screen is showing; set by MainActivity. Approval-arrival buzzes only then (the notification covers the rest). */
    @Volatile var appVisible: Boolean = false

    fun init(context: Context, currentLevel: () -> HapticLevel) {
        appContext = context.applicationContext
        level = currentLevel
    }

    /** Whether a cue may buzz right now. Pure of side effects. */
    internal fun allowed(level: HapticLevel, systemTouchFeedbackOn: Boolean, ringerSilent: Boolean) =
        level != HapticLevel.OFF && systemTouchFeedbackOn && !ringerSilent

    fun play(cue: HapticCue) {
        val ctx = appContext ?: return
        val lvl = level()
        if (lvl == HapticLevel.OFF) return
        val touchOn = Settings.System.getInt(ctx.contentResolver, Settings.System.HAPTIC_FEEDBACK_ENABLED, 1) != 0
        val silent = (ctx.getSystemService(Context.AUDIO_SERVICE) as? AudioManager)
            ?.ringerMode == AudioManager.RINGER_MODE_SILENT
        if (!allowed(lvl, touchOn, silent)) return
        val vibrator: Vibrator = (ctx.getSystemService(Context.VIBRATOR_MANAGER_SERVICE) as? VibratorManager)
            ?.defaultVibrator ?: return
        if (!vibrator.hasVibrator()) return
        val effect = if (vibrator.hasAmplitudeControl()) {
            VibrationEffect.createWaveform(cue.timings, cue.scaled(lvl), -1)
        } else {
            VibrationEffect.createWaveform(cue.timings, -1)
        }
        runCatching { vibrator.vibrate(effect) }
    }
}
