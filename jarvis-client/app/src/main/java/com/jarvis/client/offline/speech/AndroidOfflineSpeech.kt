package com.jarvis.client.offline.speech

import android.content.Context
import android.content.Intent
import android.media.AudioFormat
import android.os.Bundle
import android.os.ParcelFileDescriptor
import android.speech.RecognitionListener
import android.speech.RecognitionSupport
import android.speech.RecognitionSupportCallback
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import com.jarvis.client.audio.Wav
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import java.io.FileOutputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.Locale
import kotlin.coroutines.resume

/**
 * Android's own speech recognizer, FORCED ON-DEVICE (the owner's setting of
 * 2026-12-14: "blocked from ever sending audio to Google").
 *
 * How it is kept on the phone:
 *  - Only [SpeechRecognizer.createOnDeviceSpeechRecognizer] is used. Android's
 *    contract for it is recognition on the device with no network. The
 *    ordinary `createSpeechRecognizer`, which may go to a server, is never
 *    called (`PhoneSpeechTest` holds that).
 *  - It never opens the microphone itself: the clip the talk button already
 *    recorded (the app's own Recorder, the microphone-owner ledger unchanged)
 *    is fed to it through a pipe ([RecognizerIntent.EXTRA_AUDIO_SOURCE]).
 *  - When the language pack is not installed on the phone, nothing is tried:
 *    the owner is told how to add it ([PhoneSpeechWords.noLanguagePack]). This
 *    app never asks Android to download one.
 *
 * What this app cannot see: the inside of Android's recognizer. Android's
 * rule is what keeps it on the phone, not code here.
 */
object AndroidOfflineSpeech {

    private const val TIMEOUT_MS = 20_000L

    suspend fun words(context: Context, wav: ByteArray): PhoneHeard {
        val app = context.applicationContext
        if (!SpeechRecognizer.isOnDeviceRecognitionAvailable(app)) {
            return PhoneHeard.No(PhoneSpeechWords.ANDROID_UNAVAILABLE)
        }
        val locale = Locale.getDefault()
        val tag = locale.toLanguageTag()
        val samples = Wav.decode(wav)
        val rate = Wav.rateOf(wav)
        return withTimeoutOrNull(TIMEOUT_MS) {
            withContext(Dispatchers.Main) {
                val recognizer = SpeechRecognizer.createOnDeviceSpeechRecognizer(app)
                try {
                    val probe = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
                        .putExtra(RecognizerIntent.EXTRA_LANGUAGE, tag)
                    if (!installed(app, recognizer, probe, tag)) {
                        return@withContext PhoneHeard.No(PhoneSpeechWords.noLanguagePack(locale.displayName))
                    }
                    recognise(recognizer, samples, rate, tag, locale)
                } finally {
                    recognizer.destroy()
                }
            }
        } ?: PhoneHeard.No(PhoneSpeechWords.HEARD_NOTHING)
    }

    /** Whether the on-device pack for [tag] is already on the phone. Unknown counts as "try it". */
    private suspend fun installed(
        context: Context,
        recognizer: SpeechRecognizer,
        intent: Intent,
        tag: String,
    ): Boolean = suspendCancellableCoroutine { cont ->
        recognizer.checkRecognitionSupport(
            intent,
            context.mainExecutor,
            object : RecognitionSupportCallback {
                override fun onSupportResult(support: RecognitionSupport) {
                    val have = support.installedOnDeviceLanguages
                    val ok = have.isEmpty() && support.supportedOnDeviceLanguages.isEmpty() ||
                        have.any { sameLanguage(it, tag) }
                    if (cont.isActive) cont.resume(ok)
                }

                override fun onError(error: Int) {
                    // Some phones cannot answer this question; the recognition
                    // itself then says whether the language is there.
                    if (cont.isActive) cont.resume(true)
                }
            },
        )
    }

    private fun sameLanguage(have: String, want: String): Boolean =
        have.equals(want, ignoreCase = true) ||
            Locale.forLanguageTag(have).language == Locale.forLanguageTag(want).language

    private suspend fun recognise(
        recognizer: SpeechRecognizer,
        samples: ShortArray,
        rate: Int,
        tag: String,
        locale: Locale,
    ): PhoneHeard {
        val pipe = ParcelFileDescriptor.createPipe()
        val read = pipe[0]
        val write = pipe[1]
        val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE, tag)
            .putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true)
            .putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
            .putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE, read)
            .putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE_CHANNEL_COUNT, 1)
            .putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE_ENCODING, AudioFormat.ENCODING_PCM_16BIT)
            .putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE_SAMPLING_RATE, rate)
        return try {
            suspendCancellableCoroutine { cont ->
                recognizer.setRecognitionListener(object : RecognitionListener {
                    override fun onReadyForSpeech(params: Bundle?) = Unit
                    override fun onBeginningOfSpeech() = Unit
                    override fun onRmsChanged(rmsdB: Float) = Unit
                    override fun onBufferReceived(buffer: ByteArray?) = Unit
                    override fun onEndOfSpeech() = Unit
                    override fun onPartialResults(partialResults: Bundle?) = Unit
                    override fun onEvent(eventType: Int, params: Bundle?) = Unit

                    override fun onResults(results: Bundle?) {
                        val text = results
                            ?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)
                            ?.firstOrNull { it.isNotBlank() }
                            ?.trim()
                        if (cont.isActive) {
                            cont.resume(
                                if (text.isNullOrEmpty()) PhoneHeard.No(PhoneSpeechWords.HEARD_NOTHING) else PhoneHeard.Words(text),
                            )
                        }
                    }

                    override fun onError(error: Int) {
                        if (cont.isActive) cont.resume(PhoneHeard.No(why(error, locale)))
                    }
                })
                recognizer.startListening(intent)
                // The clip goes in from another thread; closing the pipe is the end of it.
                Thread {
                    runCatching {
                        FileOutputStream(write.fileDescriptor).use { out ->
                            val bytes = ByteBuffer.allocate(samples.size * 2).order(ByteOrder.LITTLE_ENDIAN)
                            bytes.asShortBuffer().put(samples)
                            out.write(bytes.array())
                        }
                    }
                    runCatching { write.close() }
                }.apply { name = "atlas-offline-speech" }.start()
                cont.invokeOnCancellation { runCatching { recognizer.cancel() } }
            }
        } finally {
            runCatching { read.close() }
        }
    }

    private fun why(error: Int, locale: Locale): String = when (error) {
        SpeechRecognizer.ERROR_LANGUAGE_NOT_SUPPORTED,
        SpeechRecognizer.ERROR_LANGUAGE_UNAVAILABLE,
        -> PhoneSpeechWords.noLanguagePack(locale.displayName)
        SpeechRecognizer.ERROR_NO_MATCH,
        SpeechRecognizer.ERROR_SPEECH_TIMEOUT,
        -> PhoneSpeechWords.HEARD_NOTHING
        else -> PhoneSpeechWords.failed(error)
    }
}
