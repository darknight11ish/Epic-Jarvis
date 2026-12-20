package com.jarvis.client.localai

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** The tuned engine build is loaded only on a phone whose every core can run it. */
class NativeVariantTest {

    private val modern = "Features\t: fp asimd evtstrm aes pmull sha1 sha2 crc32 atomics fphp asimdhp cpuid asimdrdm lrcpc dcpop asimddp sha512 asimdfhm dit uscat ilrcpc flagm ssbs sb paca pacg dcpodp sve2 i8mm bf16 bti"
    private val old = "Features\t: fp asimd evtstrm aes pmull sha1 sha2 crc32 cpuid"

    private fun cores(vararg lines: String) =
        lines.mapIndexed { i, f -> "processor\t: $i\nBogoMIPS\t: 38.40\n$f\nCPU implementer\t: 0x41\n" }.joinToString("\n")

    @Test
    fun aPhoneWhoseEveryCoreHasAllThreeFeaturesGetsTheTunedBuild() {
        // The Snapdragon 8+ Gen 1's three kinds of core all list the same flags.
        assertTrue(NativeVariant.tunedFits(cores(modern, modern, modern, modern, modern, modern, modern, modern)))
        assertEquals(NativeVariant.TUNED, NativeVariant.pick(cores(modern, modern)))
    }

    @Test
    fun oneCoreWithoutAFeatureOrNothingToReadMeansTheStandardBuild() {
        assertFalse(NativeVariant.tunedFits(cores(modern, old)))
        assertFalse(NativeVariant.tunedFits(cores(modern.replace(" i8mm", ""))))
        assertFalse(NativeVariant.tunedFits(cores(modern.replace(" asimddp", ""))))
        assertFalse(NativeVariant.tunedFits(cores(modern.replace(" asimdhp", ""))))
        assertFalse(NativeVariant.tunedFits(""))
        assertFalse(NativeVariant.tunedFits(null))
        assertFalse(NativeVariant.tunedFits("processor : 0\nHardware : Qualcomm"))
        // A flag must be a whole word, never part of another.
        assertFalse(NativeVariant.tunedFits(cores("Features : asimddpx i8mmx asimdhpx")))
        assertEquals(NativeVariant.GENERIC, NativeVariant.pick(null))
    }

    @Test
    fun aMissingTunedFileFallsBackToTheStandardOne() {
        val tried = mutableListOf<String>()
        NativeVariant.load({ cores(modern) }) { name ->
            tried += name
            if (name == NativeVariant.TUNED) throw UnsatisfiedLinkError("not in this build")
        }
        assertEquals(listOf(NativeVariant.TUNED, NativeVariant.GENERIC), tried)
        assertEquals(NativeVariant.GENERIC, NativeVariant.loaded)
        assertEquals("Engine build: standard", NativeVariant.line())
    }

    @Test
    fun theTunedFileLoadsAloneWhenItIsThere() {
        val tried = mutableListOf<String>()
        NativeVariant.load({ cores(modern) }) { tried += it }
        assertEquals(listOf(NativeVariant.TUNED), tried)
        assertEquals("Engine build: tuned for newer Arm cores", NativeVariant.line())
    }

    @Test
    fun anOlderPhoneNeverTouchesTheTunedFile() {
        val tried = mutableListOf<String>()
        NativeVariant.load({ cores(old) }) { tried += it }
        assertEquals(listOf(NativeVariant.GENERIC), tried)
    }

    @Test
    fun theStandardNameIsTheEnginesOwn() {
        assertEquals(LlamaEngine.LIBRARY, NativeVariant.GENERIC)
        assertTrue(NativeVariant.TUNED.startsWith(NativeVariant.GENERIC))
    }
}
