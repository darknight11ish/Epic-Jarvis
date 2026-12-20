package com.jarvis.client.offline.speech

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import java.nio.FloatBuffer
import java.nio.LongBuffer
import kotlin.math.ceil

/**
 * Moonshine Tiny (Useful Sensors, MIT licence), Atlas's own speech model ON
 * THIS PHONE (the owner's pick of 2026-12-14, "4A: built into the app").
 *
 * Two ONNX files, run by the same ONNX Runtime 1.22.0 the wake word uses
 * ([com.jarvis.client.voice.OrtWakeModels] says why that exact version: later
 * ones add a phone-home):
 *  - `encoder_model.onnx` takes the raw 16 kHz clip (`input_values`, [1, n]
 *    floats) and gives `last_hidden_state`;
 *  - `decoder_model_merged.onnx` writes one token at a time from those, with
 *    its own key/value cache, until it writes `</s>`.
 *
 * This is a line-for-line port of `MoonshineOnnxModel.generate` in Useful
 * Sensors' `useful-moonshine-onnx` package: the same input names, the same
 * empty first cache of shape [0, 8, 1, 36], the same rule that the encoder half
 * of the cache is kept from the first step and only the decoder half is
 * replaced after it, greedy (the highest-scoring token each step).
 *
 * The one change is the length cap. Their default is 192 tokens whatever the
 * clip; a stuck model would then talk for 192 tokens. Here it is about 6.5
 * tokens a second of audio (plus a few), at most [MAX_TOKENS] - fast English
 * speech is about 3 to 4 words, so about 4 to 5 tokens, a second.
 *
 * Nothing here touches the network: it is arithmetic on a clip in memory
 * (`PhoneSpeechTest` holds that no file under offline/speech names a network
 * API).
 *
 * The same class runs on a desktop JVM with the plain `onnxruntime` jar, which
 * is how `MoonshineSpeechTest` checks it.
 */
class MoonshineSpeech private constructor(
    private val env: OrtEnvironment,
    private val encoder: OrtSession,
    private val decoder: OrtSession,
    private val tokens: MoonshineTokens,
) : AutoCloseable {

    private val encoderInputs = encoder.inputNames
    private val decoderInputs = decoder.inputNames

    /** [samples] are 16 kHz mono, -1..1. Returns the words, trimmed (may be empty). */
    fun transcribe(samples: FloatArray): String {
        val clip = if (samples.size > MAX_SAMPLES) samples.copyOf(MAX_SAMPLES) else samples
        if (clip.size < MIN_SAMPLES) return ""
        return tokens.decode(generate(clip)).trim()
    }

    internal fun generate(clip: FloatArray): List<Int> {
        val n = clip.size.toLong()
        val open = ArrayList<AutoCloseable>()
        try {
            val audio = OnnxTensor.createTensor(env, FloatBuffer.wrap(clip), longArrayOf(1, n)).also(open::add)
            val mask: OnnxTensor? = if (ATTENTION_MASK in encoderInputs || ENCODER_MASK in decoderInputs) {
                OnnxTensor.createTensor(env, LongBuffer.wrap(LongArray(clip.size) { 1L }), longArrayOf(1, n)).also(open::add)
            } else {
                null
            }
            val encIn = HashMap<String, OnnxTensor>()
            encIn[INPUT_VALUES] = audio
            if (mask != null && ATTENTION_MASK in encoderInputs) encIn[ATTENTION_MASK] = mask
            val encOut = encoder.run(encIn).also(open::add)
            val hidden = encOut.get(0) as OnnxTensor

            val past = LinkedHashMap<String, OnnxTensor>()
            for (name in pastNames()) {
                past[name] = OnnxTensor.createTensor(
                    env,
                    FloatBuffer.allocate(0),
                    longArrayOf(0, KV_HEADS.toLong(), 1, HEAD_DIM.toLong()),
                ).also(open::add)
            }

            val out = ArrayList<Int>()
            var next = START_TOKEN
            val limit = maxTokens(clip.size)
            var first: OrtSession.Result? = null
            var previous: OrtSession.Result? = null
            for (step in 0 until limit) {
                val ids = OnnxTensor.createTensor(env, LongBuffer.wrap(longArrayOf(next.toLong())), longArrayOf(1, 1))
                val useCache = OnnxTensor.createTensor(env, booleanArrayOf(step > 0))
                val result: OrtSession.Result
                try {
                    val inputs = HashMap<String, OnnxTensor>(past)
                    inputs[INPUT_IDS] = ids
                    inputs[ENCODER_HIDDEN] = hidden
                    inputs[USE_CACHE] = useCache
                    if (mask != null && ENCODER_MASK in decoderInputs) inputs[ENCODER_MASK] = mask
                    result = decoder.run(inputs)
                } finally {
                    ids.close()
                    useCache.close()
                }
                val token = argmaxLast(result.get(0) as OnnxTensor)
                // Every present.* output becomes the next step's past.* input.
                // The encoder half only from the first step: after it, the
                // merged graph hands back a placeholder there.
                for ((name, value) in result) {
                    if (!name.startsWith(PRESENT)) continue
                    val key = PAST + name.removePrefix(PRESENT)
                    if (key in past && (step == 0 || ".decoder." in key)) past[key] = value as OnnxTensor
                }
                if (step == 0) {
                    first = result
                } else {
                    // The step before is no longer referenced by `past`, unless
                    // it is the first step, which holds the encoder half.
                    if (previous != null && previous !== first) previous.close()
                    previous = result
                }
                if (token == EOS_TOKEN) break
                out += token
                next = token
            }
            if (previous != null && previous !== first) previous.close()
            first?.close()
            return out
        } finally {
            for (c in open.asReversed()) runCatching { c.close() }
        }
    }

    private fun pastNames(): List<String> =
        decoderInputs.filter { it.startsWith(PAST) }.ifEmpty {
            (0 until LAYERS).flatMap { i ->
                listOf("decoder", "encoder").flatMap { a -> listOf("key", "value").map { b -> "$PAST$i.$a.$b" } }
            }
        }

    override fun close() {
        runCatching { decoder.close() }
        runCatching { encoder.close() }
    }

    companion object {
        const val DIR = "speech/moonshine-tiny"
        const val ENCODER_FILE = "encoder_model.onnx"
        const val DECODER_FILE = "decoder_model_merged.onnx"
        const val TOKENS_FILE = "tokens.txt"

        const val SAMPLE_RATE = 16_000
        const val LAYERS = 6
        const val KV_HEADS = 8
        const val HEAD_DIM = 36
        const val START_TOKEN = 1
        const val EOS_TOKEN = 2
        const val MAX_TOKENS = 192
        const val TOKENS_PER_SECOND = 6.5

        /** Moonshine takes 0.1 s to 64 s in one go (their own `assert_audio_size`). */
        const val MIN_SAMPLES = SAMPLE_RATE / 10 + 1
        const val MAX_SAMPLES = SAMPLE_RATE * 63

        internal const val INPUT_VALUES = "input_values"
        internal const val ATTENTION_MASK = "attention_mask"
        internal const val INPUT_IDS = "input_ids"
        internal const val ENCODER_HIDDEN = "encoder_hidden_states"
        internal const val ENCODER_MASK = "encoder_attention_mask"
        internal const val USE_CACHE = "use_cache_branch"
        internal const val PAST = "past_key_values."
        internal const val PRESENT = "present."

        fun maxTokens(samples: Int): Int {
            val seconds = samples.toDouble() / SAMPLE_RATE
            return (ceil(seconds * TOKENS_PER_SECOND).toInt() + 4).coerceIn(8, MAX_TOKENS)
        }

        /** 16-bit samples to the -1..1 floats the encoder takes. */
        fun floats(pcm: ShortArray): FloatArray = FloatArray(pcm.size) { pcm[it] / 32768f }

        private fun argmaxLast(logits: OnnxTensor): Int {
            val shape = logits.info.shape // [1, steps, vocab]
            val vocab = shape.last().toInt()
            val buf = logits.floatBuffer
            val base = buf.capacity() - vocab
            var best = 0
            var bestValue = Float.NEGATIVE_INFINITY
            for (i in 0 until vocab) {
                val v = buf.get(base + i)
                if (v > bestValue) {
                    bestValue = v
                    best = i
                }
            }
            return best
        }

        /** Throws if a model will not load; the caller then tells the owner. */
        fun load(encoderBytes: ByteArray, decoderBytes: ByteArray, tokensText: String): MoonshineSpeech {
            val env = OrtEnvironment.getEnvironment()
            fun options() = OrtSession.SessionOptions().apply {
                setIntraOpNumThreads(2)
                setInterOpNumThreads(1)
            }
            val enc = env.createSession(encoderBytes, options())
            try {
                val dec = env.createSession(decoderBytes, options())
                return MoonshineSpeech(env, enc, dec, MoonshineTokens.parse(tokensText))
            } catch (t: Throwable) {
                runCatching { enc.close() }
                throw t
            }
        }
    }
}
