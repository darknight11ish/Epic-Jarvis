package com.jarvis.client.localai

import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.InputStream
import java.util.concurrent.atomic.AtomicBoolean

/** One model as the screen shows it: the file, what it is, and whether it fits. */
data class LocalAiModel(
    val name: String,
    val file: java.io.File,
    val bytes: Long,
    val info: GgufInfo?,
    val quant: String?,
    val quantFromName: Boolean,
    val verdict: DeviceTiers.ModelVerdict,
)

/** One line of the on-device chat. */
data class ChatLine(
    val from: From,
    val text: String,
    /** The native side's measured speed for this reply, or null when it reported none. */
    val tokensPerSecond: Double? = null,
    /** True when the 180-second cap ended this reply. */
    val stoppedAtTimeLimit: Boolean = false,
    /** The fixed warning under an answer to a risky question (offline/PhoneSure.kt), or "". Never sent to the model. */
    val warning: String = "",
) {
    enum class From { YOU, PHONE }
}

/** Everything the Local AI screen draws, in one immutable value. */
data class LocalAiState(
    val switchOn: Boolean = LocalAiSettings.DEFAULT_ENABLED,
    val engine: EngineState = EngineState.OFF,
    val models: List<LocalAiModel> = emptyList(),
    val loadedModel: String? = null,
    /** The loaded model was loaded so it can also look at a photo. */
    val picturesReady: Boolean = false,
    /** A copy, a load or a reply is running: the screen disables what would collide. */
    val busy: Boolean = false,
    val importName: String? = null,
    val importCopied: Long = 0L,
    val importTotal: Long? = null,
    val notice: String? = null,
    val noticeIsProblem: Boolean = false,
    val lines: List<ChatLine> = emptyList(),
    /** The answer as it arrives, before it becomes a [ChatLine]. */
    val streamingText: String = "",
    val generating: Boolean = false,
    /** Past speed tests, newest first. Phone-only. */
    val benchmarks: List<BenchmarkResult> = emptyList(),
    /** A speed test is running right now. */
    val benchmarking: Boolean = false,
)

/**
 * The Local AI screen's state machine: switch, models, engine, chat.
 *
 * ## What it refuses to do
 *
 * - It never creates an engine while the switch is off, and turning the
 *   switch on does **not** create one either. The first `Load` tap does. That
 *   is the difference between "the owner turned a screen on" and "this phone
 *   started a native engine".
 * - It never loads a model the tier verdict refused. The words are shown
 *   instead, so a tap cannot push the phone into an out-of-memory kill.
 * - It never loads or downloads anything by itself: there is no download
 *   path at all, and `load` is only ever called from a button.
 * - It never lets a generation run past the policy's hard cap: a watchdog
 *   sets the stop flag at [LocalEnginePolicy.hardCapMillis], and the native
 *   loop polls it at every token.
 *
 * ## Why every heavy call goes through a dispatcher
 *
 * `create`, `load`, `generate`, `destroy`, the model list and a file copy are
 * all blocking. They run on [dispatcher] (IO in the app, unconfined in tests),
 * so the UI thread only ever updates state.
 *
 * The controller is plain Kotlin: no Android, no Compose. `LocalAiScreen` owns
 * one, calls [refreshModels] on open, [tick] about twice a second, and
 * [close] when it leaves. `LocalAiControllerTest` drives the same methods with
 * a fake engine and a hand-moved clock.
 */
class LocalAiController(
    private val engineFactory: () -> LocalEngine,
    private val store: ModelStore,
    val tier: DeviceTiers.Tier,
    private val settings: LocalAiSettings,
    private val policy: LocalEnginePolicy = LocalEnginePolicy(),
    private val dispatcher: CoroutineDispatcher = Dispatchers.IO,
    private val temperature: Float = DEFAULT_TEMPERATURE,
    private val history: BenchmarkHistory = BenchmarkHistory(InMemoryBenchmarkFile()),
    private val memory: MemoryProbe = MemoryProbe { 0L },
    private val stopwatchMillis: () -> Long = { System.nanoTime() / 1_000_000L },
    private val wallClockMillis: () -> Long = { System.currentTimeMillis() },
    /** The owner's chosen personality, as last heard from the PC; null for plain Atlas. */
    private val persona: () -> LocalPersona? = { null },
    /** Told a model's file name once it is deleted, so its working files can go too. */
    private val onModelDeleted: (String) -> Unit = {},
    /** Android says memory is running out, and the owner lets Atlas free the model then. */
    private val lowMemory: () -> Boolean = { false },
) {

    /** How the last successful load went, for the speed test to report. */
    private var lastLoad: LoadMeasure? = null

    private class LoadMeasure(
        val name: String,
        val millis: Long,
        val memoryBefore: Long,
        val threads: Int,
        val contextTokens: Int,
    )

    private val _state = MutableStateFlow(LocalAiState(switchOn = settings.enabled))

    val state: StateFlow<LocalAiState> = _state.asStateFlow()

    private var engine: LocalEngine? = null

    /**
     * Owns the one-off `destroy()` calls. `close()` runs on the Compose main
     * thread when the screen leaves, and freeing a loaded multi-gigabyte model
     * there would stall the frame; so the handle is handed to this scope and
     * freed on [dispatcher]. A supervisor job keeps one failed free from
     * cancelling the scope.
     */
    private val engineScope = CoroutineScope(SupervisorJob() + dispatcher)

    private var stopRequested = AtomicBoolean(false)

    /** A close that arrived while a reply was still running. */
    private var closeDeferred = false

    @Volatile
    private var closed = false

    /** The reply budget for this phone: the tier's recommended number of new tokens. */
    val replyBudget: Int
        get() = minOf(tier.maxTokens, tier.maxSafeTokens).coerceAtLeast(1)

    /**
     * Turns the screen's own switch on or off. OFF destroys the engine and
     * the loaded model immediately; ON only shows the controls, because no
     * model is loaded until the owner asks for one.
     */
    suspend fun setSwitch(on: Boolean) {
        if (closed) return
        if (!on && (_state.value.generating || _state.value.busy)) {
            // A load, a copy or a reply is still running. Turning the switch
            // off would destroy the handle underneath it; the screen disables
            // the toggle in this state too.
            notice(WAIT_FOR_ANSWER_WORDS, problem = true)
            return
        }
        settings.setEnabled(on)
        if (on) {
            _state.update {
                it.copy(
                    switchOn = true,
                    notice = null,
                    noticeIsProblem = false,
                    engine = if (it.engine == EngineState.UNAVAILABLE) EngineState.UNAVAILABLE else EngineState.OFF,
                )
            }
            refreshModels()
            return
        }

        val current = engine
        engine = null
        withContext(dispatcher) { current?.destroy() }
        policy.reset()
        _state.update {
            it.copy(
                switchOn = false,
                engine = EngineState.OFF,
                loadedModel = null,
                busy = false,
                importName = null,
                importCopied = 0L,
                importTotal = null,
                notice = null,
                noticeIsProblem = false,
                lines = emptyList(),
                streamingText = "",
                generating = false,
                benchmarking = false,
            )
        }
    }

    /** Re-reads the folder: names, sizes, headers and verdicts. */
    suspend fun refreshModels() {
        val models = withContext(dispatcher) {
            store.list().map { it.toLocalAiModel(tier) }
        }
        val past = withContext(dispatcher) { history.all() }
        _state.update { it.copy(models = models, benchmarks = past) }
    }

    /**
     * Copies a picked document into the models folder. [open] is called here,
     * once, so the caller can keep all Android `Uri` handling in the screen;
     * a null stream is a plain refusal, not a crash.
     */
    suspend fun importModel(
        displayName: String,
        declaredBytes: Long?,
        open: () -> InputStream?,
    ): Boolean {
        if (closed) return false
        if (!_state.value.switchOn) {
            notice(LocalAiWords.TURN_ON_FIRST, problem = true)
            return false
        }
        val input = runCatching { open() }.getOrNull()
        if (input == null) {
            notice(COULD_NOT_OPEN_WORDS, problem = true)
            return false
        }

        _state.update {
            it.copy(
                busy = true,
                notice = null,
                noticeIsProblem = false,
                importName = displayName,
                importCopied = 0L,
                importTotal = declaredBytes,
            )
        }
        val result = try {
            withContext(dispatcher) {
                store.import(displayName, declaredBytes, input) { copied, total ->
                    _state.update { state ->
                        state.copy(importCopied = copied, importTotal = total ?: state.importTotal)
                    }
                }
            }
        } catch (cancelled: CancellationException) {
            // The screen was left during the copy: a loaded model is freed here,
            // because close() saw "busy" and left that to this method.
            _state.update { it.copy(busy = false, importName = null, importCopied = 0L, importTotal = null) }
            if (closed || closeDeferred) shutdownEngine()
            throw cancelled
        }

        if (closed || closeDeferred) {
            shutdownEngine()
            return false
        }

        return when (result) {
            is ModelStore.ImportResult.Ok -> {
                refreshModels()
                _state.update {
                    it.copy(
                        busy = false,
                        importName = null,
                        importCopied = 0L,
                        importTotal = null,
                        notice = LocalAiWords.imported(result.model.name),
                        noticeIsProblem = false,
                    )
                }
                true
            }

            is ModelStore.ImportResult.Refused -> {
                _state.update {
                    it.copy(
                        busy = false,
                        importName = null,
                        importCopied = 0L,
                        importTotal = null,
                        notice = result.reason,
                        noticeIsProblem = true,
                    )
                }
                false
            }
        }
    }

    /** Deletes one model from this phone, and says so. */
    suspend fun deleteModel(name: String) {
        if (closed) return
        if (_state.value.busy || _state.value.generating) return
        if (_state.value.loadedModel == name) unload()
        val deleted = withContext(dispatcher) {
            store.delete(name).also { gone -> if (gone) runCatching { onModelDeleted(name) } }
        }
        refreshModels()
        _state.update {
            it.copy(
                notice = if (deleted) {
                    "$name was deleted from this phone."
                } else {
                    "That model could not be deleted. It may have been removed already."
                },
                noticeIsProblem = !deleted,
            )
        }
    }

    /**
     * Loads [name]. Refuses any model the tier did not accept - too big, or a
     * header it could not read - and refuses anything when the switch is off.
     * This is the only method that creates the engine.
     */
    suspend fun load(name: String, pictures: Boolean = false) {
        if (closed) return
        val current = _state.value
        if (!current.switchOn) {
            notice(LocalAiWords.TURN_ON_FIRST, problem = true)
            return
        }
        if (current.busy || current.generating) return

        val model = current.models.firstOrNull { it.name == name }
            ?: withContext(dispatcher) { store.find(name)?.toLocalAiModel(tier) }
        if (model == null) {
            notice(NOT_HERE_WORDS, problem = true)
            return
        }
        if (!model.verdict.fits) {
            // Not only TooBig: an unreadable header is Unknown with fits = false,
            // and the UI's `enabled = fits` must not be the only thing standing
            // between that file and a native load.
            val action = LocalAiWords.refusalLine(model.verdict)
            notice(
                text = if (action == null) model.verdict.words else model.verdict.words + " " + action,
                problem = true,
            )
            return
        }

        val contextTokens = (model.verdict as? DeviceTiers.ModelVerdict.Fits)
            ?.contextTokens
            ?: tier.contextTokens

        _state.update {
            it.copy(
                busy = true,
                engine = EngineState.LOADING,
                loadedModel = null,
                notice = null,
                noticeIsProblem = false,
            )
        }

        var memoryBefore = 0L
        var startedAt = 0L
        val result = try {
            memoryBefore = withContext(dispatcher) { memory.residentBytes() }
            startedAt = stopwatchMillis()
            withContext(dispatcher) {
                when (val made = ensureEngine()) {
                    is EngineResult.Failed -> made
                    EngineResult.Ok -> engine!!.load(
                        modelPath = model.file.absolutePath,
                        plan = LoadPlan(
                            threads = tier.safeThreads,
                            contextTokens = contextTokens,
                            maxTokens = replyBudget,
                            pictures = pictures && PhonePhotos.takesPictures(name),
                        ),
                    )
                }
            }
        } catch (cancelled: CancellationException) {
            // Nobody waits for this model any more. The native load has
            // returned, so its memory goes back now.
            shutdownEngine()
            throw cancelled
        }

        // The screen may have been left, or the switch flipped by a path that
        // got past the guard, while the native load was still running. Settle
        // it to OFF rather than claiming a READY engine that was destroyed.
        if (closed || closeDeferred) {
            shutdownEngine()
            return
        }

        when (result) {
            EngineResult.Ok -> {
                lastLoad = LoadMeasure(
                    name = name,
                    millis = (stopwatchMillis() - startedAt).coerceAtLeast(0L),
                    memoryBefore = memoryBefore,
                    threads = tier.safeThreads,
                    contextTokens = contextTokens,
                )
                policy.reset()
                policy.requested()
                _state.update {
                    it.copy(
                        busy = false,
                        engine = EngineState.READY,
                        loadedModel = name,
                        picturesReady = pictures && PhonePhotos.takesPictures(name),
                        notice = null,
                        noticeIsProblem = false,
                    )
                }
            }

            is EngineResult.Failed -> _state.update {
                it.copy(
                    busy = false,
                    // A missing library is not a failed model: the screen says
                    // the engine is unavailable and keeps the switch where the
                    // owner put it.
                    engine = if (it.engine == EngineState.UNAVAILABLE) {
                        EngineState.UNAVAILABLE
                    } else {
                        EngineState.FAILED
                    },
                    loadedModel = null,
                    notice = result.reason,
                    noticeIsProblem = true,
                )
            }
        }
    }

    /** Frees the loaded model but keeps the engine handle for another load. */
    suspend fun unload() {
        if (closed) return
        lastLoad = null
        val current = engine
        withContext(dispatcher) { current?.unload() }
        if (closed) return
        policy.reset()
        _state.update {
            it.copy(
                engine = if (current == null) EngineState.OFF else EngineState.IDLE,
                loadedModel = null,
                generating = false,
                streamingText = "",
                busy = false,
                notice = null,
                noticeIsProblem = false,
            )
        }
    }

    /**
     * Sends one prompt to the loaded model and appends the answer.
     *
     * The whole generation is bounded by the policy: a watchdog flips the stop
     * flag at the hard cap, which the native loop sees at its next token. The
     * measured speed comes from the native stats, never from a Kotlin timer.
     */
    suspend fun send(text: String, systemPrompt: String = LocalAiPrompt.SYSTEM, picture: ByteArray? = null) {
        val prompt = text.trim()
        if (closed || prompt.isEmpty()) return
        // The crisis check (offline/PhoneCrisis.kt): the PC's fixed words, and
        // the model does not run. Not added to the chat, so it is never sent
        // to the model as an earlier turn either.
        if (com.jarvis.client.offline.PhoneCrisis.crisis(prompt)) {
            notice(com.jarvis.client.offline.PhoneCrisis.plain(com.jarvis.client.offline.PhoneCrisis.reply(repeat = false, spoken = false)), problem = false)
            return
        }
        val current = _state.value
        if (!current.switchOn) {
            notice(LocalAiWords.TURN_ON_FIRST, problem = true)
            return
        }
        val engine = engine
        if (engine == null || current.engine != EngineState.READY || current.loadedModel == null) {
            notice(LocalAiWords.LOAD_FIRST, problem = true)
            return
        }
        if (current.generating || current.busy) return
        if (picture != null && !current.picturesReady) {
            notice(PhonePhotos.CANNOT_SEE, problem = true)
            return
        }

        // The whole prompt, built BEFORE the new line is added: the JNI call
        // takes one string, and the model itself has no memory between calls.
        // It is sized to the loaded window first, in whole turns, so the
        // native trim never has to cut a turn in half without a word.
        val fitted = LocalAiPrompt.fit(
            modelName = current.loadedModel,
            history = current.lines.map { line ->
                LocalAiPrompt.Turn(
                    role = if (line.from == ChatLine.From.PHONE) {
                        LocalAiPrompt.Role.ASSISTANT
                    } else {
                        LocalAiPrompt.Role.USER
                    },
                    text = line.text,
                )
            },
            message = prompt,
            contextTokens = lastLoad?.contextTokens ?: tier.contextTokens,
            replyTokens = replyBudget,
            // The owner's personality follows them to the phone's model too
            // (2026-12-12): one short sentence, wording only.
            systemPrompt = LocalPersonaPrompt.system(systemPrompt, runCatching { persona() }.getOrNull()),
            chatTemplate = chatTemplateOf(current.loadedModel, current.models),
        )
        val promptForModel = fitted.prompt
        val cutNotice = LocalAiWords.trimmed(fitted.droppedTurns, fitted.messageShortened)
        // For an engine that formats the chat itself (Google's, 2026-12-19):
        // the same turns the fitted prompt kept, as pieces.
        val keptTurns = current.lines
            .map { line ->
                LocalAiPrompt.Turn(
                    role = if (line.from == ChatLine.From.PHONE) LocalAiPrompt.Role.ASSISTANT else LocalAiPrompt.Role.USER,
                    text = line.text,
                )
            }
            .takeLast(LocalAiPrompt.MAX_HISTORY_TURNS)
            .let { recent -> recent.drop(fitted.droppedTurns.coerceIn(0, recent.size)) }
            .map { LocalAiPrompt.Turn(it.role, LocalAiPrompt.truncate(it.text)) }

        stopRequested = AtomicBoolean(false)
        policy.generationStarted()
        _state.update {
            it.copy(
                lines = it.lines + ChatLine(ChatLine.From.YOU, prompt),
                streamingText = "",
                generating = true,
                engine = EngineState.GENERATING,
                notice = null,
                noticeIsProblem = false,
            )
        }

        val reply = StringBuilder()
        val result = try {
            coroutineScope {
                val watchdog = launch {
                    delay(policy.hardCapMillis)
                    stopRequested.set(true)
                }
                try {
                    withContext(dispatcher) {
                        // Cancelling whoever asked ends the watchdog too, so the
                        // native loop is told here, at its next token.
                        val stop = { stopRequested.get() || !isActive }
                        val onPiece: (String) -> Unit = { piece ->
                            reply.append(piece)
                            _state.update { state -> state.copy(streamingText = ThinkText.visible(reply.toString())) }
                        }
                        if (picture != null) {
                            engine.generateWithPicture(
                                system = systemPrompt,
                                history = keptTurns,
                                message = fitted.message,
                                picture = picture,
                                maxTokens = replyBudget,
                                temperature = temperature,
                                onToken = onPiece,
                                stopped = stop,
                            )
                        } else if (engine.formatsChatItself) {
                            engine.generateChat(
                                system = systemPrompt,
                                history = keptTurns,
                                message = fitted.message,
                                maxTokens = replyBudget,
                                temperature = temperature,
                                onToken = onPiece,
                                stopped = stop,
                            )
                        } else {
                            engine.generate(
                                prompt = promptForModel,
                                maxTokens = replyBudget,
                                temperature = temperature,
                                onToken = onPiece,
                                stopped = stop,
                            )
                        }
                    }
                } finally {
                    watchdog.cancel()
                }
            }
        } catch (cancelled: CancellationException) {
            settleCancelled(current.lines)
            throw cancelled
        } catch (failure: Throwable) {
            GenerationResult.Failed(LlamaEngine.ANSWER_FAILED_WORDS)
        }

        policy.generationFinished()
        when (result) {
            is GenerationResult.Done -> {
                val stopped = result.stoppedAtTimeLimit || stopRequested.get()
                val raw = result.text.ifEmpty { reply.toString() }
                val answer = ThinkText.visible(raw).trimEnd()
                if (answer.isEmpty()) {
                    _state.update {
                        it.copy(
                            engine = EngineState.READY,
                            generating = false,
                            streamingText = "",
                            notice = when {
                                stopped -> LocalAiWords.HARD_CAP_NOTE
                                raw.isNotBlank() -> ThinkText.ONLY_THOUGHT
                                else -> EMPTY_ANSWER_WORDS
                            },
                            noticeIsProblem = true,
                        )
                    }
                } else {
                    _state.update {
                        it.copy(
                            engine = EngineState.READY,
                            generating = false,
                            streamingText = "",
                            lines = it.lines + ChatLine(
                                from = ChatLine.From.PHONE,
                                text = answer,
                                tokensPerSecond = result.stats?.tokensPerSecond,
                                stoppedAtTimeLimit = stopped,
                                warning = com.jarvis.client.offline.PhoneSure.warning(prompt),
                            ),
                            notice = if (stopped) LocalAiWords.HARD_CAP_NOTE else cutNotice,
                            noticeIsProblem = stopped,
                        )
                    }
                }
            }

            is GenerationResult.Failed -> _state.update {
                it.copy(
                    engine = EngineState.READY,
                    generating = false,
                    streamingText = "",
                    notice = result.reason,
                    noticeIsProblem = true,
                )
            }

            is GenerationResult.NotReady -> _state.update {
                it.copy(
                    engine = EngineState.IDLE,
                    generating = false,
                    streamingText = "",
                    loadedModel = null,
                    notice = result.reason,
                    noticeIsProblem = true,
                )
            }
        }

        // The screen may have been left while the native loop was finishing.
        // Destroying the handle from close() at that moment would be a
        // use-after-free in C++; so close() only set the stop flag and this is
        // where the handle finally goes.
        if (closed || closeDeferred) shutdownEngine()
    }

    /**
     * Asks the loaded model one fixed short question and records how it did.
     *
     * Same guards as [send]: switch on, a model loaded, nothing else running,
     * and the policy's hard cap still ends it. The question and the answer are
     * not kept anywhere; only the timings are, in the phone-only history.
     */
    suspend fun runBenchmark() {
        if (closed) return
        val current = _state.value
        if (!current.switchOn) {
            notice(BenchmarkWords.TURN_ON_FIRST, problem = true)
            return
        }
        val engine = engine
        val name = current.loadedModel
        if (engine == null || name == null || current.engine != EngineState.READY) {
            notice(BenchmarkWords.LOAD_FIRST, problem = true)
            return
        }
        if (current.generating || current.busy) return

        val model = current.models.firstOrNull { it.name == name }
        val load = lastLoad?.takeIf { it.name == name }
        val prompt = LocalAiPrompt.build(
            modelName = name,
            history = emptyList(),
            message = BenchmarkWords.PROMPT,
            chatTemplate = model?.info?.chatTemplate,
        )

        stopRequested = AtomicBoolean(false)
        policy.generationStarted()
        _state.update {
            it.copy(
                generating = true,
                benchmarking = true,
                engine = EngineState.GENERATING,
                streamingText = "",
                notice = null,
                noticeIsProblem = false,
            )
        }

        val result = try {
            coroutineScope {
                val watchdog = launch {
                    delay(policy.hardCapMillis)
                    stopRequested.set(true)
                }
                try {
                    withContext(dispatcher) {
                        val stop = { stopRequested.get() || !isActive }
                        if (engine.formatsChatItself) {
                            engine.generateChat(
                                system = LocalAiPrompt.SYSTEM,
                                history = emptyList(),
                                message = BenchmarkWords.PROMPT,
                                maxTokens = minOf(replyBudget, BenchmarkWords.MAX_TOKENS),
                                temperature = BenchmarkWords.TEMPERATURE,
                                onToken = { },
                                stopped = stop,
                            )
                        } else {
                            engine.generate(
                                prompt = prompt,
                                maxTokens = minOf(replyBudget, BenchmarkWords.MAX_TOKENS),
                                temperature = BenchmarkWords.TEMPERATURE,
                                onToken = { },
                                stopped = stop,
                            )
                        }
                    }
                } finally {
                    watchdog.cancel()
                }
            }
        } catch (cancelled: CancellationException) {
            settleCancelled(current.lines)
            throw cancelled
        } catch (failure: Throwable) {
            GenerationResult.Failed(LlamaEngine.ANSWER_FAILED_WORDS)
        }
        policy.generationFinished()

        when (result) {
            is GenerationResult.Done -> {
                // NonCancellable: a cancel landing here would leave "generating" stuck on.
                val memoryAfter = withContext(NonCancellable + dispatcher) { memory.residentBytes() }
                val grew = if (load != null && load.memoryBefore > 0L && memoryAfter > 0L) {
                    (memoryAfter - load.memoryBefore).takeIf { it > 0L }
                } else {
                    null
                }
                val stats = result.stats
                val entry = BenchmarkResult(
                    atMillis = wallClockMillis(),
                    modelName = name,
                    quant = model?.quant,
                    modelBytes = model?.bytes ?: 0L,
                    engineVersion = engine.version,
                    threads = load?.threads ?: tier.safeThreads,
                    contextTokens = load?.contextTokens ?: tier.contextTokens,
                    loadMillis = load?.millis,
                    promptTokens = stats?.promptTokens,
                    generatedTokens = stats?.generatedTokens,
                    generateMillis = stats?.generateMillis,
                    memoryBytes = grew,
                    stoppedAtTimeLimit = result.stoppedAtTimeLimit || stopRequested.get(),
                )
                val saved = withContext(NonCancellable + dispatcher) { history.add(entry) }
                _state.update {
                    it.copy(
                        engine = EngineState.READY,
                        generating = false,
                        benchmarking = false,
                        benchmarks = saved,
                        notice = BenchmarkWords.summary(entry),
                        noticeIsProblem = false,
                    )
                }
            }

            is GenerationResult.Failed -> _state.update {
                it.copy(
                    engine = EngineState.READY,
                    generating = false,
                    benchmarking = false,
                    notice = result.reason,
                    noticeIsProblem = true,
                )
            }

            is GenerationResult.NotReady -> _state.update {
                it.copy(
                    engine = EngineState.IDLE,
                    generating = false,
                    benchmarking = false,
                    loadedModel = null,
                    notice = result.reason,
                    noticeIsProblem = true,
                )
            }
        }
        if (closed || closeDeferred) shutdownEngine()
    }

    /**
     * The caller went away mid-answer. By now the native loop has returned, so
     * the model is ready for the next question (or freed, when the screen has
     * closed too). [lines] is the chat as it was: a question nobody waited for
     * is not remembered.
     */
    private fun settleCancelled(lines: List<ChatLine>) {
        policy.generationFinished()
        _state.update {
            it.copy(
                engine = EngineState.READY,
                generating = false,
                benchmarking = false,
                streamingText = "",
                lines = lines,
            )
        }
        if (closed || closeDeferred) shutdownEngine()
    }

    /** Forgets the chat so far, so none of it is in the next prompt. The model stays loaded. */
    fun forgetChat() {
        _state.update { if (it.generating) it else it.copy(lines = emptyList(), streamingText = "") }
    }

    /** Forgets every past speed test. Immediate; it only ever held timings. */
    suspend fun clearBenchmarks() {
        if (closed) return
        withContext(dispatcher) { history.clear() }
        _state.update { it.copy(benchmarks = emptyList()) }
    }

    /**
     * The screen's twice-a-second heartbeat: applies the five-minute idle
     * unload and makes sure a running generation has been asked to stop at the
     * cap.
     */
    suspend fun tick() {
        if (closed) return
        val now = _state.value
        if (now.engine == EngineState.READY && !now.generating && !now.busy &&
            policy.quietFor(LocalEnginePolicy.LOW_MEMORY_QUIET_MILLIS) && lowMemory()
        ) {
            unload()
            _state.update { it.copy(notice = LocalAiWords.LOW_MEMORY_NOTE, noticeIsProblem = false) }
            return
        }
        when (policy.decide()) {
            LocalEnginePolicy.Decision.StopAtHardCap -> stopRequested.set(true)

            LocalEnginePolicy.Decision.UnloadAfterIdle -> {
                val current = _state.value
                if (current.engine != EngineState.READY || current.generating) return
                unload()
                _state.update { it.copy(notice = LocalAiWords.IDLE_UNLOAD_NOTE, noticeIsProblem = false) }
            }

            LocalEnginePolicy.Decision.Nothing -> Unit
        }
    }

    /** Drops the current notice, so the screen's line does not stick forever. */
    fun dismissNotice() {
        _state.update { it.copy(notice = null, noticeIsProblem = false) }
    }

    /**
     * The owner is typing. This is not an engine request and it never creates
     * or loads anything; it only restarts the five-minute idle window, so
     * composing a question cannot race the unload that frees the model. A
     * phone that is being typed into is a phone using the model.
     */
    fun noteTyping() {
        if (!closed && _state.value.engine == EngineState.READY) policy.touched()
    }

    /**
     * Releases the engine. If a reply is still running, only the stop flag is
     * set here: [send] hands the handle to the engine dispatcher after the
     * native loop returns, because destroying it underneath a running
     * generation is a use-after-free in C++.
     */
    fun close() {
        closed = true
        stopRequested.set(true)
        if (_state.value.generating || _state.value.busy) {
            closeDeferred = true
            return
        }
        shutdownEngine()
    }

    /**
     * Drops the engine and frees it on [dispatcher], never on the caller's
     * thread: `close()` is called from `onDispose` on the Compose main thread
     * and the end of [send] runs there too, and destroying a multi-gigabyte
     * model inline stalls that frame. The state is settled here at once, so
     * the screen still shows OFF; the native free itself is queued.
     */
    private fun shutdownEngine() {
        val current = engine
        engine = null
        lastLoad = null
        policy.reset()
        if (current != null) {
            engineScope.launch { runCatching { current.destroy() } }
        }
        _state.update {
            it.copy(
                engine = EngineState.OFF,
                loadedModel = null,
                busy = false,
                generating = false,
                benchmarking = false,
                streamingText = "",
            )
        }
    }

    private fun ensureEngine(): EngineResult {
        engine?.let { return EngineResult.Ok }
        val made = engineFactory()
        return when (val result = made.create()) {
            EngineResult.Ok -> {
                engine = made
                EngineResult.Ok
            }

            is EngineResult.Failed -> {
                runCatching { made.destroy() }
                _state.update { it.copy(engine = EngineState.UNAVAILABLE) }
                result
            }
        }
    }

    private fun notice(text: String, problem: Boolean) {
        _state.update { it.copy(notice = text, noticeIsProblem = problem) }
    }

    private fun ModelStore.StoredModel.toLocalAiModel(tier: DeviceTiers.Tier): LocalAiModel {
        val headerQuant = info?.quant
        val nameQuant = if (headerQuant == null) GgufFileType.fromName(name) else null
        return LocalAiModel(
            name = name,
            file = file,
            bytes = bytes,
            info = info,
            quant = headerQuant ?: nameQuant,
            quantFromName = headerQuant == null && nameQuant != null,
            verdict = if (PhoneEngine.isLiteRt(name)) tier.verdictForLiteRt(bytes) else tier.verdict(info),
        )
    }

    companion object {

        /** Low enough that a small model is coherent; the owner has no dial in E1. */
        const val DEFAULT_TEMPERATURE = 0.7f

        const val COULD_NOT_OPEN_WORDS =
            "That file could not be opened. Pick it again from the file picker."

        const val NOT_HERE_WORDS =
            "That model is not on this phone any more. Import it again."

        const val EMPTY_ANSWER_WORDS =
            "The model answered with nothing. Try a shorter or simpler question."

        const val WAIT_FOR_ANSWER_WORDS =
            "Wait for that to finish, then turn it off. Nothing was unloaded."
    }
}

/**
 * The chat template text the loaded model's own header carries, or null when
 * the model is not in the list or its header named none. [LocalAiPrompt]
 * reads the shape from it before falling back to the file name.
 */
internal fun chatTemplateOf(loaded: String?, models: List<LocalAiModel>): String? =
    loaded?.let { name -> models.firstOrNull { it.name == name }?.info?.chatTemplate }
