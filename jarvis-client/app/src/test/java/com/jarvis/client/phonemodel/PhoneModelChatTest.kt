package com.jarvis.client.phonemodel

import com.jarvis.client.localai.BenchmarkResult
import com.jarvis.client.localai.DeviceTiers
import com.jarvis.client.localai.LocalAiModel
import com.jarvis.client.localai.PhoneFallbackPolicy
import com.jarvis.client.modeldl.RecommendedModels
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * Choosing, downloading and testing the phone's model by asking: nothing is
 * fetched without the tap, and several models can each have a job.
 */
class PhoneModelChatTest {

    private class FakeHost(
        var ramGb: Long = 12,
        var free: Long = 20L * DeviceTiers.GIB,
        var on: Boolean = true,
        var onlyPhone: Boolean = false,
    ) : PhoneModelHost {
        val onPhone = mutableListOf<String>()
        val downloads = mutableListOf<String>()
        val tested = mutableListOf<String>()
        val sentToPc = mutableListOf<String>()
        val jobs = mutableMapOf<Purpose, String>()

        override fun tier() = DeviceTiers.of(ramGb * DeviceTiers.GIB, 512, 8)
        override fun freeBytes() = free
        override suspend fun models(): List<LocalAiModel> = onPhone.map { name ->
            val bytes = RecommendedModels.ALL.first { it.fileName == name }.bytes
            LocalAiModel(name, File(name), bytes, null, null, false, tier().verdictForLiteRt(bytes))
        }
        override suspend fun history(): List<BenchmarkResult> = emptyList()
        override fun chosen(purpose: Purpose) = jobs[purpose]
        override fun choose(purpose: Purpose, fileName: String) {
            jobs[purpose] = fileName
        }
        override fun localAiOn() = on
        override fun turnOnLocalAi() {
            on = true
        }
        override fun quickAnswersOn() = false
        override fun phoneOnly() = onlyPhone
        override fun download(entry: RecommendedModels.Entry): Flow<DownloadNews> {
            downloads += entry.fileName
            onPhone += entry.fileName
            return flowOf(DownloadNews.Done("Downloaded ${entry.fileName}."))
        }
        override suspend fun speedTest(fileName: String): TestOutcome {
            tested += fileName
            val tokens = if (fileName == RecommendedModels.LFM25_1_2B.fileName) 200L else 100L
            return TestOutcome.Ok(
                BenchmarkResult(tested.size.toLong(), fileName, null, 1, "x", 4, 2048, 100, 10, tokens, 10_000, null, false),
            )
        }
        override fun sendToPc(words: String) {
            sentToPc += words
        }
    }

    private fun chat(host: PhoneModelHost) = PhoneModelChat(host, CoroutineScope(Dispatchers.Unconfined))

    @Test
    fun choosingAsksWhatMattersThenOffersAndDownloadsOnlyOnTheTap() = runBlocking {
        val host = FakeHost()
        val chat = chat(host)

        val intro = chat.answer("help me choose a model for my phone")!!
        assertTrue(intro, intro.contains("12.0 GB of memory"))
        assertEquals(PhoneModelCard.Needs, chat.card.value)

        val offer = chat.onNeed(Need.FAST)
        assertTrue(offer, offer.contains("Nothing downloads until you tap Download"))
        assertTrue(host.downloads.isEmpty())

        chat.onDownload()
        assertEquals(listOf(RecommendedModels.LFM25_1_2B.fileName), host.downloads)
        assertEquals(RecommendedModels.LFM25_1_2B.fileName, host.jobs[Purpose.QUICK])
        assertTrue(chat.card.value is PhoneModelCard.Ready)
    }

    @Test
    fun whatMattersCanBeSaidInsteadOfTapped() = runBlocking {
        val host = FakeHost()
        val chat = chat(host)
        assertEquals(false, chat.claims("better answers"))
        chat.answer("help me choose a model for my phone")
        assertTrue(chat.claims("better answers"))
        chat.answer("better answers")
        assertEquals(
            RecommendedModels.LFM25_2_6B,
            (chat.card.value as PhoneModelCard.Offer).entry,
        )
        assertTrue(host.downloads.isEmpty())
    }

    @Test
    fun aDownloadSentenceStillWaitsForTheTapOrDownloadIt() = runBlocking {
        val host = FakeHost()
        val chat = chat(host)
        chat.answer("download the best model to my phone")
        assertTrue(host.downloads.isEmpty())
        assertTrue(chat.claims("download it"))
        chat.answer("download it")
        assertEquals(listOf(RecommendedModels.LFM25_2_6B.fileName), host.downloads)
    }

    @Test
    fun downloadItMeansNothingWithoutAnOffer() = runBlocking {
        val host = FakeHost()
        val chat = chat(host)
        assertEquals(false, chat.claims("download it"))
        assertNull(chat.answer("download it"))
        assertTrue(host.downloads.isEmpty())
    }

    @Test
    fun anUnclearSentenceAsksAndPcSendsTheOwnersWordsUnchanged() = runBlocking {
        val host = FakeHost()
        val chat = chat(host)
        assertEquals(PhoneModelWords.WHICH_DEVICE, chat.answer("download a model"))
        assertEquals(PhoneModelWords.ASKING_PC, chat.answer("my PC"))
        assertEquals(listOf("download a model"), host.sentToPc)
        assertTrue(host.downloads.isEmpty())
    }

    @Test
    fun sayingPhoneCarriesOnWithTheOriginalQuestion() = runBlocking {
        val host = FakeHost()
        val chat = chat(host)
        chat.answer("benchmark my model")
        val line = chat.answer("phone")!!
        assertEquals(PhoneModelWords.NONE_HERE, line)
        assertTrue(host.sentToPc.isEmpty())
    }

    @Test
    fun aPhoneWithNoPcIsNeverAskedWhichOne() = runBlocking {
        val host = FakeHost(onlyPhone = true)
        val chat = chat(host)
        chat.answer("help me choose a local model")
        assertEquals(PhoneModelCard.Needs, chat.card.value)
    }

    @Test
    fun aModelTooBigOrWithNoRoomIsNotOffered() = runBlocking {
        val small = FakeHost(ramGb = 2)
        val line = chat(small).answer("download gemma on my phone")!!
        assertTrue(line, line.contains("this phone can run a model of about"))

        val full = FakeHost(free = 100L * DeviceTiers.MIB)
        val chat = chat(full)
        val noRoom = chat.answer("download gemma on my phone")!!
        assertTrue(noRoom, noRoom.contains("free"))
        assertNull(chat.card.value)
    }

    @Test
    fun everyModelIsTestedAndTheFastestCanTakeQuickAnswers() = runBlocking {
        val host = FakeHost()
        host.onPhone += listOf(RecommendedModels.LFM25_2_6B.fileName, RecommendedModels.LFM25_1_2B.fileName)
        val chat = chat(host)
        chat.answer("test my phone models")
        assertEquals(host.onPhone, host.tested)
        val card = chat.card.value as PhoneModelCard.Tested
        assertEquals(RecommendedModels.LFM25_1_2B.fileName, card.fastest)
        chat.onUseForQuick()
        assertEquals(RecommendedModels.LFM25_1_2B.fileName, host.jobs[Purpose.QUICK])
    }

    @Test
    fun testingWithLocalAiOffWaitsForTheTurnOnTap() = runBlocking {
        val host = FakeHost(on = false)
        host.onPhone += RecommendedModels.LFM25_1_2B.fileName
        val chat = chat(host)
        chat.answer("test my phone model")
        assertTrue(host.tested.isEmpty())
        assertEquals(false, host.on)
        chat.onTest()
        assertEquals(true, host.on)
        assertEquals(1, host.tested.size)
    }

    @Test
    fun aChosenModelIsUsedForItsJobAndTheDefaultsSuitEachJob() = runBlocking {
        val host = FakeHost()
        host.onPhone += listOf(RecommendedModels.LFM25_2_6B.fileName, RecommendedModels.LFM25_1_2B.fileName)
        val chat = chat(host)
        chat.answer("use the big model for quick answers")
        assertEquals(RecommendedModels.LFM25_2_6B.fileName, host.jobs[Purpose.QUICK])

        val models = host.models()
        assertEquals(RecommendedModels.LFM25_2_6B.fileName, PhoneFallbackPolicy.pick(models)?.name)
        assertEquals(
            RecommendedModels.LFM25_1_2B.fileName,
            PhoneFallbackPolicy.pick(models, Purpose.QUICK)?.name,
        )
        assertEquals(
            RecommendedModels.LFM25_1_2B.fileName,
            PhoneFallbackPolicy.pick(models, Purpose.EVERYDAY, RecommendedModels.LFM25_1_2B.fileName)?.name,
        )
    }
}
