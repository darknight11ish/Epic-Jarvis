package com.jarvis.client.localai

import java.io.File
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

/** Asking about a photo with no PC ([PhonePhotos]). */
class PhonePhotosTest {

    @get:Rule
    val folder = TemporaryFolder()

    @Test
    fun `only Google's picture-taking model files can look at a photo`() {
        assertTrue(PhonePhotos.takesPictures("gemma-4-E2B-it.litertlm"))
        assertTrue(PhonePhotos.takesPictures("gemma-3n-E4B-it-int4.LITERTLM"))
        assertFalse("llama.cpp is text only here", PhonePhotos.takesPictures("gemma-4-E2B-Q4_K_M.gguf"))
        assertFalse("the small Gemma is text only", PhonePhotos.takesPictures("gemma3-270m-it.litertlm"))
        assertFalse(PhonePhotos.takesPictures("LFM2.5-2.6B-Q4_K_M.gguf"))
        // The suggested Gemma download is one that can look at a photo.
        assertTrue(PhonePhotos.takesPictures(com.jarvis.client.modeldl.RecommendedModels.GEMMA4_E2B.fileName))
    }

    @Test
    fun `the picture's bytes come out of the chat's data address`() {
        val raw = byteArrayOf(1, 2, 3, 4, 5)
        val uri = "data:image/jpeg;base64," + java.util.Base64.getEncoder().encodeToString(raw)
        assertArrayEquals(raw, PhonePhotos.bytes(uri))
        assertNull(PhonePhotos.bytes(null))
        assertNull(PhonePhotos.bytes("data:text/plain;base64,aGk="))
        assertNull(PhonePhotos.bytes("data:image/jpeg,plain"))
        assertNull(PhonePhotos.bytes("data:image/jpeg;base64,"))
    }

    @Test
    fun `a photo is eligible only when a model here can see it`() {
        assertFalse(PhoneFallbackPolicy.eligible("pc_unreachable", true, true, false))
        assertTrue(PhoneFallbackPolicy.eligible("pc_unreachable", true, true, false, photoModel = true))
        assertFalse(PhoneFallbackPolicy.eligible("pc_unreachable", false, true, false, photoModel = true))
        assertFalse("a file still needs the PC", PhoneFallbackPolicy.eligible("pc_unreachable", true, true, true, photoModel = true))
        assertFalse("the PC is reachable", PhoneFallbackPolicy.eligible("token_rejected", true, true, false, photoModel = true))
    }

    /** A fake engine that can also look at a photo, and remembers what it was shown. */
    private class Seeing(private val inner: FakeLocalEngine = FakeLocalEngine()) : LocalEngine by inner {
        var lastPicture: ByteArray? = null
        val lastPlan: LoadPlan? get() = inner.lastPlan

        override val formatsChatItself: Boolean get() = true

        override fun generateChat(
            system: String,
            history: List<LocalAiPrompt.Turn>,
            message: String,
            maxTokens: Int,
            temperature: Float,
            onToken: (String) -> Unit,
            stopped: () -> Boolean,
        ): GenerationResult = GenerationResult.Done("words only", null, false)

        override fun generateWithPicture(
            system: String,
            history: List<LocalAiPrompt.Turn>,
            message: String,
            picture: ByteArray,
            maxTokens: Int,
            temperature: Float,
            onToken: (String) -> Unit,
            stopped: () -> Boolean,
        ): GenerationResult {
            lastPicture = picture
            return GenerationResult.Done("a receipt", null, false)
        }
    }

    private fun controller(engine: LocalEngine): LocalAiController {
        val root = folder.newFolder("models")
        File(root, "gemma-4-E2B-it.litertlm").writeBytes(ByteArray(1024))
        return LocalAiController(
            engineFactory = { engine },
            store = ModelStore(root),
            tier = DeviceTiers.of(12L * DeviceTiers.GIB, 512, 8),
            settings = LocalAiSettings(MapFlags()).apply { setEnabled(true) },
            dispatcher = Dispatchers.Unconfined,
        )
    }

    private class MapFlags : LocalAiFlagStore {
        private val map = HashMap<String, Boolean>()
        override fun readBoolean(key: String, fallback: Boolean): Boolean = map[key] ?: fallback
        override fun writeBoolean(key: String, value: Boolean) {
            map[key] = value
        }
    }

    @Test
    fun `a photo loads the model to see and goes to it with the question`() = runBlocking {
        val engine = Seeing()
        val c = controller(engine)
        c.refreshModels()
        c.load("gemma-4-E2B-it.litertlm", pictures = true)
        assertTrue(c.state.value.picturesReady)
        assertEquals(true, engine.lastPlan?.pictures)
        c.send("what is this?", picture = byteArrayOf(9, 9))
        assertArrayEquals(byteArrayOf(9, 9), engine.lastPicture)
        assertEquals("a receipt", c.state.value.lines.last().text)
    }

    @Test
    fun `a model loaded without sight refuses a photo`() = runBlocking {
        val engine = Seeing()
        val c = controller(engine)
        c.refreshModels()
        c.load("gemma-4-E2B-it.litertlm")
        assertFalse(c.state.value.picturesReady)
        c.send("what is this?", picture = byteArrayOf(9))
        assertNull(engine.lastPicture)
        assertEquals(PhonePhotos.CANNOT_SEE, c.state.value.notice)
    }
}
