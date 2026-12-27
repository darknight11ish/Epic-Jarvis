package com.jarvis.client

import com.jarvis.client.net.ConnectAccount
import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.SignedApproval
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** The connect card on the phone (2026-12-23). */
class ConnectAccountTest {

    private fun json(text: String) = JarvisJson.parseToJsonElement(text) as JsonObject

    private val pending = json(
        """
        {"ok": true, "cards": [{"kind": "connect_account", "card_id": "ca_01", "service": "gmail",
          "service_label": "Gmail", "summary": "Reads your mail.", "note": "",
          "fields": [{"name": "username", "label": "Gmail address", "secret": false, "hint": ""},
                     {"name": "password", "label": "App password", "secret": true, "hint": "16 letters"}]},
          {"card_id": ""}]}
        """,
    )

    @Test
    fun `the PC's card is read, and a row without an id is dropped`() {
        val cards = ConnectAccount.cards(pending)
        assertEquals(1, cards.size)
        assertEquals("Connect Gmail", cards[0].title)
        assertEquals(listOf(false, true), cards[0].fields.map { it.secret })
        assertTrue(ConnectAccount.cards(json("""{"ok": false}""")).isEmpty())
    }

    @Test
    fun `the signature covers the card's id, service and summary`() {
        val card = ConnectAccount.cards(pending)[0]
        assertEquals(
            SignedApproval.wordsSha256("ca_01", "connect_account", "Gmail", "Reads your mail."),
            card.wordsSha256(),
        )
    }

    @Test
    fun `an empty box is named, and the save body carries the values and signature`() {
        val card = ConnectAccount.cards(pending)[0]
        assertEquals("App password", ConnectAccount.emptyBox(card, mapOf("username" to "a@b.c")))
        val typed = mapOf("username" to "a@b.c", "password" to "abcd", "extra" to "no")
        assertNull(ConnectAccount.emptyBox(card, typed))
        val body = json(ConnectAccount.saveBody(card, typed, SignedApproval.Signature("d1", "n", "s")))
        assertEquals(setOf("username", "password"), (body["values"] as JsonObject).keys)
        assertEquals(setOf("card_id", "values", "signature"), body.keys)
    }

    @Test
    fun `a remove card sends one fixed word and a sign-in card is for the PC`() {
        val remove = ConnectAccount.cards(
            json("""{"cards": [{"card_id": "ca_02", "kind": "remove_account", "service_label": "GitHub"}]}"""),
        )[0]
        val body = json(ConnectAccount.saveBody(remove, emptyMap(), SignedApproval.Signature("d1", "n", "s")))
        assertEquals(setOf("confirm"), (body["values"] as JsonObject).keys)
        val signin = remove.copy(kind = "signin_account")
        assertTrue(signin.finishOnPc)
        assertFalse(remove.finishOnPc)
    }

    @Test
    fun `the PC's refusal is shown in its own words`() {
        assertEquals("Lockdown is on.", ConnectAccount.saveWords(403, json("""{"error": "Lockdown is on."}""")))
        assertEquals("Not saved. Try again.", ConnectAccount.saveWords(500, null))
        assertEquals(
            "Saved on your PC. It works.",
            ConnectAccount.saveWords(200, json("""{"saved_to": ["x"], "verify_words": "It works."}""")),
        )
    }

    @Test
    fun `the steps to do first are read, and only a secure page link is kept`() {
        val card = ConnectAccount.cards(
            json(
                """{"cards": [{"card_id": "ca_1", "service_label": "Gmail",
                    "points": ["Read-only."], "before": ["Turn on 2-Step Verification."],
                    "before_more": ["No option? Work accounts hide it."],
                    "link": "https://myaccount.google.com/apppasswords"}]}""",
            ),
        ).single()
        assertEquals(listOf("Read-only."), card.points)
        assertEquals(listOf("Turn on 2-Step Verification."), card.before)
        assertEquals(1, card.beforeMore.size)
        assertEquals("https://myaccount.google.com/apppasswords", card.link)
        val odd = ConnectAccount.cards(
            json("""{"cards": [{"card_id": "ca_2", "service_label": "x", "link": "http://x.test"}]}"""),
        ).single()
        assertEquals("", odd.link)
        assertTrue(odd.before.isEmpty())
    }
}
