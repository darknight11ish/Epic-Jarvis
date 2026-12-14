package com.jarvis.client.offline.speech

import android.content.Context
import com.jarvis.client.audio.Wav
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext

/**
 * Atlas's own speech model on this phone ([MoonshineSpeech]), loaded from the
 * APK's assets (`assets/speech/moonshine-tiny/`) the first time it is needed.
 *
 * It stays loaded for [KEEP_MS] after a clip, so a second question right after
 * the first does not wait for the load again, and is then let go so it does not
 * hold the phone's memory while nobody is talking. One clip at a time.
 *
 * What it never does: open the microphone (it is given the clip the talk button
 * already recorded), use the network, or write anything to disk.
 */
object MoonshinePhone {

    const val KEEP_MS = 90_000L

    private val lock = Mutex()
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    private var model: MoonshineSpeech? = null
    private var release: Job? = null

    suspend fun words(context: Context, wav: ByteArray): PhoneHeard = withContext(Dispatchers.Default) {
        val pcm = runCatching {
            val samples = Wav.decode(wav)
            val rate = Wav.rateOf(wav)
            if (rate == MoonshineSpeech.SAMPLE_RATE) samples else Wav.resample(samples, rate, MoonshineSpeech.SAMPLE_RATE)
        }.getOrNull() ?: return@withContext PhoneHeard.No(PhoneSpeechWords.HEARD_NOTHING)
        lock.withLock {
            release?.cancel()
            val m = model ?: runCatching { load(context.applicationContext) }.getOrNull()?.also { model = it }
                ?: return@withLock PhoneHeard.No(PhoneSpeechWords.NO_MODEL)
            val text = runCatching { m.transcribe(MoonshineSpeech.floats(pcm)) }
            release = scope.launch {
                delay(KEEP_MS)
                lock.withLock {
                    model?.close()
                    model = null
                }
            }
            text.fold(
                onSuccess = { if (it.isBlank()) PhoneHeard.No(PhoneSpeechWords.HEARD_NOTHING) else PhoneHeard.Words(it) },
                onFailure = { PhoneHeard.No(PhoneSpeechWords.MODEL_FAILED) },
            )
        }
    }

    private fun load(app: Context): MoonshineSpeech {
        val assets = app.assets
        fun bytes(name: String) = assets.open("${MoonshineSpeech.DIR}/$name").use { it.readBytes() }
        val tokens = String(bytes(MoonshineSpeech.TOKENS_FILE), Charsets.UTF_8)
        return MoonshineSpeech.load(
            bytes(MoonshineSpeech.ENCODER_FILE),
            bytes(MoonshineSpeech.DECODER_FILE),
            tokens,
        )
    }
}
