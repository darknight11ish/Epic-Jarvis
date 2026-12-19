package com.jarvis.client.localai

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Option 3 of the owner's on-phone model picks (2026-12-18): Google's
 * LiteRT-LM beside llama.cpp. A `.litertlm` file goes to Google's engine,
 * every `.gguf` file to llama.cpp exactly as before, only one holds a model at
 * a time, and a `.litertlm` file is judged by its size.
 */
class PhoneEngineTest {

    /** A stand-in engine that records what it was asked. */
    private class Recorder(override val formatsChatItself: Boolean, val tag: String) : LocalEngine {
        val calls = mutableListOf<String>()
        override val version: String get() = tag
        override fun create(): EngineResult { calls += "create"; return EngineResult.Ok }
        override fun load(modelPath: String, plan: LoadPlan): EngineResult { calls += "load $modelPath"; return EngineResult.Ok }
        override fun generate(
            prompt: String, maxTokens: Int, temperature: Float, onToken: (String) -> Unit, stopped: () -> Boolean,
        ): GenerationResult { calls += "generate"; return GenerationResult.Done("$tag:$prompt", null, false) }
        override fun generateChat(
            system: String, history: List<LocalAiPrompt.Turn>, message: String, maxTokens: Int, temperature: Float,
            onToken: (String) -> Unit, stopped: () -> Boolean,
        ): GenerationResult { calls += "chat ${history.size} $message"; return GenerationResult.Done("$tag:$message", null, false) }
        override fun stats(): EngineStats? = null
        override fun unload() { calls += "unload" }
        override fun destroy() { calls += "destroy" }
    }

    private val plan = LoadPlan(threads = 4, contextTokens = 4096, maxTokens = 256)

    @Test
    fun aLitertlmFileGoesToGooglesEngineAndAGgufFileToLlamaCpp() {
        val llama = Recorder(formatsChatItself = false, tag = "llama")
        val litert = Recorder(formatsChatItself = true, tag = "litert")
        val phone = PhoneEngine(llama, litert)
        assertEquals(EngineResult.Ok, phone.create())
        assertTrue("nothing starts before a file says which", llama.calls.isEmpty() && litert.calls.isEmpty())

        phone.load("/m/gemma-4-E2B-it.litertlm", plan)
        assertEquals(listOf("create", "load /m/gemma-4-E2B-it.litertlm"), litert.calls)
        assertTrue(phone.formatsChatItself)
        assertEquals("litert", phone.version)

        phone.load("/m/LFM2.5-2.6B-Q4_K_M.gguf", plan)
        assertTrue("the other engine lets go first", litert.calls.contains("destroy"))
        assertEquals(listOf("create", "load /m/LFM2.5-2.6B-Q4_K_M.gguf"), llama.calls)
        assertFalse(phone.formatsChatItself)
    }

    @Test
    fun theUpperCaseExtensionCountsToo() {
        assertTrue(PhoneEngine.isLiteRt("/m/MODEL.LITERTLM"))
        assertFalse(PhoneEngine.isLiteRt("/m/model.gguf"))
        assertFalse(PhoneEngine.isLiteRt("/m/model.litertlm.gguf"))
    }

    @Test
    fun withNothingLoadedEveryAnswerSaysLoadFirst() {
        val phone = PhoneEngine(Recorder(false, "a"), Recorder(true, "b"))
        assertTrue(phone.generate("hi", 10, 0.7f, {}, { false }) is GenerationResult.NotReady)
        assertTrue(phone.generateChat("s", emptyList(), "hi", 10, 0.7f, {}, { false }) is GenerationResult.NotReady)
    }

    @Test
    fun aPlainEngineRefusesAChat() {
        val plain = object : LocalEngine by Recorder(false, "x") {}
        // The interface's own default, not the recorder's: a llama-style engine never takes pieces.
        val bare = object : LocalEngine {
            override val version = ""
            override fun create() = EngineResult.Ok
            override fun load(modelPath: String, plan: LoadPlan) = EngineResult.Ok
            override fun generate(prompt: String, maxTokens: Int, temperature: Float, onToken: (String) -> Unit, stopped: () -> Boolean) =
                GenerationResult.Done("", null, false)
            override fun stats(): EngineStats? = null
            override fun unload() {}
            override fun destroy() {}
        }
        assertFalse(bare.formatsChatItself)
        assertTrue(bare.generateChat("s", emptyList(), "m", 1, 0f, {}, { false }) is GenerationResult.NotReady)
        assertFalse(plain.formatsChatItself)
    }

    @Test
    fun aLitertlmFileIsJudgedByItsSize() {
        val eight = DeviceTiers.of(totalRamBytes = 8 * DeviceTiers.GIB, memoryClassMb = 256, cores = 8)
        val gemma = eight.verdictForLiteRt(2_588_147_712L)
        assertTrue(gemma.words, gemma.fits)
        assertTrue(gemma.words.contains("Google's engine"))
        assertEquals(4096, (gemma as DeviceTiers.ModelVerdict.Fits).contextTokens)
        val four = DeviceTiers.of(totalRamBytes = 4 * DeviceTiers.GIB, memoryClassMb = 256, cores = 8)
        assertFalse(four.verdictForLiteRt(2_588_147_712L).fits)
        assertFalse(eight.verdictForLiteRt(0L).fits)
    }

    @Test
    fun theStoreAcceptsBothKindsAndNothingElse() {
        assertEquals("gemma-4-E2B-it.litertlm", ModelStore.modelName("gemma-4-E2B-it.litertlm"))
        assertEquals("a.gguf", ModelStore.modelName("a.gguf"))
        assertEquals(null, ModelStore.modelName("a.task"))
        assertTrue(ModelStore.NOT_A_MODEL_WORDS.contains(".gguf or .litertlm"))
    }

    @Test
    fun theWordsSayWhichChipRan() {
        assertEquals("LiteRT-LM (graphics chip)", LiteRtWords.version("GPU"))
        assertEquals("LiteRT-LM (processor)", LiteRtWords.version("CPU"))
        assertTrue(LiteRtWords.loadFailed(null).endsWith("processor."))
    }
}
