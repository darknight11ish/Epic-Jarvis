package com.jarvis.client.story

import android.content.Context
import android.media.AudioAttributes
import android.media.AudioFocusRequest
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioTrack
import android.media.PlaybackParams
import com.jarvis.client.net.StoryDesk
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

/** Where the listening is. [positionS] follows the sound, for the transcript. */
data class Playing(
    val rec: String = "",
    val playing: Boolean = false,
    val loading: Boolean = false,
    val positionS: Double = 0.0,
    val durationS: Double = 0.0,
    val speed: Float = 1f,
)

/** The raw sound inside a WAV file. */
class Pcm(val rate: Int, val channels: Int, val data: ByteArray, val offset: Int, val length: Int) {
    val frames: Int get() = length / (2 * channels)

    /** The same sound cut off after [count] frames. */
    fun first(count: Int): Pcm = Pcm(rate, channels, data, offset, count.coerceIn(0, frames) * 2 * channels)

    companion object {
        /** A 16-bit PCM WAV, or null. Walks the chunks, so an extra one does not matter. */
        fun read(wav: ByteArray): Pcm? {
            fun tag(at: Int) = String(wav, at, 4, Charsets.US_ASCII)
            if (wav.size < 44 || tag(0) != "RIFF" || tag(8) != "WAVE") return null
            fun u16(at: Int) = (wav[at].toInt() and 0xff) or ((wav[at + 1].toInt() and 0xff) shl 8)
            fun u32(at: Int) = u16(at) or (u16(at + 2) shl 16)
            var at = 12
            var rate = 0
            var channels = 0
            while (at + 8 <= wav.size) {
                val name = tag(at)
                val size = u32(at + 4)
                if (size < 0 || size > wav.size) return null
                if (name == "fmt " && at + 24 <= wav.size) {
                    if (u16(at + 8) != 1 || u16(at + 22) != 16) return null
                    channels = u16(at + 10)
                    rate = u32(at + 12)
                }
                if (name == "data") {
                    if (rate !in 8_000..192_000 || channels !in 1..2) return null
                    val length = minOf(size, wav.size - at - 8)
                    return Pcm(rate, channels, wav, at + 8, length - length % (2 * channels))
                }
                at += 8 + size + (size and 1)
            }
            return null
        }
    }
}

/**
 * The one speaker for the Story desk: audio focus, pause, and the reasons to go
 * quiet (a phone call, another app taking the sound, the app lock).
 */
class StoryOutput(private val context: Context, private val hidden: () -> Boolean) {

    @Volatile var paused = false

    @Volatile var speed = 1f

    /** Called when something else made the sound pause, so the screen can show it. */
    var onPaused: () -> Unit = {}

    private var focus: AudioFocusRequest? = null
    private val manager get() = context.getSystemService(AudioManager::class.java)

    fun takeFocus() {
        dropFocus()
        val request = AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN)
            .setAudioAttributes(attributes())
            .setOnAudioFocusChangeListener { change ->
                if (change != AudioManager.AUDIOFOCUS_GAIN) pauseFromOutside()
            }
            .build()
        focus = request
        manager?.requestAudioFocus(request)
    }

    fun dropFocus() {
        focus?.let { f -> manager?.abandonAudioFocusRequest(f) }
        focus = null
    }

    fun pauseFromOutside() {
        if (paused) return
        paused = true
        onPaused()
    }

    private fun attributes() = AudioAttributes.Builder()
        .setUsage(AudioAttributes.USAGE_MEDIA)
        .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
        .build()

    private fun mustStop(): Boolean {
        val mode = manager?.mode
        val call = mode != null && mode != AudioManager.MODE_NORMAL
        return call || hidden()
    }

    /**
     * Plays one piece to its end. [onFrame] gets the frames heard so far.
     * Cancelling the caller stops the sound at once.
     */
    suspend fun play(pcm: Pcm, onFrame: (Int) -> Unit = {}) {
        if (pcm.frames <= 0) return
        val track = AudioTrack.Builder()
            .setAudioAttributes(attributes())
            .setAudioFormat(
                AudioFormat.Builder()
                    .setSampleRate(pcm.rate)
                    .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                    .setChannelMask(
                        if (pcm.channels == 2) AudioFormat.CHANNEL_OUT_STEREO else AudioFormat.CHANNEL_OUT_MONO,
                    )
                    .build(),
            )
            .setTransferMode(AudioTrack.MODE_STATIC)
            .setBufferSizeInBytes(pcm.length)
            .build()
        try {
            if (track.write(pcm.data, pcm.offset, pcm.length) <= 0) return
            var used = 0f
            var playing = false
            var still = 0
            var last = -1
            while (true) {
                if (!paused && mustStop()) pauseFromOutside()
                if (paused) {
                    if (playing) track.pause()
                    playing = false
                } else {
                    if (used != speed) {
                        used = speed
                        track.playbackParams = PlaybackParams().setSpeed(used).setPitch(1f)
                        // Setting a speed starts some tracks by itself; play() below is then harmless.
                        playing = false
                    }
                    if (!playing) track.play()
                    playing = true
                }
                val head = track.playbackHeadPosition
                onFrame(minOf(head, pcm.frames))
                if (head >= pcm.frames) break
                // A track that never moves must not hold the queue for ever.
                still = if (playing && head == last) still + 1 else 0
                last = head
                if (still > STUCK_TICKS) break
                delay(TICK_MS)
            }
        } finally {
            runCatching { track.pause() }
            track.release()
        }
    }

    private companion object {
        const val TICK_MS = 60L
        const val STUCK_TICKS = 50
    }
}

/**
 * Plays a recording kept on the PC, 15 seconds at a time, with the next pieces
 * fetched while one plays. [fetch] returns null and says why itself when it fails.
 */
class StoryPlayer(
    private val scope: CoroutineScope,
    private val out: StoryOutput,
    private val fetch: suspend (person: String, rec: String, from: Double) -> StoryDesk.AudioPiece?,
) {
    private val _state = MutableStateFlow(Playing())
    val state: StateFlow<Playing> = _state.asStateFlow()

    private var job: Job? = null
    private var person = ""
    private var until: Double? = null

    fun play(personId: String, rec: String, fromS: Double, durationS: Double = 0.0, untilS: Double? = null) {
        job?.cancel()
        person = personId
        until = untilS
        val speed = _state.value.speed
        out.paused = false
        out.speed = speed
        out.onPaused = { _state.update { it.copy(playing = false) } }
        out.takeFocus()
        _state.value = Playing(rec, playing = true, loading = true, positionS = fromS, durationS = durationS,
            speed = speed)
        job = scope.launch(Dispatchers.IO) {
            run(rec, fromS, untilS)
            out.dropFocus()
            _state.update { it.copy(playing = false, loading = false) }
        }
    }

    private suspend fun run(rec: String, fromS: Double, untilS: Double?) = coroutineScope {
        // One piece waits in the channel while the next is fetched: two ahead at most.
        val ready = Channel<StoryDesk.AudioPiece>(StoryDesk.PREFETCH - 1)
        val fetching = launch {
            var from: Double? = fromS
            while (from != null) {
                val piece = fetch(person, rec, from) ?: break
                ready.send(piece)
                from = StoryDesk.nextFrom(piece, untilS)
            }
            ready.close()
        }
        for (piece in ready) {
            val pcm = Pcm.read(piece.wav) ?: break
            val use = untilS?.let { pcm.first(((it - piece.from) * pcm.rate).toInt()) } ?: pcm
            _state.update { it.copy(loading = false) }
            out.play(use) { frames ->
                _state.update { it.copy(positionS = piece.from + frames.toDouble() / use.rate) }
            }
        }
        fetching.cancel()
    }

    fun pause() {
        out.paused = true
        _state.update { it.copy(playing = false) }
    }

    fun resume() {
        val now = _state.value
        if (now.rec.isEmpty()) return
        if (job?.isActive != true) {
            val end = now.durationS
            play(person, now.rec, if (end > 0 && now.positionS >= end - 0.3) 0.0 else now.positionS, end)
            return
        }
        out.takeFocus()
        out.paused = false
        _state.update { it.copy(playing = true) }
    }

    fun seek(toS: Double) {
        val now = _state.value
        if (now.rec.isEmpty()) return
        val to = if (now.durationS > 0) toS.coerceIn(0.0, now.durationS) else maxOf(0.0, toS)
        val wasPlaying = now.playing
        play(person, now.rec, to, now.durationS, until?.takeIf { it > to })
        if (!wasPlaying) pause()
    }

    fun setSpeed(speed: Float) {
        out.speed = speed.coerceIn(0.5f, 2f)
        _state.update { it.copy(speed = out.speed) }
    }

    fun stop() {
        job?.cancel()
        job = null
        if (_state.value.rec.isNotEmpty()) out.dropFocus()
        _state.update { Playing(speed = it.speed) }
    }
}
