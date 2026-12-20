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
import java.io.File

/**
 * Atlas's own speech model on this phone ([MoonshineSpeech]), loaded the first
 * time it is needed. The two model files are the ones the owner downloaded on
 * a tap ([com.jarvis.client.modeldl.SpeechModelFiles], in the app's private
 * files folder, each kept only after its fingerprint matched); the token list
 * ships in the APK's assets (`assets/speech/moonshine-tiny/`). Without the
 * files the owner is told how to get them, and nothing is fetched from here.
 *
 * It stays loaded for [KEEP_MS] after a clip, so a second question right after
 * the first does not wait for the load again, and is then let go so it does not
 * hold the phone's memory while nobody is talking. One clip at a time.
 *
 * What it never does: open the microphone (it is given the clip the talk button
 * already recorded), use the network, or write anything to disk. Getting the
 * files is the Local AI screen's Download button, never this object.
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
        val app = context.applicationContext
        val folder = com.jarvis.client.modeldl.SpeechModelFiles.folder(app.filesDir)
        lock.withLock {
            release?.cancel()
            if (model == null && !com.jarvis.client.modeldl.SpeechModelFiles.allHere(folder)) {
                return@withLock PhoneHeard.No(PhoneSpeechWords.NO_MODEL)
            }
            val m = model ?: runCatching { load(app, folder) }.getOrNull()?.also { model = it }
                ?: return@withLock PhoneHeard.No(PhoneSpeechWords.MODEL_WOULD_NOT_START)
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

    private fun load(app: Context, folder: File): MoonshineSpeech {
        val tokens = app.assets.open("${MoonshineSpeech.DIR}/${MoonshineSpeech.TOKENS_FILE}").use {
            String(it.readBytes(), Charsets.UTF_8)
        }
        return MoonshineSpeech.load(
            File(folder, MoonshineSpeech.ENCODER_FILE).readBytes(),
            File(folder, MoonshineSpeech.DECODER_FILE).readBytes(),
            tokens,
        )
    }
}
