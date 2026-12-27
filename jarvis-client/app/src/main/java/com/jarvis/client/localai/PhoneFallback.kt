package com.jarvis.client.localai

import com.jarvis.client.offline.PhoneSuggest
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

/**
 * The words and rules for answering on the phone when the PC cannot be reached
 * (the owner's choice of 2026-12-09, replacing the 2026-12-08 "offer a button"
 * choice; the button stays as the way into the full Local AI screen).
 *
 * Two promises are kept in the wording, because a small model on a phone is
 * not Atlas on the PC: every answer starts with [PREFIX], and the model is told
 * it has no tools, memory or files and must say so rather than pretend.
 */
object PhoneFallbackWords {

    /** First thing in every answer given this way. */
    const val PREFIX = "(From this phone: no memory, files or tools.) "

    /** Said under the box while the link is down and Send is still allowed. */
    const val HELD_LINE =
        "PC not connected. Ask anyway: this phone will try."

    /** Shown while the phone's model loads and thinks. */
    const val WORKING = "Your PC isn't answering. Trying the model on this phone..."

    /** The model on the phone. Short on purpose: every prompt token costs seconds here. */
    const val SYSTEM =
        "You are Atlas, a small assistant running on the owner's phone because their PC is off or " +
            "out of reach. This phone CAN set timers, alarms and reminders and keep notes, when " +
            "the owner asks plainly, for example \"remind me in 20 minutes to stretch\"; never say " +
            "it cannot. Email, files, messages and searching wait for the PC. You have no memory " +
            "of the owner, no files, no internet and no tools of your own. Your job: answer short everyday questions, reword text and explain things, " +
            "briefly and in plain words. If you cannot know or check something (news, prices, " +
            "dates, health or money facts), say you are not sure. Anything else that needs doing " +
            "waits for the PC: say so, and never claim you did it. When the owner " +
            "wants one of these, or something only their PC can do, end with one extra line, " +
            "exactly TOOL: timer, TOOL: alarm, TOOL: note or TOOL: pc, and the phone asks them to " +
            "confirm. Your answer may be shown to the owner's own PC to check; it goes nowhere else."

    /**
     * [SYSTEM] with the owner's pinned facts added, when the phone keeps a copy
     * of them ([ConnectedHelpSettings.keyFacts], 2026-12-19). Without facts it
     * is [SYSTEM] word for word; with them, "no memory of the owner" is no
     * longer said, because the model now holds those few facts.
     */
    fun system(facts: List<String>): String =
        if (facts.isEmpty()) {
            SYSTEM
        } else {
            SYSTEM.replace(NO_MEMORY, ONLY_PINNED) + KeyFacts.block(facts)
        }

    internal const val NO_MEMORY = "You have no memory of the owner, no files,"
    internal const val ONLY_PINNED = "You know only the few facts listed below about the owner, and have no files,"
}

object PhoneFallbackPolicy {

    /**
     * The failure kinds where the PC cannot be reached at all - the same set
     * the offer button uses, so the two can never disagree.
     */
    fun pcUnreachable(kind: String?): Boolean = LocalAiOffer.shows(kind, localAiOn = true)

    /**
     * Whether to try the phone's own model: the PC cannot be reached, the
     * owner already switched Local AI on, and the question is plain words, or
     * comes with a photo and a model here can look at it ([PhonePhotos]). A
     * file still needs the PC's tools to read it.
     */
    fun eligible(
        kind: String?,
        localAiOn: Boolean,
        hasPicture: Boolean,
        hasFile: Boolean,
        photoModel: Boolean = false,
    ): Boolean = localAiOn && (!hasPicture || photoModel) && !hasFile && pcUnreachable(kind)

    /**
     * Whether Send may be pressed while the link to the PC is NOT up.
     *
     * Field test 2026-12-10 (app 0.2.5847): with the PC down the link reads
     * Offline, Send was greyed on `link == CONNECTED`, so no question was ever
     * sent, no failure was ever recorded, and neither the phone's own answer
     * nor the "Use the model on this phone instead" button could appear.
     * With Local AI already on, Send is allowed: the question really goes to
     * the PC first, and only a real "cannot be reached" failure
     * ([eligible]) hands it to the phone. A link that is up is never touched.
     */
    fun sendsWithoutLink(linkUp: Boolean, localAiOn: Boolean): Boolean = !linkUp && localAiOn

    /**
     * The biggest model the phone's tier says it can hold, or null when none
     * fits. With [pictures], only one that can look at a photo.
     */
    fun pick(models: List<LocalAiModel>, pictures: Boolean = false): LocalAiModel? =
        models.filter { it.verdict.fits && (!pictures || PhonePhotos.takesPictures(it.name)) }
            .maxByOrNull { it.bytes }

    fun label(answer: String): String = PhoneFallbackWords.PREFIX + answer.trim()
}

/**
 * Answers one question with the on-phone model, loading it first if needed and
 * freeing it again after the usual idle wait.
 *
 * It reuses [LocalAiController] so the same limits apply as on the Local AI
 * screen: the tier's verdict, the reply budget, the 180-second cap, the idle
 * unload. It only ever runs from [com.jarvis.client.JarvisRuntime] after a real
 * failed send, and [release] hands the memory back before the Local AI screen
 * opens, so two engines are never loaded at once.
 */
class PhoneFallback(
    private val newController: () -> LocalAiController,
    private val scope: CoroutineScope,
) {
    private val lock = Mutex()
    private var controller: LocalAiController? = null
    private var ticker: Job? = null

    /** The labelled answer, or null when nothing could answer (the failure notice then stays). */
    suspend fun answer(
        question: String,
        system: String = PhoneFallbackWords.SYSTEM,
        picture: ByteArray? = null,
        // Last, so a caller can hand it as a trailing lambda.
        onTool: (PhoneSuggest.Tool) -> Unit = {},
    ): String? = answerPlain(question, system, picture)?.let { reply ->
        // The tool line is for the app, never shown (offline/PhoneSuggest.kt).
        val (words, tool) = PhoneSuggest.split(reply)
        tool?.let(onTool)
        words.takeIf { it.isNotBlank() }?.let { PhoneFallbackPolicy.label(it) }
    }

    /**
     * The phone model's own words, unlabelled, or null when nothing could
     * answer. [answer] labels them for the PC-unreachable case; a quick answer
     * while the PC is slow labels them its own way ([ConnectedHelpWords.quickLabel]).
     */
    suspend fun answerPlain(question: String, system: String, picture: ByteArray? = null): String? = if (
        // The crisis check (offline/PhoneCrisis.kt): the model never runs for
        // such a message. Callers show the PC's fixed words before reaching here.
        com.jarvis.client.offline.PhoneCrisis.crisis(question)
    ) null else lock.withLock {
        val c = controller ?: newController().also { controller = it }
        val ready = c.state.value
        if (!ready.switchOn) {
            drop(cancelTicker = true)
            return@withLock null
        }
        val wantsPicture = picture != null
        if (ready.engine != EngineState.READY || ready.loadedModel == null || (wantsPicture && !ready.picturesReady)) {
            c.refreshModels()
            val model = PhoneFallbackPolicy.pick(c.state.value.models, pictures = wantsPicture)
            if (model == null) {
                drop(cancelTicker = true)
                return@withLock null
            }
            c.load(model.name, pictures = wantsPicture)
            if (c.state.value.engine != EngineState.READY) {
                drop(cancelTicker = true)
                return@withLock null
            }
        }
        val before = c.state.value.lines.size
        c.send(question, system, picture)
        val lines = c.state.value.lines
        val last = lines.lastOrNull()
        startTicker()
        if (lines.size > before && last != null && last.from == ChatLine.From.PHONE && last.text.isNotBlank()) {
            last.text
        } else {
            null
        }
    }

    /** Frees the model now. Called before the Local AI screen opens. */
    suspend fun release() = lock.withLock { drop(cancelTicker = true) }

    private fun drop(cancelTicker: Boolean) {
        controller?.close()
        controller = null
        if (cancelTicker) ticker?.cancel()
        ticker = null
    }

    /** Runs the controller's idle clock, and lets go of it once the model is unloaded. */
    private fun startTicker() {
        if (ticker?.isActive == true) return
        ticker = scope.launch {
            while (true) {
                delay(TICK_MILLIS)
                val c = controller ?: break
                c.tick()
                val s = c.state.value
                if (s.loadedModel == null && !s.generating && !s.busy) {
                    lock.withLock { if (controller === c) drop(cancelTicker = false) }
                    break
                }
            }
        }
    }

    private companion object {
        const val TICK_MILLIS = 2_000L
    }
}
