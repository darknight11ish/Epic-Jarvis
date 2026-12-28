package com.jarvis.client.localai

import com.jarvis.client.phonemodel.TestOutcome
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.ByteArrayInputStream
import java.io.File

/**
 * The phone answering for itself when the PC is unreachable: only when Local
 * AI is already on, only for the failure kinds that mean "PC unreachable",
 * labelled, told it has no tools, and nothing loaded when it is off.
 */
class PhoneFallbackTest {

    @get:Rule
    val temporary = TemporaryFolder()

    private class MapFlags : LocalAiFlagStore {
        val values = mutableMapOf<String, Boolean>()
        override fun readBoolean(key: String, fallback: Boolean) = values[key] ?: fallback
        override fun writeBoolean(key: String, value: Boolean) {
            values[key] = value
        }
    }

    private fun store(withModel: Boolean): ModelStore {
        val store = ModelStore(File(temporary.root, "models"), freeSpace = { 10L shl 30 }, minFreeBytes = 0L)
        if (withModel) {
            val bytes = javaClass.getResourceAsStream("/gguf/qwen2-valid.gguf")!!.readBytes()
            check(store.import("small.gguf", bytes.size.toLong(), ByteArrayInputStream(bytes)) is ModelStore.ImportResult.Ok)
        }
        return store
    }

    private fun fallback(
        on: Boolean,
        withModel: Boolean = true,
        engine: FakeLocalEngine = FakeLocalEngine(),
        scope: CoroutineScope,
    ): PhoneFallback {
        val flags = MapFlags().also { it.values[LocalAiSettings.KEY_ENABLED] = on }
        val s = store(withModel)
        return PhoneFallback(
            newController = {
                LocalAiController(
                    engineFactory = { engine },
                    store = s,
                    tier = DeviceTiers.of(12L * DeviceTiers.GIB, 512, 8),
                    settings = LocalAiSettings(flags),
                    dispatcher = Dispatchers.Default,
                )
            },
            scope = scope,
        )
    }

    @Test
    fun onlyAnUnreachablePcWithLocalAiOnQualifies() {
        for (kind in listOf("pc_unreachable", "jarvis_not_running", "name_not_found", "device_offline", "connection_dropped")) {
            assertTrue(kind, PhoneFallbackPolicy.eligible(kind, true, false, false))
            assertFalse("off must never qualify: $kind", PhoneFallbackPolicy.eligible(kind, false, false, false))
        }
        assertFalse(PhoneFallbackPolicy.eligible("token_rejected", true, false, false))
        assertFalse(PhoneFallbackPolicy.eligible(null, true, false, false))
        assertFalse("a photo needs the PC", PhoneFallbackPolicy.eligible("pc_unreachable", true, true, false))
        assertFalse("a file needs the PC", PhoneFallbackPolicy.eligible("pc_unreachable", true, false, true))
    }

    @Test
    fun theAnswerIsLabelledAndTheSystemPromptAdmitsNoTools() = runBlocking {
        val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
        val engine = FakeLocalEngine()
        val f = fallback(on = true, engine = engine, scope = scope)
        try {
            val answer = f.answer("what is two plus two?")
            assertEquals(PhoneFallbackWords.PREFIX + "Hello from the phone.", answer)
            assertEquals(1, engine.loadCalls)
            assertTrue(PhoneFallbackWords.PREFIX.contains("no memory, files or tools"))
            assertTrue(PhoneFallbackWords.SYSTEM.contains("never claim you did it"))
        } finally {
            f.release()
            scope.cancel()
        }
    }

    @Test
    fun withLocalAiOffNothingIsLoaded() = runBlocking {
        val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
        val engine = FakeLocalEngine()
        val f = fallback(on = false, engine = engine, scope = scope)
        try {
            assertNull(f.answer("hi"))
            assertEquals(0, engine.createCalls)
            assertEquals(0, engine.loadCalls)
        } finally {
            scope.cancel()
        }
    }

    @Test
    fun noModelOnThePhoneMeansNoAnswerAndNoEngineLoad() = runBlocking {
        val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
        val engine = FakeLocalEngine()
        val f = fallback(on = true, withModel = false, engine = engine, scope = scope)
        try {
            assertNull(f.answer("hi"))
            assertEquals(0, engine.loadCalls)
        } finally {
            scope.cancel()
        }
    }

    @Test
    fun aSpeedTestLoadsTheNamedModelAndReportsIt() = runBlocking {
        val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
        val engine = FakeLocalEngine()
        val f = fallback(on = true, engine = engine, scope = scope)
        try {
            val outcome = f.speedTest("small.gguf")
            assertTrue(outcome.toString(), outcome is TestOutcome.Ok)
            assertEquals("small.gguf", (outcome as TestOutcome.Ok).result.modelName)
            assertEquals(1, engine.loadCalls)
        } finally {
            f.release()
            scope.cancel()
        }
    }
}
