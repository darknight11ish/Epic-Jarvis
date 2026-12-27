package com.jarvis.client.voice

import com.jarvis.client.audio.Recorder
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.JarvisApi

/**
 * Dictation into one of the app's own text boxes (the chat box, a note).
 *
 * The owner's choice of 2026-12-10, "phone mic to PC": the phone records a
 * clip, the PC turns it into words (this app never does - `audio_in.client_stt_
 * allowed` stays false), and the words come back to be put in the box. It is
 * never a chat turn: nothing is sent to the assistant, nothing is read aloud,
 * and the PC keeps no history of it. The owner reads and edits the words, and
 * sending or saving is still their own tap.
 */
sealed interface Dictated {
    /** The words to put in the box. Never blank. */
    data class Words(
        val text: String,
        val lead: String = "",
        val words: List<HeardWord> = emptyList(),
    ) : Dictated

    /** The whole clip was an edit command ("shorter", "undo"): change the box's words. */
    data class Command(val how: String) : Dictated

    /** Nothing to put in the box; [why] is one plain sentence to show. */
    data class Nothing(val why: String) : Dictated
}

object Dictation {
    /** The longest one dictation runs; the microphone closes by itself after this. */
    const val MAX_SECONDS = 60f

    /** Pure: how the PC's answer becomes words or a sentence (unit-tested). */
    fun read(available: Boolean, ok: Boolean, text: String, reason: String, command: String = ""): Dictated = when {
        !available -> Dictated.Nothing(
            reason.ifBlank { "The PC cannot turn speech into words right now." },
        )
        command.isNotBlank() && ok -> Dictated.Command(command)
        text.isNotBlank() -> Dictated.Words(text.trim())
        reason.isNotBlank() && !ok -> Dictated.Nothing(reason)
        else -> Dictated.Nothing("Nothing was heard.")
    }

    fun refusal(f: Recorder.Failure): String = when (f) {
        Recorder.Failure.NoPermission -> "Allow the microphone for Atlas in Android settings to dictate."
        Recorder.Failure.Unavailable -> "The microphone is not available right now."
        Recorder.Failure.TooShort -> "That was too short. Tap, say it, then tap again."
        is Recorder.Failure.MicBusy -> f.why
        is Recorder.Failure.Failed -> "The microphone could not start."
    }

    suspend fun run(
        recorder: Recorder,
        api: JarvisApi,
        onLevel: (Float) -> Unit,
        stopWhen: () -> Boolean,
        tidy: Boolean = false,
    ): Dictated {
        val got = recorder.record(maxSeconds = MAX_SECONDS, onLevel = onLevel, stopWhen = stopWhen)
        val wav = when (got) {
            is Recorder.Result.Refused -> return Dictated.Nothing(refusal(got.why))
            is Recorder.Result.Captured -> got.wav
        }
        return send(api, wav, tidy)
    }

    /** One finished clip to the PC to be written down (shared by dictation and voice drafts). */
    suspend fun send(api: JarvisApi, wav: ByteArray, tidy: Boolean = false): Dictated =
        when (
            val r = api.utterance(wav, if (tidy) JarvisApi.SOURCE_DICTATE_POLISHED else JarvisApi.SOURCE_DICTATE)
        ) {
            is ApiResult.Failed -> Dictated.Nothing(UploadWords.forError(r.error))
            is ApiResult.Ok -> when (
                val got = read(r.value.available, r.value.ok, r.value.text, r.value.reason, r.value.command)
            ) {
                is Dictated.Words -> got.copy(lead = r.value.lead, words = r.value.words)
                is Dictated.Command, is Dictated.Nothing -> got
            }
        }
}
