package com.jarvis.client.net

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlin.math.abs

/**
 * "Update my phone", from chat or voice (the owner's ask of 2026-12-21). This
 * updates THIS PHONE'S app - not Atlas on the PC, which is [PhoneUpdate].
 *
 * The phone answers these words itself and sends nothing to the PC: it runs the
 * SAME check, download and verification the Platform checks buttons run
 * (platform/UpdateChecker.kt), then opens Android's own install prompt. Android
 * still asks; there is no silent install and no other download path.
 *
 * ONLY THE OWNER'S OWN WORDS reach [matches]: the chat box's Send, the Live
 * box's Send, and the transcript of the owner's own speech. Never a reply, a
 * shared item, a notification, a web page or an email.
 *
 * Asked on the PC instead, the PC cannot install anything: it sends one
 * `phone_update_offer` event with no words (backend jarvis_find_phone.py), and
 * the phone posts a notification the owner may tap ([parseOffer]).
 *
 * Pure Kotlin, no Android types, so `PhoneAppUpdateTest` runs it on a JVM.
 */
object PhoneAppUpdate {
    /** Whole sentences only, like every command the phone answers itself. */
    private val COMMAND = Regex(
        "(?:update|upgrade) (?:(?:my|the|this) )?(?:phone|android)(?: app)?" +
            "|(?:update|upgrade) (?:(?:my|the|this) )?(?:atlas|jarvis) app (?:on )?(?:(?:my|the|this) )?phone" +
            "|(?:update|upgrade) (?:atlas|jarvis) on (?:(?:my|the|this) )?(?:phone|android)",
    )

    fun matches(text: String?): Boolean {
        var s = text?.trim()?.lowercase() ?: return false
        s = s.trimEnd('.', '!', '?').trim().replace(Regex("\\s+"), " ")
        s = s.removePrefix("hey atlas").trimStart(',', ' ')
        s = s.removePrefix("atlas").trimStart(',', ' ')
        s = s.removePrefix("please ").removePrefix("can you ").removePrefix("could you ")
        s = s.removeSuffix(" please").removeSuffix(",").removeSuffix(" now").removeSuffix(" for me")
        return COMMAND.matches(s.trim())
    }

    // ------------------------------------------------------- what chat says

    const val CHECKING = "Checking GitHub for a newer version of this phone's app..."

    const val CHECKS_OFF =
        "\"Check for new versions\" is off on this phone, so I did not look. Turn it on under " +
            "Platform checks, then ask again. Nothing was downloaded."

    const val ALREADY_RUNNING = "I am already getting the update. Nothing new was started."

    const val PROMPT_OPENED =
        "Downloaded and checked. Android is now asking you to confirm the install - nothing is " +
            "installed until you say yes. If Android asks you to allow installs from Atlas first, " +
            "allow it, then ask me again."

    const val OPEN_TO_INSTALL =
        "Downloaded and checked, but Atlas was not on screen, so Android would not open its " +
            "install prompt. Say \"update my phone\" again with Atlas open, or press Install under " +
            "Platform checks. Nothing was installed."

    fun newest(version: String): String =
        "This phone already has the newest version ($version). Nothing was downloaded."

    fun couldNotCheck(why: String): String =
        "I could not check for a newer version, so I do not know if there is one. $why " +
            "Nothing was downloaded."

    fun found(line: String): String = "$line Downloading it now..."

    fun downloading(line: String, progress: String): String = "$line Downloading: $progress."

    fun refused(why: String): String = "I did not install anything. $why"

    /** A progress line is redrawn only when the tenth changes, not on every packet. */
    fun tenth(bytes: Long, total: Long): Int = if (total > 0) (bytes * 10 / total).toInt() else 0

    // ------------------------------------------------ the PC's offer event

    const val EVENT = "phone_update_offer"

    /** How far this phone's clock may be from the PC's `at`: a late offer is dropped. */
    const val FRESH_SECONDS = 120.0

    const val OFFER_TITLE = "Update Atlas on this phone?"
    const val OFFER_TEXT = "Asked for on your PC. Tap to check for a newer version; Android still asks before installing."

    data class Offer(val id: String, val at: Double)

    fun parseOffer(data: JsonObject?): Offer? {
        val id = (data?.get("id") as? JsonPrimitive)?.contentOrNull?.takeIf { it.isNotBlank() } ?: return null
        val at = (data["at"] as? JsonPrimitive)?.doubleOrNull ?: return null
        return Offer(id, at)
    }

    fun fresh(offer: Offer, nowSeconds: Double): Boolean = abs(nowSeconds - offer.at) <= FRESH_SECONDS
}
