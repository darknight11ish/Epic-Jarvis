package com.jarvis.client.localai

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.ByteArrayInputStream
import java.io.File
import java.util.concurrent.atomic.AtomicLong

/** The speed test: what it measures, what it keeps, and what it refuses. */
class BenchmarkTest {

    @get:Rule
    val temporary = TemporaryFolder()

    private class MapFlags : LocalAiFlagStore {
        val values = mutableMapOf<String, Boolean>()
        override fun readBoolean(key: String, fallback: Boolean): Boolean = values[key] ?: fallback
        override fun writeBoolean(key: String, value: Boolean) {
            values[key] = value
        }
    }

    private fun store(): ModelStore {
        val bytes = javaClass.getResourceAsStream("/gguf/qwen2-valid.gguf")!!.readBytes()
        val store = ModelStore(File(temporary.root, "models"), { 10L shl 30 }, 0L)
        if (store.find("small.gguf") == null) {
            check(store.import("small.gguf", bytes.size.toLong(), ByteArrayInputStream(bytes)) is ModelStore.ImportResult.Ok)
        }
        return store
    }

    private val stopwatch = AtomicLong(0L)
    private val memoryNow = AtomicLong(100L shl 20)

    private fun controller(
        engine: FakeLocalEngine = FakeLocalEngine(),
        history: BenchmarkHistory = BenchmarkHistory(InMemoryBenchmarkFile()),
    ) = LocalAiController(
        engineFactory = { engine },
        store = store(),
        tier = DeviceTiers.of(12L * DeviceTiers.GIB, 512, 8),
        settings = LocalAiSettings(MapFlags()),
        dispatcher = Dispatchers.Default,
        history = history,
        memory = MemoryProbe { memoryNow.get() },
        stopwatchMillis = { stopwatch.get() },
        wallClockMillis = { 1_700_000_000_000L },
    )

    @Test
    fun aTestRecordsSpeedLoadTimeAndMemory() = runBlocking {
        val engine = FakeLocalEngine(stats = EngineStats(12, 40, 2_000), loadDelayMillis = 1)
        val c = controller(engine)
        try {
            c.setSwitch(true)
            memoryNow.set(100L shl 20)
            c.load("small.gguf")
            stopwatch.set(0L)
            memoryNow.set(900L shl 20)
            c.runBenchmark()

            val entry = c.state.value.benchmarks.single()
            assertEquals("small.gguf", entry.modelName)
            assertEquals(20.0, entry.tokensPerSecond!!, 0.001)
            assertNotNull(entry.loadMillis)
            assertEquals(800L shl 20, entry.memoryBytes)
            assertEquals(EngineState.READY, c.state.value.engine)
            assertFalse(c.state.value.benchmarking)
            assertTrue(engine.lastPrompt!!.contains(BenchmarkWords.PROMPT))
        } finally {
            c.close()
        }
    }

    @Test
    fun aTestRefusesWithoutALoadedModelAndRunsNothing() = runBlocking {
        val engine = FakeLocalEngine()
        val c = controller(engine)
        try {
            c.setSwitch(true)
            c.runBenchmark()
            assertEquals(0, engine.generateCalls)
            assertEquals(BenchmarkWords.LOAD_FIRST, c.state.value.notice)
            assertTrue(c.state.value.benchmarks.isEmpty())
        } finally {
            c.close()
        }
    }

    @Test
    fun aSwitchedOffScreenRunsNothing() = runBlocking {
        val engine = FakeLocalEngine()
        val c = controller(engine)
        try {
            c.runBenchmark()
            assertEquals(0, engine.createCalls)
            assertEquals(0, engine.generateCalls)
        } finally {
            c.close()
        }
    }

    @Test
    fun anUnreportedSpeedIsSavedAsNotMeasuredNotInvented() = runBlocking {
        val c = controller(FakeLocalEngine(stats = null))
        try {
            c.setSwitch(true)
            c.load("small.gguf")
            c.runBenchmark()
            val entry = c.state.value.benchmarks.single()
            assertNull(entry.tokensPerSecond)
            assertTrue(BenchmarkWords.summary(entry).contains(BenchmarkWords.NOT_MEASURED))
        } finally {
            c.close()
        }
    }

    @Test
    fun historySurvivesAReopenAndKeepsNoChatText() = runBlocking {
        val file = InMemoryBenchmarkFile()
        val first = controller(history = BenchmarkHistory(file))
        try {
            first.setSwitch(true)
            first.load("small.gguf")
            first.runBenchmark()
        } finally {
            first.close()
        }
        val saved = file.read()!!
        assertFalse(saved.contains(BenchmarkWords.PROMPT))
        assertFalse(saved.contains("phone."))

        val second = controller(history = BenchmarkHistory(file))
        try {
            second.setSwitch(true)
            assertEquals(1, second.state.value.benchmarks.size)
            second.clearBenchmarks()
            assertTrue(second.state.value.benchmarks.isEmpty())
            assertTrue(BenchmarkHistory(file).all().isEmpty())
        } finally {
            second.close()
        }
    }

    @Test
    fun historyIsCappedNewestFirstAndSurvivesGarbage() {
        val file = InMemoryBenchmarkFile()
        val history = BenchmarkHistory(file)
        repeat(BenchmarkHistory.MAX_ENTRIES + 5) { n ->
            history.add(sample(n.toLong()))
        }
        val all = history.all()
        assertEquals(BenchmarkHistory.MAX_ENTRIES, all.size)
        assertEquals((BenchmarkHistory.MAX_ENTRIES + 4).toLong(), all.first().atMillis)

        file.write("not json at all")
        assertTrue(history.all().isEmpty())
        assertEquals(1, history.add(sample(1L)).size)
    }

    @Test
    fun theScreenAndStoreAddNoNetworkPath() {
        var dir: File? = File(System.getProperty("user.dir") ?: ".").absoluteFile
        while (dir != null && !File(dir, "jarvis-client/app/src/main/java/com/jarvis/client/localai").isDirectory) {
            dir = dir.parentFile
        }
        val src = File(requireNotNull(dir), "jarvis-client/app/src/main/java/com/jarvis/client/localai")
        for (name in listOf("LocalAiBenchmark.kt", "BenchmarkAndroid.kt")) {
            val text = File(src, name).readText()
            assertFalse("$name must not touch the network", Regex("java\\.net|okhttp|HttpURLConnection|Retrofit", RegexOption.IGNORE_CASE).containsMatchIn(text))
        }
    }

    private fun sample(at: Long) = BenchmarkResult(
        atMillis = at, modelName = "m.gguf", quant = "Q4_0", modelBytes = 1, engineVersion = "e",
        threads = 4, contextTokens = 4096, loadMillis = 1, promptTokens = 1, generatedTokens = 1,
        generateMillis = 1, memoryBytes = 1, stoppedAtTimeLimit = false,
    )
}
