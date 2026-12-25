package com.jarvis.client.story

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.media.MediaRecorder
import android.os.IBinder
import android.os.SystemClock
import android.util.Log
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import com.jarvis.client.MainActivity
import com.jarvis.client.R
import com.jarvis.client.net.JarvisJson
import com.jarvis.client.service.NotificationIds
import com.jarvis.client.voice.MicNow
import com.jarvis.client.voice.MicOwner
import java.io.File
import java.util.UUID
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.longOrNull
import kotlinx.serialization.json.put

/** The recording being made right now. [level] is 0..1. */
data class Recording(
    val active: Boolean = false,
    val paused: Boolean = false,
    val person: String = "",
    val elapsedMs: Long = 0,
    val level: Float = 0f,
)

/** A recording still on this phone, not yet saved by the PC. */
data class WaitingRecording(
    val id: String,
    val person: String,
    val personName: String,
    val title: String,
    val seconds: Double,
    val bytes: Long,
    val at: Long,
    /** The app stopped before the recording was closed, so the file may not play. */
    val unfinished: Boolean = false,
    val sending: Boolean = false,
    val sentBytes: Long = 0,
)

/**
 * A long recording of one person, saved on this phone first: AAC in .m4a, in the
 * app's private storage that Android never backs up. [StoryRecordService] keeps the
 * microphone while the screen is off.
 */
class StoryRecorder(private val context: Context, private val scope: CoroutineScope) {

    private val folder = File(context.noBackupFilesDir, "story-recordings")

    private val _state = MutableStateFlow(Recording())
    val state: StateFlow<Recording> = _state.asStateFlow()

    private var media: MediaRecorder? = null
    private var id = ""

    /** The id of the recording now running, so its marks can be saved as they are made. */
    val runningId: String get() = if (_state.value.active) id else ""
    private var personName = ""
    private var title = ""
    private var startedAt = 0L
    private var runningSince = 0L
    private var before = 0L
    private var ticker: Job? = null

    /** Returns "" when it started, else the plain sentence to show. */
    @Synchronized
    fun start(person: String, name: String, titleText: String): String {
        if (_state.value.active) return "A recording is already on."
        val may = MicNow.mayOpen(MicOwner.Use.TALK)
        if (!may.allowed) return may.why
        folder.mkdirs()
        id = UUID.randomUUID().toString()
        personName = name
        title = titleText.trim()
        startedAt = System.currentTimeMillis()
        before = 0
        val made = runCatching {
            ContextCompat.startForegroundService(context, Intent(context, StoryRecordService::class.java))
            val m = MediaRecorder(context)
            try {
                m.setAudioSource(MediaRecorder.AudioSource.MIC)
                m.setOutputFormat(MediaRecorder.OutputFormat.MPEG_4)
                m.setAudioEncoder(MediaRecorder.AudioEncoder.AAC)
                m.setAudioChannels(1)
                m.setAudioSamplingRate(44_100)
                m.setAudioEncodingBitRate(64_000)
                m.setOutputFile(sound(id).absolutePath)
                m.prepare()
                m.start()
            } catch (e: Exception) {
                m.release()
                throw e
            }
            m
        }
        media = made.getOrElse {
            Log.w(TAG, "could not start recording", it)
            sound(id).delete()
            stopService()
            return "This phone could not start recording. Check the microphone permission."
        }
        MicNow.opened(MicOwner.Use.TALK)
        runningSince = SystemClock.elapsedRealtime()
        _state.value = Recording(active = true, person = person)
        save(person, finished = false)
        ticker = scope.launch(Dispatchers.Default) {
            while (isActive) {
                delay(TICK_MS)
                tick()
            }
        }
        return ""
    }

    private fun elapsed(): Long =
        before + if (_state.value.paused) 0L else SystemClock.elapsedRealtime() - runningSince

    @Synchronized
    private fun tick() {
        val now = _state.value
        val m = media ?: return
        if (!now.active) return
        // A phone call takes the microphone: pause rather than record silence.
        if (!now.paused && MicNow.callRecordingHolds()) pause()
        if (!_state.value.paused) MicNow.opened(MicOwner.Use.TALK)
        val level = if (_state.value.paused) {
            0f
        } else {
            (runCatching { m.maxAmplitude }.getOrDefault(0) / 32767f).coerceIn(0f, 1f)
        }
        _state.value = _state.value.copy(elapsedMs = elapsed(), level = level)
    }

    @Synchronized
    fun pause() {
        val now = _state.value
        if (!now.active || now.paused) return
        if (runCatching { media?.pause() }.isFailure) return
        before = elapsed()
        MicNow.closed(MicOwner.Use.TALK)
        _state.value = now.copy(paused = true, elapsedMs = before, level = 0f)
    }

    @Synchronized
    fun resume() {
        val now = _state.value
        if (!now.active || !now.paused || MicNow.callRecordingHolds()) return
        if (runCatching { media?.resume() }.isFailure) return
        runningSince = SystemClock.elapsedRealtime()
        MicNow.opened(MicOwner.Use.TALK)
        _state.value = now.copy(paused = false)
    }

    /** Stops and keeps the file. Returns its id, or null when nothing was kept. */
    @Synchronized
    fun stop(discard: Boolean = false): String? {
        val now = _state.value
        val m = media ?: return null
        val ms = elapsed()
        ticker?.cancel()
        // stop() throws when almost nothing was recorded; the file is then useless.
        val closed = runCatching { m.stop() }.isSuccess
        runCatching { m.release() }
        media = null
        MicNow.closed(MicOwner.Use.TALK)
        _state.value = Recording()
        stopService()
        if (discard || !closed) {
            delete(id)
            return null
        }
        save(now.person, finished = true, ms = ms)
        return id
    }

    private fun stopService() {
        context.stopService(Intent(context, StoryRecordService::class.java))
    }

    fun sound(id: String) = File(folder, "$id.m4a")
    private fun info(id: String) = File(folder, "$id.json")

    private fun save(person: String, finished: Boolean, ms: Long = 0) {
        val text = buildJsonObject {
            put("person", person)
            put("name", personName)
            put("title", title)
            put("seconds", ms / 1000.0)
            put("at", startedAt)
            put("finished", finished)
        }.toString()
        runCatching { info(id).writeText(text) }
    }

    /** Every recording still on the phone, newest first. The one being made is left out. */
    @Synchronized
    fun waiting(): List<WaitingRecording> =
        folder.listFiles { f -> f.name.endsWith(".m4a") }.orEmpty().mapNotNull { f ->
            val key = f.name.removeSuffix(".m4a")
            if (_state.value.active && key == id) return@mapNotNull null
            val o = runCatching { JarvisJson.parseToJsonElement(info(key).readText()) as? JsonObject }.getOrNull()
            fun str(k: String) = (o?.get(k) as? JsonPrimitive)?.contentOrNull.orEmpty()
            WaitingRecording(
                id = key,
                person = str("person"),
                personName = str("name"),
                title = str("title"),
                seconds = (o?.get("seconds") as? JsonPrimitive)?.doubleOrNull ?: 0.0,
                bytes = f.length(),
                at = (o?.get("at") as? JsonPrimitive)?.longOrNull ?: f.lastModified(),
                unfinished = str("finished") != "true",
            )
        }.sortedByDescending { it.at }

    fun delete(id: String) {
        sound(id).delete()
        info(id).delete()
    }

    private companion object {
        const val TAG = "StoryRecorder"
        const val TICK_MS = 200L
    }
}

/**
 * Keeps the microphone for [StoryRecorder] while the app is not in front. It records
 * nothing itself. START_NOT_STICKY: it never comes back on its own.
 */
class StoryRecordService : Service() {

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP) {
            com.jarvis.client.JarvisRuntime.story.stopRecording()
            stopSelf()
            return START_NOT_STICKY
        }
        runCatching {
            channel()
            ServiceCompat.startForeground(
                this,
                NotificationIds.STORY_RECORD,
                notice(),
                ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE,
            )
        }.onFailure {
            Log.w("StoryRecorder", "startForeground refused; recording may stop with the screen off", it)
            stopSelf()
        }
        return START_NOT_STICKY
    }

    private fun channel() {
        val manager = getSystemService(NotificationManager::class.java) ?: return
        if (manager.getNotificationChannel(CHANNEL) != null) return
        manager.createNotificationChannel(
            NotificationChannel(CHANNEL, "Story recording", NotificationManager.IMPORTANCE_LOW).apply {
                description = "Shown while the Story desk is recording."
                setSound(null, null)
                enableVibration(false)
            },
        )
    }

    private fun notice(): Notification {
        val open = PendingIntent.getActivity(
            this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE,
        )
        val stop = PendingIntent.getService(
            this, 1, Intent(this, StoryRecordService::class.java).setAction(ACTION_STOP),
            PendingIntent.FLAG_IMMUTABLE,
        )
        return NotificationCompat.Builder(this, CHANNEL)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle("Recording a story")
            .setContentText("The microphone is on.")
            .setVisibility(NotificationCompat.VISIBILITY_PRIVATE)
            .setContentIntent(open)
            .setOngoing(true)
            .setLocalOnly(true)
            .addAction(0, "Stop", stop)
            .build()
    }

    private companion object {
        const val CHANNEL = "story_record"
        const val ACTION_STOP = "com.jarvis.client.story.STOP"
    }
}
