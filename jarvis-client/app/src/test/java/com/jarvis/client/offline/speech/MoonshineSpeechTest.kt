package com.jarvis.client.offline.speech

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder

/**
 * Atlas's own speech model on the phone (Moonshine Tiny, the owner's pick of
 * 2026-12-14). What is checked, and on what:
 *
 *  - the token list decodes the way Moonshine's tokenizer does - checked on the
 *    REAL list against ids and text that Moonshine's own `tokenizers` library
 *    produced (2026-12-14), byte-fallback letters included;
 *  - the decoding loop feeds the merged decoder the way Useful Sensors' own
 *    `MoonshineOnnxModel.generate` does - checked on two small STAND-IN models
 *    with Moonshine's exact inputs and outputs (`tools/gen_moonshine_fake.py`),
 *    built so a loop that drops the step-0 encoder cache writes garbage;
 *  - the real model hears a real recording - only when the two model files are
 *    in a folder named by the MOONSHINE_DIR environment variable (since
 *    2026-12-19 they are downloaded by the phone on the owner's tap, so they
 *    are not in the repository). When they are not, this says NOT RUN out loud:
 *    it is not a pass.
 */
class MoonshineSpeechTest {

    private val assets = File("src/main/assets/${MoonshineSpeech.DIR}")
    private val resources = File("src/test/resources/speech")

    private fun realTokens() = MoonshineTokens.parse(File(assets, MoonshineSpeech.TOKENS_FILE).readText())

    @Test
    fun the_token_list_has_every_id_and_skips_the_special_ones() {
        val t = realTokens()
        assertEquals(32768, t.size)
        assertEquals("", t.decode(listOf(0, 1, 2)))
        assertEquals("", t.decode(listOf(32000, 32767)))
    }

    @Test
    fun the_real_list_decodes_like_moonshines_own_tokenizer() {
        val t = realTokens()
        // Ids from tokenizers.Tokenizer.from_file(tokenizer.json).encode(...),
        // with <s> and </s> around them as the model writes them.
        val ever = listOf(
            1, 1, 18274, 1898, 29889, 18274, 5229, 29889, 1939, 4383, 29889, 3967, 1449, 29889,
            29098, 1449, 29889, 29098, 2253, 29889, 2,
        )
        assertEquals("Ever tried. Ever failed. No matter. Try again. Fail again. Fail better.", t.decode(ever))
        // A cup of coffee is three byte pieces (E2 98 95); café and naïve are pieces of their own.
        val bytes = listOf(
            1, 1, 3789, 263, 12237, 363, 29871, 29945, 6233, 29892, 274, 28059, 29871, 229, 155, 152,
            1055, 30085, 345, 2,
        )
        assertEquals("Set a timer for 5 minutes, café ☕ naïve", t.decode(bytes))
    }

    @Test
    fun escapes_in_the_list_come_back() {
        assertEquals(";\r", MoonshineTokens.unescape(";\\r"))
        assertEquals("a\nb\\", MoonshineTokens.unescape("a\\nb\\\\"))
        val t = MoonshineTokens.parse("\n\n\n▁Hi\n▁there\\r\n")
        assertEquals(5, t.size)
        assertEquals("Hi there\r", t.decode(listOf(3, 4)))
    }

    @Test
    fun the_length_cap_follows_the_clip() {
        assertEquals(8, MoonshineSpeech.maxTokens(1600))
        assertEquals(37, MoonshineSpeech.maxTokens(16000 * 5))
        assertEquals(MoonshineSpeech.MAX_TOKENS, MoonshineSpeech.maxTokens(16000 * 60))
    }

    @Test
    fun the_loop_feeds_the_decoder_the_way_moonshines_own_code_does() {
        val pieces = MutableList(50) { "" }
        pieces[10] = "▁one"
        pieces[11] = "▁two"
        pieces[12] = "▁three"
        pieces[40] = "▁GARBAGE"
        val m = MoonshineSpeech.load(
            File(resources, "fake_encoder_model.onnx").readBytes(),
            File(resources, "fake_decoder_model_merged.onnx").readBytes(),
            pieces.joinToString("\n", postfix = "\n"),
        )
        m.use {
            assertEquals(listOf(10, 11, 12), it.generate(FloatArray(16000) { 0.1f }))
            assertEquals("one two three", it.transcribe(FloatArray(16000) { 0.1f }))
            // Too short for Moonshine (under 0.1 s): no words, and no model run.
            assertEquals("", it.transcribe(FloatArray(800)))
        }
    }

    @Test
    fun the_real_model_hears_a_real_recording_when_its_files_are_given() {
        val folder = System.getenv("MOONSHINE_DIR")?.takeIf { it.isNotBlank() }?.let(::File)
        val enc = folder?.let { File(it, MoonshineSpeech.ENCODER_FILE) }
        val dec = folder?.let { File(it, MoonshineSpeech.DECODER_FILE) }
        if (enc == null || dec == null || !enc.isFile || !dec.isFile) {
            System.err.println(
                "NOT RUN  the_real_model_hears_a_real_recording_when_its_files_are_given - set " +
                    "MOONSHINE_DIR to a folder holding ${MoonshineSpeech.ENCODER_FILE} and " +
                    "${MoonshineSpeech.DECODER_FILE}. It did NOT run, and it did NOT pass.",
            )
            return
        }
        val pcm = pcm16(File(resources, "beckett.wav").readBytes())
        val text = MoonshineSpeech.load(enc.readBytes(), dec.readBytes(), File(assets, MoonshineSpeech.TOKENS_FILE).readText())
            .use { it.transcribe(MoonshineSpeech.floats(pcm)) }
        val lower = text.lowercase()
        assertTrue("heard: $text", "ever tried" in lower && "fail better" in lower)
    }

    @Test
    fun the_engine_files_name_no_network_and_no_microphone() {
        for (name in listOf("MoonshineSpeech.kt", "MoonshineTokens.kt", "MoonshinePhone.kt")) {
            val src = File("src/main/java/com/jarvis/client/offline/speech/$name").readText()
            for (word in listOf("java.net", "okhttp", "HttpURLConnection", "Socket", "AudioRecord", "MediaRecorder", "openFileOutput")) {
                assertFalse("$name names $word", word in src)
            }
        }
    }

    /** The test recording is 16 kHz mono 16-bit PCM with a plain 44-byte header. */
    private fun pcm16(wav: ByteArray): ShortArray {
        val b = ByteBuffer.wrap(wav, 44, wav.size - 44).order(ByteOrder.LITTLE_ENDIAN)
        return ShortArray((wav.size - 44) / 2) { b.short }
    }
}
