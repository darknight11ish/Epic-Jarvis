package com.jarvis.client.phonemodel

import com.jarvis.client.localai.BenchmarkResult
import com.jarvis.client.localai.BenchmarkWords
import com.jarvis.client.localai.DeviceTiers
import com.jarvis.client.localai.LocalAiModel
import com.jarvis.client.modeldl.RecommendedModels
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.transformWhile
import kotlinx.coroutines.launch

/** What one speed test gave: the numbers, or why there are none. */
sealed interface TestOutcome {
    data class Ok(val result: BenchmarkResult) : TestOutcome
    data class Failed(val words: String) : TestOutcome

    /** The Local AI screen opened and took the phone's memory back; no more tests run. */
    data object Stopped : TestOutcome
}

/** How a download is going. */
sealed interface DownloadNews {
    data class Progress(val words: String) : DownloadNews
    data class Done(val words: String) : DownloadNews
    data class Failed(val words: String) : DownloadNews
}

/** Everything [PhoneModelChat] needs from the phone, so it runs on a plain JVM in tests. */
interface PhoneModelHost {
    fun tier(): DeviceTiers.Tier
    fun freeBytes(): Long
    suspend fun models(): List<LocalAiModel>
    suspend fun history(): List<BenchmarkResult>
    fun chosen(purpose: Purpose): String?
    fun choose(purpose: Purpose, fileName: String)
    fun localAiOn(): Boolean
    fun turnOnLocalAi()
    fun quickAnswersOn(): Boolean

    /** There is no PC at all ("Just this phone"), so nothing is ever unclear. */
    fun phoneOnly(): Boolean

    /**
     * The same one-tap download the Local AI screen's suggestion uses: size,
     * fit, Wi-Fi and fingerprint checks included. The flow ends after
     * [DownloadNews.Done] or [DownloadNews.Failed].
     */
    fun download(entry: RecommendedModels.Entry): Flow<DownloadNews>

    suspend fun speedTest(fileName: String): TestOutcome

    /** Sends the owner's own words to the PC, as a typed question. */
    fun sendToPc(words: String)
}

/** The card under the chat: at most one, and nothing on it happens without a tap. */
sealed interface PhoneModelCard {
    /** "Your phone or your PC?" [original] is the owner's own sentence. */
    data class WhichDevice(val original: String) : PhoneModelCard

    /** What matters most: speed, quality or space. */
    data object Needs : PhoneModelCard

    /** A model Atlas would download, waiting for the tap. */
    data class Offer(val entry: RecommendedModels.Entry, val purpose: Purpose?) : PhoneModelCard

    data class Working(val words: String) : PhoneModelCard

    /** A model is here; its speed can be tested. */
    data class Ready(val words: String, val fileName: String?, val turnOnFirst: Boolean) : PhoneModelCard

    /** Speed test results; [fastest] offers to use it for quick answers. */
    data class Tested(val words: String, val fastest: String?) : PhoneModelCard

    data class Note(val words: String) : PhoneModelCard
}

/**
 * Choosing, downloading and testing the model on this phone by asking
 * (the owner's ask of 2026-12-27).
 *
 * The rules it holds:
 *  - Only the owner's own words start anything ([PhoneModelCommand]); a model's
 *    answer never reaches it.
 *  - No model is fetched without a tap on the offer card, or a "download it"
 *    said while that card is showing.
 *  - Only the fixed recommended models can be fetched by asking.
 *  - A sentence that could mean the PC's model asks which was meant.
 */
class PhoneModelChat(
    private val host: PhoneModelHost,
    private val scope: CoroutineScope,
    private val now: () -> Long = { System.currentTimeMillis() },
) {
    private val _card = MutableStateFlow<PhoneModelCard?>(null)
    val card: StateFlow<PhoneModelCard?> = _card.asStateFlow()

    private var shownAt = 0L
    private var testing: Job? = null
    private var downloading: Job? = null

    private fun show(card: PhoneModelCard?) {
        shownAt = now()
        _card.value = card
    }

    /** The card, while it is still recent enough for a typed or spoken answer to mean it. */
    private fun fresh(): PhoneModelCard? = _card.value?.takeIf { now() - shownAt <= ANSWER_WINDOW_MILLIS }

    /** Whether [answer] would take this sentence, so it is not also sent to the PC. */
    fun claims(text: String?): Boolean {
        val card = fresh()
        if (card is PhoneModelCard.WhichDevice && PhoneModelCommand.deviceReply(text) != null) return true
        if (card is PhoneModelCard.Offer && PhoneModelCommand.isDownloadYes(text)) return true
        if (card is PhoneModelCard.Needs && PhoneModelCommand.needReply(text) != null) return true
        if (followUp(text, card) != null) return true
        return PhoneModelCommand.command(text) != null
    }

    /** "download the quick one", said while this phone's card is up, needs no "on my phone". */
    private fun followUp(text: String?, card: PhoneModelCard?): PhoneModelCommand.Ask? {
        if (card !is PhoneModelCard.Offer && card !is PhoneModelCard.Needs) return null
        if (PhoneModelCommand.command(text) != null) return null
        val ask = PhoneModelCommand.command("${PhoneModelCommand.tidy(text)} on my phone")
        return ask as? PhoneModelCommand.Ask.Download
    }

    /** The line to show in the chat for [text], or null when it is not about the phone's model. */
    suspend fun answer(text: String): String? {
        val card = fresh()
        if (card is PhoneModelCard.WhichDevice) {
            when (PhoneModelCommand.deviceReply(text)) {
                PhoneModelCommand.DeviceReply.PHONE -> return onPhone(card.original)
                PhoneModelCommand.DeviceReply.PC -> return onPc(card.original)
                null -> Unit
            }
        }
        if (card is PhoneModelCard.Offer && PhoneModelCommand.isDownloadYes(text)) return startDownload(card)
        if (card is PhoneModelCard.Needs) PhoneModelCommand.needReply(text)?.let { return suggest(it) }
        val ask = followUp(text, card) ?: PhoneModelCommand.command(text) ?: return null
        if (ask.device == PhoneModelCommand.Device.UNCLEAR && !host.phoneOnly()) {
            show(PhoneModelCard.WhichDevice(text))
            return PhoneModelWords.WHICH_DEVICE
        }
        return run(ask)
    }

    private suspend fun run(ask: PhoneModelCommand.Ask): String = when (ask) {
        is PhoneModelCommand.Ask.Choose -> ask.need?.let { suggest(it) } ?: askNeed()
        is PhoneModelCommand.Ask.Download -> download(ask.which)
        is PhoneModelCommand.Ask.Benchmark -> test(ask.which)
        is PhoneModelCommand.Ask.ListModels -> PhoneModelWords.list(
            host.models(),
            host.history(),
            Purpose.entries.associateWith { host.chosen(it) },
        )
        is PhoneModelCommand.Ask.Assign -> assign(ask.which, ask.purpose)
    }

    private fun askNeed(): String {
        show(PhoneModelCard.Needs)
        return PhoneModelWords.intro(host.tier(), host.freeBytes())
    }

    private suspend fun suggest(need: Need): String {
        val entry = PhoneModelAdvice.pick(need, host.tier())
            ?: return PhoneModelWords.nothingFits(host.tier()).also { show(null) }
        return offer(entry, PhoneModelAdvice.purposeFor(need))
    }

    private suspend fun download(which: Which?): String {
        val named = which?.name?.let { PhoneModelAdvice.named(it) }
        val entry = named ?: return suggest(which?.need ?: Need.BEST)
        return offer(entry, PhoneModelAdvice.purposeFor(which.need))
    }

    private suspend fun offer(entry: RecommendedModels.Entry, purpose: Purpose?): String {
        val tier = host.tier()
        if (host.models().any { it.name.equals(entry.fileName, ignoreCase = true) }) {
            purpose?.let { host.choose(it, entry.fileName) }
            val words = listOfNotNull(
                PhoneModelWords.alreadyHere(entry.fileName),
                purpose?.let { PhoneModelWords.chosen(entry.fileName, it) },
            ).joinToString(" ")
            show(PhoneModelCard.Ready(words, entry.fileName, turnOnFirst = !host.localAiOn()))
            return words
        }
        if (entry.bytes > tier.maxModelBytes) return PhoneModelWords.tooBig(entry, tier).also { show(null) }
        val free = host.freeBytes()
        if (!PhoneModelAdvice.hasRoom(entry, free)) return PhoneModelWords.noRoom(entry, free).also { show(null) }
        show(PhoneModelCard.Offer(entry, purpose))
        return PhoneModelWords.offer(entry, free, tier, PhoneModelAdvice.speed(entry.fileName, host.history()))
    }

    private fun startDownload(offer: PhoneModelCard.Offer): String {
        if (downloading?.isActive == true) return PhoneModelWords.ALREADY_DOWNLOADING
        val entry = offer.entry
        show(PhoneModelCard.Working(PhoneModelWords.downloadStarted(entry)))
        downloading = scope.launch {
            host.download(entry)
                .transformWhile { news ->
                    emit(news)
                    news is DownloadNews.Progress
                }
                .collect { news ->
                    when (news) {
                        is DownloadNews.Progress -> show(PhoneModelCard.Working(news.words))
                        is DownloadNews.Done -> {
                            offer.purpose?.let { host.choose(it, entry.fileName) }
                            val words = listOfNotNull(
                                news.words,
                                offer.purpose?.let { PhoneModelWords.chosen(entry.fileName, it) },
                                PhoneModelWords.LOCAL_AI_OFF_HINT.takeIf { !host.localAiOn() },
                            ).joinToString(" ")
                            show(PhoneModelCard.Ready(words, entry.fileName, turnOnFirst = !host.localAiOn()))
                        }
                        is DownloadNews.Failed -> show(PhoneModelCard.Note(news.words))
                    }
                }
        }
        return PhoneModelWords.downloadStarted(entry)
    }

    private suspend fun test(which: Which?): String {
        if (testing?.isActive == true) return PhoneModelWords.TEST_RUNNING
        val models = host.models().filter { it.verdict.fits }
        if (models.isEmpty()) return PhoneModelWords.NONE_HERE
        val chosen = if (which == null) {
            models
        } else {
            listOfNotNull(PhoneModelAdvice.onPhone(which, models))
        }
        if (chosen.isEmpty()) return PhoneModelWords.NOT_HAVE
        if (!host.localAiOn()) {
            show(PhoneModelCard.Ready(PhoneModelWords.OFF_FOR_TEST, chosen.singleOrNull()?.name, turnOnFirst = true))
            return PhoneModelWords.OFF_FOR_TEST
        }
        val names = chosen.map { it.name }
        runTests(names)
        return PhoneModelWords.testing(names)
    }

    private fun runTests(names: List<String>) {
        if (testing?.isActive == true) return
        show(PhoneModelCard.Working(PhoneModelWords.testingNow(names.first(), 1, names.size)))
        testing = scope.launch {
            val lines = mutableListOf<String>()
            val speeds = mutableMapOf<String, Double>()
            for ((index, name) in names.withIndex()) {
                show(PhoneModelCard.Working(PhoneModelWords.testingNow(name, index + 1, names.size)))
                when (val outcome = host.speedTest(name)) {
                    is TestOutcome.Ok -> {
                        lines += BenchmarkWords.summary(outcome.result)
                        outcome.result.tokensPerSecond?.let { speeds[name] = it }
                    }
                    is TestOutcome.Failed -> lines += PhoneModelWords.failedTest(name, outcome.words)
                    TestOutcome.Stopped -> {
                        lines += PhoneModelWords.STOPPED
                        break
                    }
                }
            }
            val fastest = speeds.maxByOrNull { it.value }?.key
                ?.takeIf { names.size > 1 && it != host.chosen(Purpose.QUICK) }
            show(PhoneModelCard.Tested(lines.joinToString("\n"), fastest))
        }
    }

    private suspend fun assign(which: Which, purpose: Purpose): String {
        val model = PhoneModelAdvice.onPhone(which, host.models()) ?: return PhoneModelWords.NOT_HAVE
        host.choose(purpose, model.name)
        return listOfNotNull(
            PhoneModelWords.chosen(model.name, purpose),
            PhoneModelWords.QUICK_ANSWERS_OFF.takeIf { purpose == Purpose.QUICK && !host.quickAnswersOn() },
            PhoneModelWords.LOCAL_AI_OFF_HINT.takeIf { !host.localAiOn() },
        ).joinToString(" ")
    }

    // ---- The card's buttons -------------------------------------------------

    /** "This phone" on the question card (or "phone" typed or said). */
    suspend fun onPhone(original: String): String {
        show(null)
        val ask = PhoneModelCommand.command(original) ?: return askNeed()
        return run(ask)
    }

    /** "My PC": the owner's own sentence goes to the PC, unchanged. */
    fun onPc(original: String): String {
        show(null)
        host.sendToPc(original)
        return PhoneModelWords.ASKING_PC
    }

    suspend fun onNeed(need: Need): String = suggest(need)

    /** The offer card's Download button. */
    fun onDownload(): String? = (_card.value as? PhoneModelCard.Offer)?.let { startDownload(it) }

    /** "Test its speed" or "Turn on and test", on the card. */
    fun onTest() {
        val card = _card.value as? PhoneModelCard.Ready ?: return
        if (card.turnOnFirst) host.turnOnLocalAi()
        scope.launch {
            val names = card.fileName?.let { listOf(it) }
                ?: host.models().filter { it.verdict.fits }.map { it.name }
            if (names.isEmpty()) show(PhoneModelCard.Note(PhoneModelWords.NONE_HERE)) else runTests(names)
        }
    }

    fun onUseForQuick() {
        val fastest = (_card.value as? PhoneModelCard.Tested)?.fastest ?: return
        host.choose(Purpose.QUICK, fastest)
        show(
            PhoneModelCard.Note(
                listOfNotNull(
                    PhoneModelWords.chosen(fastest, Purpose.QUICK),
                    PhoneModelWords.QUICK_ANSWERS_OFF.takeIf { !host.quickAnswersOn() },
                ).joinToString(" "),
            ),
        )
    }

    /** Closes the card. A download or a test that already started carries on. */
    fun dismiss() = show(null)

    private companion object {
        /** How long after a card appears a typed or spoken "phone" or "download it" still means it. */
        const val ANSWER_WINDOW_MILLIS = 5 * 60 * 1000L
    }
}
