package com.jarvis.client.localai

import com.jarvis.client.phonemodel.TestOutcome
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.async
import kotlinx.coroutines.cancel
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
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
import java.util.concurrent.TimeUnit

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
        made: MutableList<FakeLocalEngine> = mutableListOf(),
        chat: () -> String = { "one chat" },
    ): PhoneFallback {
        val flags = MapFlags().also { it.values[LocalAiSettings.KEY_ENABLED] = on }
        val s = store(withModel)
        return PhoneFallback(
            newController = {
                LocalAiController(
                    engineFactory = { engine.also { made += it } },
                    store = s,
                    tier = DeviceTiers.of(12L * DeviceTiers.GIB, 512, 8),
                    settings = LocalAiSettings(flags),
                    dispatcher = Dispatchers.Default,
                )
            },
            scope = scope,
            chat = chat,
        )
    }

    private suspend fun waitFor(what: String, ready: () -> Boolean) {
        repeat(500) {
            if (ready()) return
            delay(10)
        }
        throw AssertionError("never happened: $what")
    }

    /** Cancels an answer once [started], and returns how long the cancel took. */
    private suspend fun cancelOnce(f: PhoneFallback, scope: CoroutineScope, started: () -> Boolean): Long {
        val asking = scope.launch { f.answer("the first question, no longer wanted") }
        waitFor("the engine starts") { started() }
        val from = System.nanoTime()
        asking.cancelAndJoin()
        return (System.nanoTime() - from) / 1_000_000L
    }

    @Test
    fun aCancelledAnswerStopsTheModelAndTheNextQuestionIsAnswered() = runBlocking {
        val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
        val made = mutableListOf<FakeLocalEngine>()
        // Ten seconds of writing if nothing stops it.
        val engine = FakeLocalEngine(pieces = List(100) { " word" }, emitDelayMillis = 100L)
        val f = fallback(on = true, engine = engine, scope = scope, made = made)
        try {
            val took = cancelOnce(f, scope) { engine.generateCalls == 1 }
            assertTrue("the model kept writing for $took ms", took < 3_000L)
            val next = scope.async { f.answer("the second question") }
            waitFor("the next question reaches the model") { engine.generateCalls == 2 }
            assertFalse("the cancelled question stayed in the memory", engine.lastPrompt!!.contains("no longer wanted"))
            assertEquals("a second model was loaded", 1, made.size)
            next.cancelAndJoin()
            f.release()
            assertTrue("the model was never freed", engine.destroyed.await(5, TimeUnit.SECONDS))
        } finally {
            scope.cancel()
        }
    }

    @Test
    fun anAnswerCancelledWhileTheModelLoadsFreesItAndTheNextOneWorks() = runBlocking {
        val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
        val engine = FakeLocalEngine(loadDelayMillis = 300L)
        val f = fallback(on = true, engine = engine, scope = scope)
        try {
            cancelOnce(f, scope) { engine.loadCalls == 1 }
            assertTrue("the half-wanted model stayed loaded", engine.destroyed.await(5, TimeUnit.SECONDS))
            assertEquals(PhoneFallbackWords.PREFIX + "Hello from the phone.", f.answer("the second question"))
        } finally {
            f.release()
            scope.cancel()
        }
    }

    @Test
    fun aNewChatStartsWithNothingFromTheOneBefore() = runBlocking {
        val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
        val engine = FakeLocalEngine()
        var chat = "incognito"
        val f = fallback(on = true, engine = engine, scope = scope, chat = { chat })
        try {
            f.answer("my secret is a purple giraffe")
            f.answer("and what else?")
            assertTrue("the same chat is remembered", engine.lastPrompt!!.contains("giraffe"))
            chat = "ordinary"
            f.answer("what is two plus two?")
            assertFalse("the other chat's words came along", engine.lastPrompt!!.contains("giraffe"))
            assertEquals("the model itself stays loaded", 1, engine.loadCalls)
        } finally {
            f.release()
            scope.cancel()
        }
    }

    @Test
    fun leavingAChatForgetsItAtOnce() = runBlocking {
        val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
        val engine = FakeLocalEngine()
        // The chat's id does not change here, so only [PhoneFallback.forget] can clear it.
        val f = fallback(on = true, engine = engine, scope = scope)
        try {
            f.answer("my secret is a purple giraffe")
            f.forget()?.join()
            f.answer("what is two plus two?")
            assertFalse(engine.lastPrompt!!.contains("giraffe"))
        } finally {
            f.release()
            scope.cancel()
        }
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
