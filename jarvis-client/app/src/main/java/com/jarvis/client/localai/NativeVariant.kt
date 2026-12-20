package com.jarvis.client.localai

import java.io.File

/**
 * Which build of the phone's llama.cpp engine to load: the generic one every
 * 64-bit Arm phone can run (`libjarvis_llama.so`), or the one tuned for newer
 * Arm cores (`libjarvis_llama_armv82.so`, built with dot-product, 8-bit matrix
 * and half-precision instructions - `-march=armv8.2-a+dotprod+i8mm+fp16`).
 * The owner's phone (Snapdragon 8+ Gen 1: Cortex-X2, A710, A510) has all three,
 * which is option 1b of his on-phone model picks of 2026-12-18.
 *
 * The tuned build is used only when EVERY core lists all three features in
 * /proc/cpuinfo: a phone's cores differ, a thread can move between them, and an
 * instruction a core lacks stops the whole app, which no catch can turn into a
 * sentence. Anything unclear (no Features lines, a file that can't be read, a
 * core missing one flag) loads the generic build, exactly as before.
 *
 * When the tuned file is not in this build (it arrives from the GitHub build
 * job, `.github/workflows/native-arm-build.yml`), its load fails with an
 * UnsatisfiedLinkError before any of its code runs, and the generic one loads.
 *
 * Pure Kotlin apart from reading the one file, so `NativeVariantTest` runs on a
 * plain JVM.
 */
object NativeVariant {

    const val GENERIC = "jarvis_llama"
    const val TUNED = "jarvis_llama_armv82"

    /** The /proc/cpuinfo feature names the tuned build needs: dot product, int8 matrix, fp16. */
    val REQUIRED = listOf("asimddp", "i8mm", "asimdhp")

    /** The build loaded by [load] in this process, or empty before the first load. */
    @Volatile
    var loaded: String = ""
        private set

    /** True when every Features line in [cpuinfo] has all of [REQUIRED]. */
    fun tunedFits(cpuinfo: String?): Boolean {
        val lines = cpuinfo.orEmpty().lines()
            .filter { it.trimStart().startsWith("Features", ignoreCase = true) && it.contains(':') }
        if (lines.isEmpty()) return false
        return lines.all { line ->
            val flags = line.substringAfter(':').trim().split(Regex("\\s+")).toSet()
            REQUIRED.all { it in flags }
        }
    }

    /** The library to try first for [cpuinfo]. */
    fun pick(cpuinfo: String?): String = if (tunedFits(cpuinfo)) TUNED else GENERIC

    /**
     * Loads one build through [loader] (System.loadLibrary in the app): the
     * tuned one when it fits, falling back to the generic one when the tuned
     * file is missing. Called only from [LlamaEngine.create].
     */
    fun load(
        cpuinfo: () -> String? = { runCatching { File("/proc/cpuinfo").readText() }.getOrNull() },
        loader: (String) -> Unit,
    ) {
        val first = pick(cpuinfo())
        if (first == TUNED) {
            try {
                loader(TUNED)
                loaded = TUNED
                return
            } catch (_: UnsatisfiedLinkError) {
                // Not in this build: the generic one below.
            }
        }
        loader(GENERIC)
        loaded = GENERIC
    }

    /** A short line for the speed test, so a field test can tell which build ran. */
    fun line(): String = when (loaded) {
        TUNED -> "Engine build: tuned for newer Arm cores"
        GENERIC -> "Engine build: standard"
        else -> ""
    }
}
