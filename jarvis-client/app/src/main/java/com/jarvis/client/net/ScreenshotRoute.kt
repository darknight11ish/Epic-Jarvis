package com.jarvis.client.net

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive

/**
 * "Allow screenshots" / "block screenshots again" by chat: the answer's
 * `X-Jarvis-Route` carries `screenshots: "allow"` or `"block"`. The PC cannot
 * read or write this phone's Security settings, so it only names the wish and
 * the phone applies it to its own `Security.allowCapture` through the same
 * path as the Security screen (`MainActivity.changeSecurity`): allowing
 * loosens, so it asks for the fingerprint or PIN first; blocking is instant.
 * Anything else is ignored - a mistaken or hostile header can do no more
 * than ask the owner a question they can cancel.
 */
object ScreenshotRoute {
    const val ALLOW = "allow"
    const val BLOCK = "block"

    /** `true` = allow, `false` = block, null = the header named nothing usable. */
    fun fromRoute(header: String?): Boolean? {
        if (header.isNullOrBlank()) return null
        val root = runCatching { JarvisJson.parseToJsonElement(header.trim()) as? JsonObject }
            .getOrNull() ?: return null
        val word = (root["screenshots"] as? JsonPrimitive)?.takeIf { it.isString }?.content
        return when (word) {
            ALLOW -> true
            BLOCK -> false
            else -> null
        }
    }
}
