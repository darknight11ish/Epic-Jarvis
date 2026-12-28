package com.jarvis.client.localai

import java.util.Locale

/**
 * The one engine the Local AI screen and the phone's backup talk to: it hands
 * a `.litertlm` file to Google's LiteRT-LM ([LiteRtEngine]) and every `.gguf`
 * file to llama.cpp ([LlamaEngine]), exactly as before (2026-12-19, option 3
 * of the owner's on-phone model picks). Only one of the two holds a model at
 * a time: loading a file of the other kind frees the first.
 *
 * Pure Kotlin over two [LocalEngine]s, so `PhoneEngineTest` drives it with
 * fakes.
 */
class PhoneEngine(
    private val llama: LocalEngine,
    private val litert: LocalEngine,
) : LocalEngine {

    private var current: LocalEngine? = null

    override val version: String get() = current?.version.orEmpty()

    override val formatsChatItself: Boolean get() = current?.formatsChatItself == true

    /** Nothing is started until a file says which engine it needs. */
    override fun create(): EngineResult = EngineResult.Ok

    override fun load(modelPath: String, plan: LoadPlan): EngineResult {
        val wanted = if (isLiteRt(modelPath)) litert else llama
        val previous = current
        if (previous != null && previous !== wanted) {
            runCatching { previous.destroy() }
        }
        current = wanted
        val made = wanted.create()
        if (made is EngineResult.Failed) return made
        return wanted.load(modelPath, plan)
    }

    override fun generate(
        prompt: String,
        maxTokens: Int,
        temperature: Float,
        onToken: (String) -> Unit,
        stopped: () -> Boolean,
    ): GenerationResult = current?.generate(prompt, maxTokens, temperature, onToken, stopped)
        ?: GenerationResult.NotReady(LiteRtWords.NO_MODEL)

    override fun generateChat(
        system: String,
        history: List<LocalAiPrompt.Turn>,
        message: String,
        maxTokens: Int,
        temperature: Float,
        onToken: (String) -> Unit,
        stopped: () -> Boolean,
    ): GenerationResult = current?.generateChat(system, history, message, maxTokens, temperature, onToken, stopped)
        ?: GenerationResult.NotReady(LiteRtWords.NO_MODEL)

    override fun generateWithPicture(
        system: String,
        history: List<LocalAiPrompt.Turn>,
        message: String,
        picture: ByteArray,
        maxTokens: Int,
        temperature: Float,
        onToken: (String) -> Unit,
        stopped: () -> Boolean,
    ): GenerationResult = current?.generateWithPicture(
        system, history, message, picture, maxTokens, temperature, onToken, stopped,
    ) ?: GenerationResult.NotReady(LiteRtWords.NO_MODEL)

    override fun stats(): EngineStats? = current?.stats()

    override fun unload() {
        current?.unload()
    }

    override fun destroy() {
        runCatching { llama.destroy() }
        runCatching { litert.destroy() }
        current = null
    }

    companion object {
        /** True for a file Google's engine reads; everything else goes to llama.cpp. */
        fun isLiteRt(path: String): Boolean =
            path.lowercase(Locale.ROOT).endsWith(ModelStore.LITERT_EXTENSION)
    }
}
