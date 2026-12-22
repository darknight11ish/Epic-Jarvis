package com.jarvis.client

import com.jarvis.client.net.ActionRules
import com.jarvis.client.net.JarvisJson
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * "Allow, ask or block" on the phone ([ActionRules], 2026-12-19), read from
 * what the PC REALLY answers: `contract/asks-first-cases.json`, written by
 * tools/gen_asks_first_cases.py from jarvis_asks_first.view() - byte for byte
 * the file the desktop's tests/action-rules.mjs reads.
 */
class ActionRulesTest {

    private val doc: JsonObject = run {
        val text = requireNotNull(javaClass.classLoader?.getResource("contract/asks-first-cases.json")) {
            "contract/asks-first-cases.json is missing - run tools/gen_asks_first_cases.py"
        }.readText()
        JarvisJson.parseToJsonElement(text) as JsonObject
    }
    private val cases = doc["cases"]!!.jsonObject
    private val switchable = doc["switchable"]!!.jsonArray.map { it.jsonPrimitive.content }

    private fun screen(case: String): ActionRules.Screen =
        requireNotNull(ActionRules.parse(cases[case]!!.jsonObject)) { "$case did not parse" }

    private fun rows(s: ActionRules.Screen) = s.groups.flatMap { it.rows }

    private fun row(s: ActionRules.Screen, action: String) = rows(s).first { it.action == action }

    private fun pick(list: List<ActionRules.Choice>, c: String) = list.first { it.choice == c }

    private fun why(key: String) =
        cases["pc_shipped"]!!.jsonObject["rules"]!!.jsonObject["why"]!!.jsonObject[key]!!.jsonPrimitive.content

    @Test
    fun `the PC's words and these fallbacks agree`() {
        val w = cases["pc_shipped"]!!.jsonObject["rules"]!!.jsonObject
        assertEquals(w["title"]!!.jsonPrimitive.content, ActionRules.TITLE)
        assertEquals(w["detail"]!!.jsonPrimitive.content, ActionRules.DETAIL)
        assertEquals(w["choices"]!!.jsonArray.map { it.jsonPrimitive.content }, ActionRules.CHOICES)
        for (c in ActionRules.CHOICES) {
            assertEquals(w["labels"]!!.jsonObject[c]!!.jsonPrimitive.content, ActionRules.LABELS[c])
        }
        for ((c, words) in ActionRules.CARD_WORDS) {
            assertEquals(w["card"]!!.jsonObject[c]!!.jsonPrimitive.content, words)
        }
    }

    @Test
    fun `every real answer is read and every row has three choices, at most one pressed`() {
        for (case in cases.keys) {
            val s = screen(case)
            assertTrue("$case has rows", rows(s).size > 50)
            for (r in rows(s)) {
                val list = ActionRules.choices(r, s, live = true)
                assertEquals(ActionRules.CHOICES, list.map { it.choice })
                assertTrue("${r.id}: at most one pressed", list.count { it.checked } <= 1)
            }
        }
    }

    @Test
    fun `running freely is only open on the short safe list, and only as a card`() {
        for (case in cases.keys) {
            val s = screen(case)
            for (r in rows(s)) {
                val allow = pick(ActionRules.choices(r, s, live = true), "allow")
                if (!allow.disabled && !allow.checked) {
                    assertTrue("$case ${r.action} offered to run freely", r.action in switchable)
                    assertTrue("$case ${r.action} must be a card press", allow.card)
                }
            }
        }
    }

    @Test
    fun `never is never a card and never held on a stale link`() {
        val s = screen("phone_shipped")
        for (r in rows(s)) {
            val block = pick(ActionRules.choices(r, s, live = false), "block")
            assertFalse(r.id, block.card)
            if (r.rule.now != null && "block" !in r.rule.off) assertFalse("${r.id} held", block.disabled)
        }
    }

    @Test
    fun `money, devices and sending stay locked with the PC's reason`() {
        val s = screen("phone_shipped")
        for ((action, key) in listOf("spend_money" to "money", "home_control" to "device", "send_email" to "out")) {
            val allow = pick(ActionRules.choices(row(s, action), s, live = true), "allow")
            assertTrue(action, allow.disabled)
            assertEquals(action, why(key), allow.line)
        }
        val loosen = pick(ActionRules.choices(row(s, "loosen_what_asks_first"), s, live = true), "block")
        assertTrue(loosen.disabled)
        assertEquals(why("no_block"), loosen.line)
    }

    @Test
    fun `a card press is held while the link is stale or a card waits`() {
        val s = screen("phone_shipped")
        val r = ActionRules.Row("calendar_read", "calendar_read", "Read your calendar",
            ActionRules.Rule("ask", "", emptyMap(), listOf("allow")))
        val live = pick(ActionRules.choices(r, s, live = true), "allow")
        assertTrue(live.card)
        assertFalse(live.disabled)
        val stale = pick(ActionRules.choices(r, s, live = false), "allow")
        assertTrue(stale.disabled)
        assertEquals(ActionRules.STALE, stale.line)
        val waiting = s.copy(waiting = "Read your calendar")
        assertEquals(ActionRules.WAITING, pick(ActionRules.choices(r, waiting, live = true), "allow").line)
        assertFalse(pick(ActionRules.choices(r, waiting, live = true), "block").disabled)
    }

    @Test
    fun `what ships switched off stays off`() {
        val s = screen("phone_shipped")
        val list = ActionRules.choices(row(s, "open_public_tunnel"), s, live = true)
        assertTrue(pick(list, "block").checked)
        assertTrue(pick(list, "ask").disabled)
        assertTrue(pick(list, "allow").disabled)
        assertEquals(why("shipped_never"), pick(list, "ask").line)
    }

    @Test
    fun `the body is the action and the choice, and nothing else`() {
        assertEquals("{\"action\":\"send_email\",\"choice\":\"block\"}", ActionRules.body("send_email", "block"))
        assertNull(ActionRules.body("send_email", "maybe"))
        assertNull(ActionRules.body("", "block"))
    }

    @Test
    fun `an older PC with no rules is not available, never guessed`() {
        val older = cases["pc_shipped"]!!.jsonObject.toMutableMap()
        older.remove("rules")
        assertNull(ActionRules.parse(JsonObject(older)))
        assertNotNull(ActionRules.parse(cases["pc_shipped"]!!.jsonObject))
    }
}
