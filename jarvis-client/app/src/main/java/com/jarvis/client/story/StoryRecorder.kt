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

/** The recording being made right now. [level] is 0..1. */
data class Recording(
    val active: Boolean = false,
    val paused: Boolean = false,
    val person: String = "",
    val elapsedMs: Long = 0,
    val level: Float = 0f,
)

/**
 * A long recording of one person, saved on this phone first: AAC that plays
 * up to the last moment written ([StoryFiles.SAFE]), in the app's private storage that
 * Android never backs up. [StoryRecordService] keeps the microphone while the screen is off.
 *
 * [onTrouble] gets one plain sentence when a running recording is no longer being saved.
 */
class StoryRecorder(
    private val context: Context,
    private val scope: CoroutineScope,
    private val onTrouble: (String) -> Unit = {},
) {

    private val files = StoryFiles(File(context.noBackupFilesDir, "story-recordings"))
    private var watch = SavingWatch()
    private var ticks = 0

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
        files.folder.mkdirs()
        if (files.full()) return StoryFiles.FULL
        id = UUID.randomUUID().toString()
        personName = name
        title = titleText.trim()
        startedAt = System.currentTimeMillis()
        before = 0
        val made = runCatching {
            ContextCompat.startForegroundService(context, Intent(context, StoryRecordService::class.java))
            // The kind that survives a cut first. A phone that refuses it records as before.
            runCatching { open(StoryFiles.SAFE, MediaRecorder.OutputFormat.AAC_ADTS) }.getOrElse {
                Log.w(TAG, "no AAC stream recording here; using MP4", it)
                open(StoryFiles.OLD, MediaRecorder.OutputFormat.MPEG_4)
            }
        }
        media = made.getOrElse {
            Log.w(TAG, "could not start recording", it)
            stopService()
            return "This phone could not start recording. Check the microphone permission."
        }
        MicNow.opened(MicOwner.Use.TALK)
        runningSince = SystemClock.elapsedRealtime()
        _state.value = Recording(active = true, person = person)
        watch = SavingWatch()
        ticks = 0
        save(person, finished = false)
        ticker = scope.launch(Dispatchers.Default) {
            while (isActive) {
                delay(TICK_MS)
                tick()
            }
        }
        return ""
    }

    /** One recorder, running and writing to a new file of [kind]; or it throws and leaves no file. */
    private fun open(kind: String, format: Int): MediaRecorder {
        val file = files.fresh(id, kind)
        val m = MediaRecorder(context)
        try {
            m.setAudioSource(MediaRecorder.AudioSource.MIC)
            m.setOutputFormat(format)
            m.setAudioEncoder(MediaRecorder.AudioEncoder.AAC)
            m.setAudioChannels(1)
            m.setAudioSamplingRate(44_100)
            m.setAudioEncodingBitRate(64_000)
            m.setOutputFile(file.absolutePath)
            m.prepare()
            m.start()
            return m
        } catch (e: Exception) {
            m.release()
            file.delete()
            throw e
        }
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
        val ms = elapsed()
        _state.value = _state.value.copy(elapsedMs = ms, level = level)
        ticks++
        if (ticks % LOOK_TICKS == 0 && watch.look(ms, files.sound(id).length())) {
            val words = SavingWatch.words(watch.savedMs, survives())
            Log.w(TAG, "the recording stopped growing")
            onTrouble(words)
            StoryRecordService.trouble(context, words)
        }
        if (ticks % SETTLE_TICKS == 0) {
            save(now.person, finished = false, ms = watch.savedMs)
            val running = id
            scope.launch(Dispatchers.IO) { files.settle(running) }
        }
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

    /** [id]: the recording that was kept, or null. [cut]: it ended badly. [said]: "" when all is well. */
    data class Stopped(val id: String?, val cut: Boolean = false, val said: String = "")

    /** Stops and keeps the file. Only a recording with nothing in it is not kept. */
    @Synchronized
    fun stop(discard: Boolean = false): Stopped {
        val now = _state.value
        val m = media ?: return Stopped(null)
        val ms = elapsed()
        ticker?.cancel()
        // stop() throws when almost nothing was recorded, and also when the phone is
        // full or the recorder died: then everything before that is in the file.
        val closed = runCatching { m.stop() }
            .onFailure { Log.w(TAG, "the recorder did not close cleanly", it) }.isSuccess
        runCatching { m.release() }
        media = null
        MicNow.closed(MicOwner.Use.TALK)
        _state.value = Recording()
        stopService()
        StoryRecordService.clearTrouble(context)
        if (discard) {
            delete(id)
            return Stopped(null)
        }
        return when (StoryFiles.ending(closed && !watch.stalled, ms, files.sound(id).length())) {
            StoryFiles.Ending.KEPT -> {
                save(now.person, finished = true, ms = ms)
                Stopped(id)
            }
            StoryFiles.Ending.KEPT_CUT -> {
                save(now.person, finished = false, ms = if (watch.stalled) watch.savedMs else ms)
                Stopped(id, cut = true, said = StoryFiles.cut(survives()))
            }
            StoryFiles.Ending.NOTHING -> {
                delete(id)
                Stopped(null, said = if (ms < StoryFiles.TOO_SHORT_MS) StoryFiles.WAS_SHORT else StoryFiles.NOTHING_SAVED)
            }
        }
    }

    /** Does the running recording play up to a cut? */
    private fun survives() = files.sound(id).extension == StoryFiles.SAFE

    private fun stopService() {
        context.stopService(Intent(context, StoryRecordService::class.java))
    }

    fun sound(id: String) = files.sound(id)

    private fun save(person: String, finished: Boolean, ms: Long = 0) {
        files.save(id, person, personName, title, ms, startedAt, finished)
    }

    /** Every recording still on the phone, newest first. The one being made is left out. */
    @Synchronized
    fun waiting(): List<WaitingRecording> = files.waiting(runningId)

    fun delete(id: String) = files.delete(id)

    private companion object {
        const val TAG = "StoryRecorder"
        const val TICK_MS = 200L

        /** Is the file still growing? Once a second. */
        const val LOOK_TICKS = 5

        /** What is written so far is made safe every 15 seconds. */
        const val SETTLE_TICKS = 75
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

    companion object {
        private const val CHANNEL = "story_record"
        private const val TROUBLE_CHANNEL = "story_record_trouble"
        private const val ACTION_STOP = "com.jarvis.client.story.STOP"

        /** With a sound: the phone may be lying on the table with its screen off. */
        fun trouble(context: Context, words: String) {
            val manager = context.getSystemService(NotificationManager::class.java) ?: return
            runCatching {
                manager.createNotificationChannel(
                    NotificationChannel(
                        TROUBLE_CHANNEL, "Story recording trouble", NotificationManager.IMPORTANCE_DEFAULT,
                    ).apply { description = "Shown when a story recording can no longer be saved." },
                )
                val open = PendingIntent.getActivity(
                    context, 0, Intent(context, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE,
                )
                manager.notify(
                    NotificationIds.STORY_TROUBLE,
                    NotificationCompat.Builder(context, TROUBLE_CHANNEL)
                        .setSmallIcon(R.drawable.ic_notification)
                        .setContentTitle("Your recording is not being saved")
                        .setContentText(words)
                        .setStyle(NotificationCompat.BigTextStyle().bigText(words))
                        .setVisibility(NotificationCompat.VISIBILITY_PRIVATE)
                        .setContentIntent(open)
                        .setAutoCancel(true)
                        .setLocalOnly(true)
                        .build(),
                )
            }.onFailure { Log.w("StoryRecorder", "could not post the trouble notice", it) }
        }

        fun clearTrouble(context: Context) {
            runCatching {
                context.getSystemService(NotificationManager::class.java)?.cancel(NotificationIds.STORY_TROUBLE)
            }
        }
    }
}
