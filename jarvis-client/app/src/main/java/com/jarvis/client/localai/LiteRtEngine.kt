package com.jarvis.client.localai

import com.google.ai.edge.litertlm.Backend
import com.google.ai.edge.litertlm.Content
import com.google.ai.edge.litertlm.Contents
import com.google.ai.edge.litertlm.Conversation
import com.google.ai.edge.litertlm.ConversationConfig
import com.google.ai.edge.litertlm.Engine
import com.google.ai.edge.litertlm.EngineConfig
import com.google.ai.edge.litertlm.Message
import com.google.ai.edge.litertlm.MessageCallback
import com.google.ai.edge.litertlm.SamplerConfig
import java.io.File
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicReference

/**
 * Google's LiteRT-LM engine for `.litertlm` model files - Gemma 4 E2B above
 * all (the owner's pick of 2026-12-18, option 3: "add Google's Gemma 4
 * engine"). Apache 2.0, from `com.google.ai.edge.litertlm:litertlm-android`.
 *
 * It runs beside [LlamaEngine], never instead of it: [PhoneEngine] picks this
 * one only for a `.litertlm` file. Like the llama.cpp engine it runs on the
 * phone only and opens no network connection; a model arrives the same two
 * ways (picked on the phone, or from a link the owner pastes or a suggestion
 * they tap).
 *
 * Unlike llama.cpp, LiteRT-LM formats the chat itself from the model file, so
 * [formatsChatItself] is true and the controller hands it the pieces.
 *
 * The phone's graphics chip is tried first, the processor if that fails (the
 * same order AndroLLM uses). Google lists GPU speeds for newer phones only;
 * on the owner's Snapdragon 8+ Gen 1 (Adreno 730) the GPU path is unproven,
 * which is why a failed GPU start falls back rather than failing.
 *
 * Nothing here is reached by a JVM test: the library needs Android. The
 * choice of engine and the words are tested in `PhoneEngineTest`.
 */
class LiteRtEngine(
    /** A folder LiteRT-LM may write its cache to (speeds up a second load), or null. */
    private val cacheDir: String?,
) : LocalEngine {

    private var engine: Engine? = null
    private var lastStats: EngineStats? = null
    private val running = AtomicReference<Conversation?>(null)

    override var version: String = ""
        private set

    /** "GPU" or "CPU" once a model is loaded, for the screen and the speed test. */
    var backendUsed: String? = null
        private set

    override val formatsChatItself: Boolean get() = true

    override fun create(): EngineResult = EngineResult.Ok

    override fun load(modelPath: String, plan: LoadPlan): EngineResult {
        if (modelPath.isBlank()) return EngineResult.Failed(LiteRtWords.NO_FILE)
        unload()
        // One folder per model, so deleting the model can delete what LiteRT
        // wrote for it (2026-12-26: those files used to stay behind).
        val modelCache = cacheDir?.let { base -> cacheFolder(base, modelPath).apply { mkdirs() }.path }
        var lastFailure: Throwable? = null
        // A photo takes a few hundred tokens of its own, so a model loaded to
        // look at one gets a bigger window.
        val minTokens = if (plan.pictures) PICTURE_MIN_TOKENS else MIN_TOKENS
        for (backend in listOf<Backend>(Backend.GPU(), Backend.CPU(threadCount = plan.threads.coerceAtLeast(1)))) {
            val made = Engine(
                EngineConfig(
                    modelPath = modelPath,
                    backend = backend,
                    // The picture part runs where the rest does.
                    visionBackend = if (plan.pictures) backend else null,
                    maxNumTokens = plan.contextTokens.coerceAtLeast(minTokens),
                    cacheDir = modelCache,
                ),
            )
            try {
                made.initialize()
                engine = made
                backendUsed = backend.name
                version = LiteRtWords.version(backend.name)
                lastStats = null
                return EngineResult.Ok
            } catch (failure: Throwable) {
                lastFailure = failure
                runCatching { made.close() }
            }
        }
        backendUsed = null
        return EngineResult.Failed(LiteRtWords.loadFailed(lastFailure))
    }

    override fun generate(
        prompt: String,
        maxTokens: Int,
        temperature: Float,
        onToken: (String) -> Unit,
        stopped: () -> Boolean,
    ): GenerationResult = generateChat(LocalAiPrompt.SYSTEM, emptyList(), prompt, maxTokens, temperature, onToken, stopped)

    override fun generateChat(
        system: String,
        history: List<LocalAiPrompt.Turn>,
        message: String,
        maxTokens: Int,
        temperature: Float,
        onToken: (String) -> Unit,
        stopped: () -> Boolean,
    ): GenerationResult = converse(system, history, Message.user(message), maxTokens, temperature, onToken, stopped)

    override fun generateWithPicture(
        system: String,
        history: List<LocalAiPrompt.Turn>,
        message: String,
        picture: ByteArray,
        maxTokens: Int,
        temperature: Float,
        onToken: (String) -> Unit,
        stopped: () -> Boolean,
    ): GenerationResult = converse(
        system,
        history,
        Message.user(Contents.of(Content.ImageBytes(picture), Content.Text(message))),
        maxTokens,
        temperature,
        onToken,
        stopped,
    )

    private fun converse(
        system: String,
        history: List<LocalAiPrompt.Turn>,
        asked: Message,
        maxTokens: Int,
        temperature: Float,
        onToken: (String) -> Unit,
        stopped: () -> Boolean,
    ): GenerationResult {
        val loaded = engine ?: return GenerationResult.NotReady(LiteRtWords.NO_MODEL)
        val conversation = try {
            loaded.createConversation(
                ConversationConfig(
                    systemInstruction = Contents.of(system),
                    initialMessages = history.map { turn ->
                        if (turn.role == LocalAiPrompt.Role.USER) Message.user(turn.text) else Message.model(turn.text)
                    },
                    samplerConfig = SamplerConfig(topK = TOP_K, topP = TOP_P, temperature = temperature.toDouble()),
                ),
            )
        } catch (failure: Throwable) {
            return GenerationResult.Failed(LiteRtWords.couldNotAnswer(failure))
        }
        running.set(conversation)
        val text = StringBuilder()
        val pieces = intArrayOf(0)
        val done = CountDownLatch(1)
        val error = AtomicReference<Throwable?>(null)
        val startedAt = System.nanoTime()
        lastStats = null
        try {
            conversation.sendMessageAsync(
                asked,
                object : MessageCallback {
                    override fun onMessage(message: Message) {
                        val piece = message.toString()
                        if (piece.isEmpty()) return
                        text.append(piece)
                        pieces[0]++
                        onToken(piece)
                    }

                    override fun onDone() = done.countDown()

                    override fun onError(throwable: Throwable) {
                        error.set(throwable)
                        done.countDown()
                    }
                },
            )
            // The reply cap and the owner's Stop are checked while the model
            // writes; either cancels it, and the words so far are kept.
            while (!done.await(POLL_MILLIS, TimeUnit.MILLISECONDS)) {
                if (stopped() || pieces[0] >= maxTokens.coerceAtLeast(1)) {
                    runCatching { conversation.cancelProcess() }
                    done.await(CANCEL_WAIT_MILLIS, TimeUnit.MILLISECONDS)
                    break
                }
            }
        } catch (failure: Throwable) {
            return GenerationResult.Failed(LiteRtWords.couldNotAnswer(failure))
        } finally {
            running.set(null)
            runCatching { conversation.close() }
        }
        val failure = error.get()
        if (failure != null && text.isEmpty() && failure !is java.util.concurrent.CancellationException) {
            return GenerationResult.Failed(LiteRtWords.couldNotAnswer(failure))
        }
        // LiteRT-LM streams pieces, not counted tokens, so the speed is in
        // pieces per second: close to tokens, and labelled the same way.
        val stats = EngineStats(
            promptTokens = 0L,
            generatedTokens = pieces[0].toLong(),
            generateMillis = (System.nanoTime() - startedAt) / 1_000_000L,
        )
        lastStats = stats
        return GenerationResult.Done(text = text.toString(), stats = stats, stoppedAtTimeLimit = stopped())
    }

    override fun stats(): EngineStats? = lastStats

    override fun unload() {
        running.getAndSet(null)?.let { runCatching { it.cancelProcess() } }
        engine?.let { runCatching { it.close() } }
        engine = null
        backendUsed = null
        lastStats = null
    }

    override fun destroy() {
        unload()
        version = ""
    }

    companion object {
        private const val MIN_TOKENS = 1024
        private const val PICTURE_MIN_TOKENS = 2048
        private const val TOP_K = 40
        private const val TOP_P = 0.95

        /** Where LiteRT-LM keeps what it works out for one model file. */
        fun cacheFolder(base: String, model: String): File = File(File(base, "litert"), File(model).name)

        /** The model was deleted: delete its working files. Only ever its own folder. */
        fun clearCache(base: String, model: String) {
            val name = File(model).name
            if (name.isBlank() || name == "." || name == "..") return
            cacheFolder(base, name).deleteRecursively()
        }
        private const val POLL_MILLIS = 100L
        private const val CANCEL_WAIT_MILLIS = 5_000L
    }
}
