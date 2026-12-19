package com.jarvis.client.modeldl

import com.jarvis.client.localai.DeviceTiers
import com.jarvis.client.localai.ModelStore
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The two fixed suggestions on the Local AI screen (the owner's pick of
 * 2026-12-18, "a recommended model with one-tap download"). Each must be a
 * link the pasted-link rules would accept anyway, carry a real fingerprint,
 * land under its own file name, and be shown only where it can run.
 */
class RecommendedModelsTest {

    @Test
    fun everySuggestionPassesTheSameRulesAsAPastedLink() {
        for (entry in RecommendedModels.ALL) {
            assertNull(entry.fileName, ModelDownloadRules.linkProblem(entry.link))
            assertEquals(entry.fileName, ModelDownloadRules.fileName(entry.link))
            assertEquals(entry.sha256, ModelDownloadRules.fingerprint(entry.sha256))
            assertNotNull(ModelStore.modelName(entry.fileName))
            assertTrue(entry.link.startsWith("https://huggingface.co/"))
            assertTrue(entry.bytes > 0L)
        }
    }

    @Test
    fun theFingerprintsAndSizesAreTheOnesTheSiteListed() {
        // Read from Hugging Face's own file list on 2026-12-19.
        assertEquals("02a8b7e17487d326e46d68ce0ba24211e1b80a14c4cd0597fa73c1cd697f52ed", RecommendedModels.LFM25_2_6B.sha256)
        assertEquals(1_674_455_040L, RecommendedModels.LFM25_2_6B.bytes)
        assertEquals("b1b3de114215d9507409a662a501a631095a479a419584e8a2ded6304b19b4f5", RecommendedModels.LFM25_1_2B.sha256)
        assertEquals(730_895_168L, RecommendedModels.LFM25_1_2B.bytes)
        assertEquals("181938105e0eefd105961417e8da75903eacda102c4fce9ce90f50b97139a63c", RecommendedModels.GEMMA4_E2B.sha256)
        assertEquals(2_588_147_712L, RecommendedModels.GEMMA4_E2B.bytes)
        assertTrue(RecommendedModels.GEMMA4_E2B.fileName.endsWith(".litertlm"))
    }

    @Test
    fun theBetterModelComesFirst() {
        assertEquals(RecommendedModels.LFM25_2_6B, RecommendedModels.ALL.first())
    }

    @Test
    fun aPhoneSeesOnlyWhatItCanRun() {
        val gib = DeviceTiers.GIB
        // An 8 GB phone (45% budget, less the 400 MB base) takes all three.
        val eight = DeviceTiers.of(totalRamBytes = 8 * gib, memoryClassMb = 256, cores = 8)
        assertEquals(RecommendedModels.ALL, RecommendedModels.fitting(eight.maxModelBytes))
        // A budget of one gigabyte takes only the small one.
        assertEquals(listOf(RecommendedModels.LFM25_1_2B), RecommendedModels.fitting(gib))
        assertEquals(emptyList<RecommendedModels.Entry>(), RecommendedModels.fitting(100L))
    }

    @Test
    fun eachRowSaysWhatThisPhoneCanDo() {
        val rows = RecommendedModels.rows(DeviceTiers.GIB, onPhone = listOf("lfm2.5-1.2b-instruct-q4_k_m.gguf"))
        assertTrue(rows[0] is RecommendedModels.Row.TooBig)
        assertTrue(rows[1] is RecommendedModels.Row.Here)
        assertTrue(rows[2] is RecommendedModels.Row.TooBig)
        val fresh = RecommendedModels.rows(10 * DeviceTiers.GIB, onPhone = emptyList())
        assertTrue(fresh.all { it is RecommendedModels.Row.Get })
    }

    @Test
    fun theWordsAreHeldStill() {
        assertEquals("Download (1.6 GB)", RecommendedModelWords.button(RecommendedModels.LFM25_2_6B))
        assertEquals("Licence: Liquid AI's LFM Open License v1.0.", RecommendedModelWords.licenceLine(RecommendedModels.LFM25_2_6B))
        assertTrue(RecommendedModelWords.HELP.contains("checks its fingerprint"))
        assertTrue(RecommendedModelWords.tooBig(RecommendedModels.LFM25_2_6B, DeviceTiers.GIB).startsWith("Too big for this phone"))
    }
}
