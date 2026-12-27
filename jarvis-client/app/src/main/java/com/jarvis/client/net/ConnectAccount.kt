package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive

/**
 * Connecting an account from the phone (2026-12-23): the PC's connect card,
 * drawn here too. The typed values go to the PC over the paired Tailscale or
 * Meshnet connection, are signed with this phone's approval key, and end up in
 * the PC's Windows Credential Manager. This phone keeps none of them and logs
 * none of them.
 *
 * Only pure Kotlin here - the card's shape, the request bodies and the answers
 * - so the JVM tests hold every rule.
 */
object ConnectAccount {
    const val PENDING_PATH = "/api/connect-account/pending"
    const val CHALLENGE_PATH = "/api/connect-account/challenge"
    const val SAVE_PATH = "/api/connect-account/save"
    const val CANCEL_PATH = "/api/connect-account/cancel"

    /** The action the signature names; the PC's `jarvis_connect_account.SIGN_ACTION`. */
    const val SIGN_ACTION = "connect_account"

    data class Field(val name: String, val label: String, val secret: Boolean, val hint: String)

    data class Card(
        val id: String,
        val kind: String,
        val serviceLabel: String,
        val summary: String,
        val note: String,
        val modelNote: String,
        val fields: List<Field>,
        /** The short version of [summary] and [note]; empty on an older PC. */
        val points: List<String> = emptyList(),
        /** What to have or do before the boxes open, and the rarer cases. */
        val before: List<String> = emptyList(),
        val beforeMore: List<String> = emptyList(),
        /** The provider's page for those steps, or "". */
        val link: String = "",
    ) {
        /** A Google sign-in is finished in the PC's browser. */
        val finishOnPc: Boolean get() = kind == "signin_account"
        val removes: Boolean get() = kind == "remove_account"
        val title: String
            get() = when {
                removes -> "Remove $serviceLabel"
                finishOnPc -> "Sign in on your PC"
                else -> "Connect $serviceLabel"
            }
        val button: String get() = if (removes) "Remove it from the PC" else "Save on the PC"

        /** The words this phone signs, in the shape the signed approvals use. */
        fun item(): PendingItem = PendingItem(id = id, title = serviceLabel, action = SIGN_ACTION)

        fun wordsSha256(): String = SignedApproval.wordsSha256(id, SIGN_ACTION, serviceLabel, summary)
    }

    private fun JsonObject.text(key: String): String =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.content.orEmpty()

    private fun JsonObject.lines(key: String): List<String> =
        (this[key] as? JsonArray).orEmpty().mapNotNull {
            (it as? JsonPrimitive)?.takeIf { p -> p.isString }?.content?.takeIf(String::isNotBlank)
        }

    /** `GET /api/connect-account/pending`: the newest card first; unreadable rows are dropped. */
    fun cards(body: JsonObject?): List<Card> =
        (body?.get("cards") as? JsonArray).orEmpty().mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            val id = o.text("card_id")
            val label = o.text("service_label")
            if (id.isBlank() || label.isBlank()) return@mapNotNull null
            Card(
                id = id,
                kind = o.text("kind"),
                serviceLabel = label,
                summary = o.text("summary"),
                note = o.text("note"),
                modelNote = o.text("agent_claimed_note"),
                points = o.lines("points"),
                before = o.lines("before"),
                beforeMore = o.lines("before_more"),
                link = o.text("link").takeIf { it.startsWith("https://") }.orEmpty(),
                fields = (o["fields"] as? JsonArray).orEmpty().mapNotNull { f ->
                    val x = f as? JsonObject ?: return@mapNotNull null
                    val name = x.text("name")
                    if (name.isBlank()) return@mapNotNull null
                    Field(
                        name = name,
                        label = x.text("label").ifBlank { name },
                        secret = (x["secret"] as? JsonPrimitive)?.content == "true",
                        hint = x.text("hint"),
                    )
                },
            )
        }

    fun cardIdBody(cardId: String): String =
        JsonObject(mapOf("card_id" to JsonPrimitive(cardId))).toString()

    /** The save body. The values are in it and nowhere else. */
    fun saveBody(card: Card, typed: Map<String, String>, signature: SignedApproval.Signature): String {
        val values: Map<String, JsonElement> =
            if (card.removes) mapOf("confirm" to JsonPrimitive("remove"))
            else card.fields.associate { it.name to JsonPrimitive(typed[it.name].orEmpty()) }
        return JsonObject(
            mapOf(
                "card_id" to JsonPrimitive(card.id),
                "values" to JsonObject(values),
                "signature" to JsonObject(
                    mapOf(
                        "device" to JsonPrimitive(signature.device),
                        "nonce" to JsonPrimitive(signature.nonce),
                        "sig" to JsonPrimitive(signature.sig),
                    ),
                ),
            ),
        ).toString()
    }

    /** The first empty box's label, or null when every box has something. */
    fun emptyBox(card: Card, typed: Map<String, String>): String? =
        card.fields.firstOrNull { typed[it.name].isNullOrBlank() }?.label

    /** The PC's answer to a save, as one sentence. It never holds a value. */
    fun saveWords(code: Int, body: JsonObject?): String {
        if (code != 200) {
            return body?.text("error")?.takeIf { it.isNotBlank() } ?: "Not saved. Try again."
        }
        val said = body?.text("verify_words").orEmpty()
        val note = body?.text("note").orEmpty()
        val verb = if (body?.get("saved_to") == null) "" else "Saved on your PC. "
        return (verb + said + " " + note).trim().ifBlank { "Done." }
    }
}
