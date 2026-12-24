package com.jarvis.client.platform

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.media.AudioDeviceInfo
import android.media.AudioManager
import android.media.audiofx.Visualizer
import android.os.PowerManager
import android.os.Process
import android.util.Log
import androidx.core.content.ContextCompat
import com.jarvis.client.face.MusicBeat
import com.jarvis.client.face.MusicMoves
import com.jarvis.client.face.MusicNow

/**
 * Hears the beat of the sound this phone plays (the owner, 2026-12-24: "Phone's
 * own sound", then "a toggle that is defaulted to on"), for a character that
 * moves to it (MusicFeed.kt).
 *
 * THE MICROPHONE IS NEVER OPENED. This is Android's Visualizer on the phone's
 * own mixed output. Android puts it under the microphone permission, which Atlas
 * already has for voice; without it this does nothing at all and never asks -
 * only the switch in the Face studio asks, when the owner touches it.
 *
 * WHAT IS KEPT. Each stretch of sound (about a fiftieth of a second, 8 bits) is
 * turned into three loudness numbers and written over. MusicBeat keeps eight
 * seconds of one number made from those. Nothing is recorded, saved or sent, and
 * all of it goes when the music, the face or the switch does.
 *
 * WHEN. Only while a face that could move to music says it is on screen
 * ([MusicNow.want]); five seconds without that word and it is shut. Never on
 * Battery Saver or while the phone is warm. While the phone plays nothing it only looks twice a second. An
 * app may keep its sound to itself, and then this reads silence and the
 * character stays as it was.
 */
object MusicEar {
    private const val TAG = "JarvisMusicEar"
    private const val HOP_NS = 1_000_000_000L / 50
    private const val REST_MS = 500L
    /** A phone that will not open it is asked again only after this long. */
    private const val AGAIN_NS = 60_000_000_000L
    /** How much later wireless headphones and speakers play, as Android's own mixer cannot see it. */
    private const val WIRELESS_S = 0.15f

    private var app: Context? = null
    private var thread: Thread? = null
    private var failedAt = 0L

    /** Once, at the start: the faces can wake it from then on. Opens nothing. */
    fun start(context: Context) {
        app = context.applicationContext
        look()
        MusicNow.wake = ::wake
    }

    /** Looks again at the permission - after the owner was asked for it. */
    fun look(): Boolean {
        val c = app ?: return false
        val ok = ContextCompat.checkSelfPermission(c, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED
        if (ok && MusicNow.allowed == false) failedAt = 0L
        MusicNow.allowed = ok
        return ok
    }

    @Synchronized
    private fun wake() {
        if (thread?.isAlive == true || !look()) return
        if (failedAt != 0L && System.nanoTime() - failedAt < AGAIN_NS) return
        thread = Thread(::run, "atlas-music-ear").apply { isDaemon = true; start() }
    }

    private fun run() {
        val c = app ?: return
        Process.setThreadPriority(Process.THREAD_PRIORITY_DISPLAY)
        val sound = c.getSystemService(AudioManager::class.java)
        val power = c.getSystemService(PowerManager::class.java)
        var ear: Visualizer? = null
        val beat = MusicBeat()
        val bands = FloatArray(3)
        var bytes = ByteArray(0)
        var looked = 0L
        var quietFrom = 0L
        var saving = false
        var due = 0L
        try {
            while (MusicNow.wanted(System.nanoTime())) {
                val now = System.nanoTime()
                if (now - looked > 2_000_000_000L) {
                    looked = now
                    saving = power?.isPowerSaveMode == true || (power?.currentThermalStatus ?: 0) >= PowerManager.THERMAL_STATUS_MODERATE
                    MusicNow.late = if (sound != null && wireless(sound)) WIRELESS_S else 0f
                }
                val playing = sound?.isMusicActive == true && !saving
                if (playing) quietFrom = now
                if (!playing && (ear == null || now - quietFrom > 4_000_000_000L)) {
                    // Nothing to hear: shut, and look again now and then.
                    ear?.let(::shut); ear = null
                    beat.clear(); MusicNow.heard = null; due = 0L
                    Thread.sleep(REST_MS)
                    continue
                }
                if (ear == null) {
                    ear = open() ?: run { failedAt = System.nanoTime(); return }
                    bytes = ByteArray(ear.captureSize)
                }
                when (ear.getWaveForm(bytes)) {
                    Visualizer.SUCCESS -> MusicBeat.bands(bytes, ear.samplingRate / 1000, bands)
                    // The phone's sound system started again: open it anew.
                    Visualizer.ERROR_DEAD_OBJECT, Visualizer.ERROR_NO_INIT -> { shut(ear); ear = null; continue }
                    else -> bands.fill(0f)
                }
                // Fifty hops a second by the clock, whatever the thread was given: a late one
                // counts for the ones it missed, or the song would seem slower than it is.
                if (due == 0L || now - due > 1_000_000_000L) { beat.clear(); due = now }
                var news = false
                while (due <= now) { news = beat.push(bands) || news; due += HOP_NS }
                if (news) {
                    val t = now / 1e9
                    // (The middle of the stretch, about ten milliseconds back, is what was just measured.)
                    MusicNow.heard = beat.beat()?.let { MusicMoves.Heard(it.bpm, t - it.ago - 0.010, it.energy, t) }
                }
                val left = due - System.nanoTime()
                if (left > 0) Thread.sleep(left / 1_000_000L, (left % 1_000_000L).toInt())
            }
        } catch (e: Exception) {
            // The sound system restarted, or another app took it: the face just stops moving to music.
            Log.w(TAG, "hearing the phone's own sound stopped (${e.javaClass.simpleName})")
            failedAt = System.nanoTime()
        } finally {
            ear?.let(::shut)
            bytes.fill(0)
            beat.clear()
            MusicNow.heard = null
        }
    }

    /** Null when this phone will not: the face stays as it is. */
    private fun open(): Visualizer? {
        var v: Visualizer? = null
        return try {
            v = Visualizer(0)
            v.enabled = false
            v.captureSize = Visualizer.getCaptureSizeRange()[1]
            // Loud or quiet, the shape is what counts: a low volume must not hide the drums.
            v.scalingMode = Visualizer.SCALING_MODE_NORMALIZED
            v.enabled = true
            v
        } catch (e: Exception) {
            Log.w(TAG, "this phone does not let Atlas hear its own sound (${e.javaClass.simpleName})")
            v?.let(::shut)
            null
        }
    }

    private fun shut(v: Visualizer) {
        runCatching { v.enabled = false }
        runCatching { v.release() }
    }

    private fun wireless(a: AudioManager): Boolean = runCatching {
        a.getDevices(AudioManager.GET_DEVICES_OUTPUTS).any {
            it.type == AudioDeviceInfo.TYPE_BLUETOOTH_A2DP || it.type == AudioDeviceInfo.TYPE_BLE_HEADSET || it.type == AudioDeviceInfo.TYPE_BLE_SPEAKER
        }
    }.getOrDefault(false)
}
