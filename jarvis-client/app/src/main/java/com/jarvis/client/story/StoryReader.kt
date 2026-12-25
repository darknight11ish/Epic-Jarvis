package com.jarvis.client.story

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

/** A page being read aloud. [current] is the piece now heard: highlight `from..to` of the text. */
data class Reading(
    val active: Boolean = false,
    val playing: Boolean = false,
    val preparing: Boolean = false,
    val pieces: List<StoryDesk.Piece> = emptyList(),
    val index: Int = -1,
    /** True while the person's own recording is what is being heard. */
    val theirVoice: Boolean = false,
) {
    val current: StoryDesk.Piece? get() = pieces.getOrNull(index)
}

/**
 * Reads a page piece by piece with rests between them. A quotation somebody really
 * said is played from their own recording; if that fails it is read by the voice.
 */
class StoryReader(
    private val scope: CoroutineScope,
    private val out: StoryOutput,
    private val say: suspend (text: String, voice: String, manner: String) -> ByteArray?,
    private val audio: suspend (person: String, rec: String, from: Double) -> StoryDesk.AudioPiece?,
) {
    private val _state = MutableStateFlow(Reading())
    val state: StateFlow<Reading> = _state.asStateFlow()

    private var job: Job? = null

    private class Ready(val index: Int, val piece: StoryDesk.Piece, val sounds: List<Pcm>, val theirs: Boolean)

    fun read(person: String, pieces: List<StoryDesk.Piece>, voice: String, manner: String, startAt: Int = 0) {
        job?.cancel()
        if (pieces.isEmpty()) return
        out.paused = false
        out.speed = 1f
        out.onPaused = { _state.update { it.copy(playing = false) } }
        out.takeFocus()
        _state.value = Reading(active = true, playing = true, preparing = true, pieces = pieces)
        job = scope.launch(Dispatchers.IO) {
            run(person, pieces, voice, manner, startAt.coerceIn(0, pieces.size - 1))
            out.dropFocus()
            _state.value = Reading()
        }
    }

    private suspend fun run(
        person: String, pieces: List<StoryDesk.Piece>, voice: String, manner: String, startAt: Int,
    ) = coroutineScope {
        val ready = Channel<Ready>(StoryDesk.PREFETCH - 1)
        val making = launch {
            for (i in startAt until pieces.size) {
                val p = pieces[i]
                var sounds: List<Pcm> = p.real?.let { theirs(person, it) }.orEmpty()
                val real = sounds.isNotEmpty()
                if (!real) sounds = listOfNotNull(say(p.text, voice, manner)?.let { Pcm.read(it) })
                // No sound means the PC said why (no voice, or unreachable): stop there.
                if (sounds.isEmpty()) break
                ready.send(Ready(i, p, sounds, real))
            }
            ready.close()
        }
        for (r in ready) {
            _state.update { it.copy(preparing = false, index = r.index, theirVoice = r.theirs) }
            r.sounds.forEach { out.play(it) }
            rest(r.piece.rest)
        }
        making.cancel()
    }

    /** The quoted span out of their recording, at most a minute. */
    private suspend fun theirs(person: String, real: StoryDesk.Real): List<Pcm> {
        val got = mutableListOf<Pcm>()
        var from: Double? = real.from
        while (from != null && got.size < 4) {
            val piece = audio(person, real.rec, from) ?: return emptyList()
            val pcm = Pcm.read(piece.wav) ?: break
            got += pcm.first(((real.until - piece.from) * pcm.rate).toInt())
            from = StoryDesk.nextFrom(piece, real.until)
        }
        return got.filter { it.frames > 0 }
    }

    private suspend fun rest(seconds: Double) {
        var left = (seconds.coerceIn(0.0, 5.0) * 1000).toLong()
        while (left > 0 || out.paused) {
            delay(50)
            if (!out.paused) left -= 50
        }
    }

    fun pause() {
        if (!_state.value.active) return
        out.paused = true
        _state.update { it.copy(playing = false) }
    }

    fun resume() {
        if (!_state.value.active) return
        out.takeFocus()
        out.paused = false
        _state.update { it.copy(playing = true) }
    }

    fun stop() {
        job?.cancel()
        job = null
        if (_state.value.active) out.dropFocus()
        _state.value = Reading()
    }
}
