package com.jarvis.client.service

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.media.AudioAttributes
import android.media.AudioFocusRequest
import android.media.AudioManager
import android.media.MediaDataSource
import android.media.MediaDescription
import android.media.MediaMetadata
import android.media.MediaPlayer
import android.media.browse.MediaBrowser
import android.media.session.MediaSession
import android.media.session.PlaybackState
import android.os.Bundle
import android.service.media.MediaBrowserService
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.R
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.SaidAloud
import kotlin.coroutines.resume
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch
import kotlinx.coroutines.suspendCancellableCoroutine

/**
 * Atlas in Android Auto: two things to play, "Brief me" and "What did I
 * miss?", spoken by the PC's voice through the car's speakers. Passengers hear
 * it.
 *
 * OFF until the owner turns it on: the service is declared disabled, so
 * Android Auto does not even list Atlas before then. A sideloaded media app
 * also needs "Unknown sources" turned on in Android Auto's developer settings.
 *
 * It only reads. There is no microphone, no speech-to-text, no approval and
 * no reply here. The words are fetched from the PC at each press and the
 * audio is held in memory, never written to disk.
 */
class CarMediaService : MediaBrowserService() {

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main)
    private var session: MediaSession? = null
    private var reading: Job? = null

    /** The last start Android delivered and not yet ended, or null. */
    private var started: Int? = null
    private var player: MediaPlayer? = null

    override fun onCreate() {
        super.onCreate()
        runCatching { JarvisRuntime.initialize(this) }
        val made = MediaSession(this, "AtlasCar")
        made.setCallback(object : MediaSession.Callback() {
            override fun onPlayFromMediaId(mediaId: String?, extras: Bundle?) = play(mediaId)
            override fun onPlay() = play(CarMediaRules.BRIEF)
            override fun onPause() = stopReading()
            override fun onStop() = stopReading()
        })
        session = made
        sessionToken = made.sessionToken
        state(PlaybackState.STATE_NONE)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        // Started only so a read goes on with the app behind; see [play].
        foreground()
        if (reading?.isActive == true) {
            started = startId
        } else {
            leaveForeground()
            stopSelf(startId)
        }
        return START_NOT_STICKY
    }

    override fun onDestroy() {
        stopReading()
        session?.release()
        session = null
        scope.cancel()
        super.onDestroy()
    }

    override fun onGetRoot(
        clientPackageName: String,
        clientUid: Int,
        rootHints: Bundle?,
    ): MediaBrowserService.BrowserRoot? =
        if (CarMediaRules.mayBrowse(clientPackageName, packageName)) {
            MediaBrowserService.BrowserRoot(CarMediaRules.ROOT, null)
        } else {
            null
        }

    override fun onLoadChildren(
        parentId: String,
        result: MediaBrowserService.Result<MutableList<MediaBrowser.MediaItem>>,
    ) {
        val items = if (parentId != CarMediaRules.ROOT) emptyList() else CarMediaRules.ITEMS.map { (id, title) ->
            MediaBrowser.MediaItem(
                MediaDescription.Builder().setMediaId(id).setTitle(title).build(),
                MediaBrowser.MediaItem.FLAG_PLAYABLE,
            )
        }
        result.sendResult(items.toMutableList())
    }

    private fun play(mediaId: String?) {
        val item = CarMediaRules.ITEMS.firstOrNull { it.first == mediaId } ?: return
        stopReading()
        session?.isActive = true
        session?.setMetadata(
            MediaMetadata.Builder()
                .putString(MediaMetadata.METADATA_KEY_TITLE, item.second)
                .putString(MediaMetadata.METADATA_KEY_ARTIST, "Atlas")
                .build(),
        )
        state(PlaybackState.STATE_BUFFERING)
        runCatching { startForegroundService(Intent(this, CarMediaService::class.java)) }
        reading = scope.launch {
            val mine = coroutineContext[Job]
            var problem: String? = "Atlas can't reach your PC."
            try {
                val words = JarvisRuntime.carWords(missed = item.first == CarMediaRules.MISSED)
                if (words != null && takeFocus()) {
                    problem = null
                    for (piece in com.jarvis.client.voice.ReadAloud.sentences(words)) {
                        val said = (JarvisRuntime.sayWords(piece) as? ApiResult.Ok)?.value
                        if (said is SaidAloud.NoEngine) {
                            problem = com.jarvis.client.voice.ReadAloud.NO_ENGINE
                            break
                        }
                        val wav = (said as? SaidAloud.Audio)?.wav ?: continue
                        state(PlaybackState.STATE_PLAYING)
                        playClip(wav)
                    }
                }
            } finally {
                // A newer press owns the player, the focus and the notification.
                if (reading == null || reading === mine) {
                    // Stopped on purpose is not an error.
                    if (mine?.isCancelled == true) problem = null
                    dropFocus()
                    state(
                        if (problem == null) PlaybackState.STATE_STOPPED else PlaybackState.STATE_ERROR,
                        problem,
                    )
                    leaveForeground()
                    started?.let { stopSelf(it) }
                    started = null
                }
            }
        }
    }

    private fun stopReading() {
        reading?.cancel()
        reading = null
        releasePlayer()
    }

    private fun releasePlayer() {
        player?.let { runCatching { it.release() } }
        player = null
    }

    private val attributes = AudioAttributes.Builder()
        .setUsage(AudioAttributes.USAGE_MEDIA)
        .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
        .build()

    /**
     * One request for the service's whole life. Android tells a request's
     * listener it has lost the sound when the same app asks with a new one,
     * so a new one each time made a second press stop both reads.
     */
    private val focusRequest by lazy {
        AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN)
            .setAudioAttributes(attributes)
            .setOnAudioFocusChangeListener { change ->
                // A call or other music takes over: stop. A short direction
                // that only asks us to be quieter does not end the brief.
                if (change == AudioManager.AUDIOFOCUS_LOSS || change == AudioManager.AUDIOFOCUS_LOSS_TRANSIENT) {
                    stopReading()
                }
            }
            .build()
    }

    private fun takeFocus(): Boolean {
        val audio = getSystemService(AudioManager::class.java) ?: return false
        return audio.requestAudioFocus(focusRequest) == AudioManager.AUDIOFOCUS_REQUEST_GRANTED
    }

    private fun dropFocus() {
        getSystemService(AudioManager::class.java)?.abandonAudioFocusRequest(focusRequest)
    }

    /** Plays one clip from memory and returns when it ends. */
    private suspend fun playClip(wav: ByteArray) {
        val next = MediaPlayer()
        try {
            suspendCancellableCoroutine<Unit> { done ->
                fun end() {
                    if (done.isActive) done.resume(Unit)
                }
                runCatching {
                    next.setAudioAttributes(attributes)
                    next.setDataSource(Clip(wav))
                    next.setOnCompletionListener { end() }
                    next.setOnErrorListener { _, _, _ -> end(); true }
                    next.setOnPreparedListener { it.start() }
                    player = next
                    next.prepareAsync()
                }.onFailure { end() }
            }
        } finally {
            runCatching { next.release() }
            if (player === next) player = null
        }
    }

    private class Clip(private val bytes: ByteArray) : MediaDataSource() {
        override fun getSize(): Long = bytes.size.toLong()
        override fun readAt(position: Long, buffer: ByteArray, offset: Int, size: Int): Int {
            if (position >= bytes.size) return -1
            val count = minOf(size, bytes.size - position.toInt())
            bytes.copyInto(buffer, offset, position.toInt(), position.toInt() + count)
            return count
        }
        override fun close() = Unit
    }

    private fun state(code: Int, problem: String? = null) {
        val builder = PlaybackState.Builder()
            .setActions(
                PlaybackState.ACTION_PLAY or PlaybackState.ACTION_PLAY_FROM_MEDIA_ID or
                    PlaybackState.ACTION_PAUSE or PlaybackState.ACTION_STOP,
            )
            .setState(code, PlaybackState.PLAYBACK_POSITION_UNKNOWN, 1f)
        if (problem != null) builder.setErrorMessage(problem)
        session?.setPlaybackState(builder.build())
    }

    private fun foreground() {
        runCatching {
            getSystemService(NotificationManager::class.java)?.createNotificationChannel(
                NotificationChannel(CHANNEL, "Atlas in the car", NotificationManager.IMPORTANCE_LOW),
            )
            val note = Notification.Builder(this, CHANNEL)
                .setSmallIcon(R.drawable.ic_notification)
                .setContentTitle("Atlas is reading in the car")
                .setStyle(Notification.MediaStyle().setMediaSession(session?.sessionToken))
                .setLocalOnly(true)
                .build()
            startForeground(
                NotificationIds.CAR_MEDIA,
                note,
                ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK,
            )
        }
    }

    private fun leaveForeground() {
        runCatching { stopForeground(STOP_FOREGROUND_REMOVE) }
    }

    companion object {
        private const val CHANNEL = "atlas_car"
        /** Makes Atlas show in (or disappear from) Android Auto, to match the switch. */
        fun setListed(context: Context, on: Boolean) {
            runCatching {
                context.packageManager.setComponentEnabledSetting(
                    ComponentName(context, CarMediaService::class.java),
                    if (on) {
                        PackageManager.COMPONENT_ENABLED_STATE_ENABLED
                    } else {
                        PackageManager.COMPONENT_ENABLED_STATE_DISABLED
                    },
                    PackageManager.DONT_KILL_APP,
                )
            }
        }
    }
}
