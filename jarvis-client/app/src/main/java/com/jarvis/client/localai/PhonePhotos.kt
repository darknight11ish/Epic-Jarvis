package com.jarvis.client.localai

import java.util.Locale

/**
 * Asking about a photo with no PC (2026-12-27, the owner's pick from the
 * Android competitors study: "photo questions first").
 *
 * The photo is the one the owner attached to their own message. It goes only
 * into the phone's own model, on this phone: never to the PC (which is off or
 * out of reach at that moment), never to the free cloud, never into the "keep
 * for my PC" list, and it is not written to disk.
 *
 * Only a model that can look at pictures can answer: Google's Gemma 4 and
 * Gemma 3n files for LiteRT-LM (`.litertlm`). llama.cpp (`.gguf`) files on
 * this phone are text only.
 *
 * Pure Kotlin: `PhonePhotosTest` runs it on a plain JVM.
 */
object PhonePhotos {

    /** Model names whose LiteRT-LM file takes a picture, lower case. */
    private val PICTURE_MODELS = listOf("gemma-4", "gemma4", "gemma-3n", "gemma3n")

    /** True when the model file called [name] can look at a photo. */
    fun takesPictures(name: String): Boolean {
        val lower = name.lowercase(Locale.ROOT)
        if (!PhoneEngine.isLiteRt(lower)) return false
        return PICTURE_MODELS.any { it in lower }
    }

    /** True when at least one of [names] can look at a photo. */
    fun anyTakesPictures(names: Collection<String>): Boolean = names.any { takesPictures(it) }

    /**
     * The picture's own bytes out of the `data:image/...;base64,` address the
     * chat carries it as, or null when it is not one.
     */
    fun bytes(dataUri: String?): ByteArray? {
        if (dataUri == null || !dataUri.startsWith("data:image/")) return null
        val at = dataUri.indexOf(";base64,")
        if (at < 0) return null
        return runCatching { java.util.Base64.getDecoder().decode(dataUri.substring(at + 8)) }
            .getOrNull()
            ?.takeIf { it.isNotEmpty() }
    }

    /** Added to the phone model's instructions when a photo comes with the question. */
    const val SYSTEM_LINE =
        "The owner attached a photo to this message. Answer from what you can see in it. " +
            "If you cannot see or read something clearly, say so instead of guessing."

    /** Said when a photo is asked about and no model on this phone can see it. */
    const val NEED_MODEL =
        "No model on this phone can look at photos, so nothing was answered. Download Gemma 4 E2B " +
            "on the Local AI screen and turn the phone's model on."

    /** Under the box while a photo waits and this phone will be the one to look at it. */
    const val ATTACHED_LINE = "Photo ready. This phone will look at it, not your PC."

    /** Said when the loaded model cannot look at a photo after all. */
    const val CANNOT_SEE =
        "That model cannot look at photos, so nothing was answered."
}
