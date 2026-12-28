package com.jarvis.client

import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.PendingItem
import com.jarvis.client.service.ApprovalNotificationPolicy
import com.jarvis.client.service.ApprovalNotificationPolicy.Action
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * What an Android approval notification may offer.
 *
 * THE RULE SINCE 2026-12-13 (the owner's choice, which replaced his
 * 2026-11-02 notification Approve): every Approve opens the card first. A
 * notification offers Review in Atlas and, where the desktop allows refusing
 * without reading, Deny - and nothing that approves, in any state. The words
 * a notification shows are the PC's `notice`, built from the action's name and
 * never from what the card would change, so a yes from the shade is a yes to
 * something the owner has not seen.
 *
 * Held here:
 *  - there is no approve value at all, so no branch can draw one;
 *  - Review is offered for every kind of card the old rule let the shade
 *    approve (small read-only, write, send-file) and for every kind it
 *    already sent to the app;
 *  - Deny follows `notice.deny_ok`, exactly as before;
 *  - the lock screen's public words and the cancel-on-clear rule are kept;
 *  - no notification code path sends an approval.
 *
 * The policy is pure Kotlin on purpose: these are the rules that must not
 * depend on a phone, a notification shade or a system prompt being present.
 */
class ApprovalNotificationPolicyTest {

    private fun item(json: String): PendingItem =
        JarvisJson.decodeFromString(PendingItem.serializer(), json)

    /** A card with the given action and risk row; everything else minimal. */
    private fun card(
        id: String,
        action: String,
        risk: String = """{"reversible":"yes","reach":"local","swipe_ok":true,"classified":true}""",
        extra: String = "",
        detail: String = "A short change.",
    ): PendingItem = item(
        """{"id":"$id","title":"Atlas wants to do a thing","summary":"A short summary.",
             "tier":"ask","detail":"$detail","action":"$action","risk":$risk$extra}""",
    )

    /**
     * `search_the_web` is on SecurityRules.SMALL_ACTIONS and changes nothing.
     * Before 2026-12-13 this was the card a notification tap could approve by
     * itself, with App lock off.
     */
    private fun smallCard(id: String = "s1") = card(id, "search_the_web")

    /** A local, reversible write: the old rule opened the app and approved at once. */
    private fun writeCard(id: String = "w1") = card(id, "setting_change")

    private fun plan(item: PendingItem) = ApprovalNotificationPolicy.plan(item)

    // -------------------------------------------------------- the 2026-12-13 rule

    @Test
    fun `a notification has no approve button to draw`() {
        // The whole rule in one line: the only buttons that exist are the two
        // that cannot give an approval. A future branch in the notifier has
        // nothing to put an Approve back with.
        assertEquals(setOf(Action.REVIEW, Action.DENY), Action.values().toSet())
    }

    @Test
    fun `a small read-only card is reviewed in Atlas, not approved from the shade`() {
        assertEquals(listOf(Action.REVIEW, Action.DENY), plan(smallCard()).actions)
    }

    @Test
    fun `every kind of card gets Review and Deny, and nothing else`() {
        val send = card(
            "f1",
            "send_file_to_phone",
            """{"reversible":"no","reach":"outbound","swipe_ok":false,"classified":true}""",
        )
        val checked = card("p1", "product_check")
        assertTrue("product_check is on the always-checked list", checked.alwaysChecked)
        val choice = card(
            "c1",
            "ambiguous_plan",
            extra = ""","options":[{"id":"a","label":"One","summary":"One","weight":"normal"},
                              {"id":"b","label":"Two","summary":"Two","weight":"normal"}]""",
        )
        assertTrue("two plans", choice.needsChoice)
        val blank = card("n1", "search_the_web", detail = "")
        val long = card("l1", "search_the_web", detail = "x".repeat(500))
        for (c in listOf(smallCard(), writeCard(), send, checked, choice, blank, long)) {
            assertEquals(
                "${c.id} (${c.action}): Review first, then Deny",
                listOf(Action.REVIEW, Action.DENY),
                plan(c).actions,
            )
        }
    }

    @Test
    fun `Deny is dropped when the desktop says refusing is not safe, and Review stays`() {
        val card = item(
            """{"id":"n1","title":"A thing","action":"search_the_web",
                 "risk":{"reversible":"yes","reach":"local","swipe_ok":true,"classified":true},
                 "notice":{"title":"A thing","body":"Nothing has happened yet.","deny_ok":false}}""",
        )
        assertEquals(listOf(Action.REVIEW), plan(card).actions)
    }

    @Test
    fun `the desktop's approve_ok hint cannot add an approve`() {
        val card = item(
            """{"id":"n2","title":"A thing","action":"search_the_web",
                 "risk":{"reversible":"yes","reach":"local","swipe_ok":true,"classified":true},
                 "notice":{"title":"A thing","body":"Nothing has happened yet.","deny_ok":true,"approve_ok":true}}""",
        )
        assertEquals(listOf(Action.REVIEW, Action.DENY), plan(card).actions)
    }

    // ------------------------------------------------- what stays from before

    @Test
    fun `the public version says exactly what the owner asked for`() {
        assertEquals("Atlas: 1 approval waiting", ApprovalNotificationPolicy.PUBLIC_WORDS)
    }

    @Test
    fun `a card that clears takes its notification with it`() {
        val a = smallCard("a")
        val b = smallCard("b")
        assertEquals(
            setOf("a"),
            ApprovalNotificationPolicy.cleared(listOf("a", "b"), listOf(b)),
        )
        assertEquals(
            "the whole drawer goes when the queue empties",
            setOf("a", "b"),
            ApprovalNotificationPolicy.cleared(listOf("a", "b"), emptyList()),
        )
        assertTrue(
            ApprovalNotificationPolicy.cleared(listOf("a", "b"), listOf(a, b)).isEmpty(),
        )
    }

    // ------------------------------------------------- what the code must wire

    private fun source(rel: String): String =
        SourceFile.read("jarvis-client/app/src/main/java/com/jarvis/client/$rel")

    /** Code lines only: the comments explain what was removed and would trip a search. */
    private fun code(rel: String): String =
        source(rel).lines().filterNot {
            val s = it.trim()
            s.startsWith("//") || s.startsWith("*") || s.startsWith("/*")
        }.joinToString("\n")

    /** A call that would send a yes: `decide(..., approve = true)`, any spelling of decide. */
    private val approving = Regex("""\bdecide\w*\([^)]*approve\s*=\s*true""")

    @Test
    fun `the approving pattern really matches the card's own approve`() {
        // Not vacuous: the same pattern finds the one real approve, in the
        // card's own path in MainActivity.
        assertTrue(approving.containsMatchIn(code("MainActivity.kt")))
    }

    @Test
    fun `the notifier draws private, with the redacted public version, from the policy`() {
        val src = source("service/ApprovalNotifier.kt")
        assertTrue(src.contains("setVisibility(NotificationCompat.VISIBILITY_PRIVATE)"))
        assertTrue(src.contains("setPublicVersion(redacted(context))"))
        assertTrue(src.contains("ApprovalNotificationPolicy.PUBLIC_WORDS"))
        assertTrue("the buttons come from the tested policy", src.contains("ApprovalNotificationPolicy.plan(item)"))
        assertTrue(
            "a card that clears must cancel its notification through the tested rule",
            src.contains("ApprovalNotificationPolicy.cleared("),
        )
        assertFalse("the Approve label is gone", src.contains("approval_approve_action"))
    }

    @Test
    fun `no notification code path can approve`() {
        // The notifier and the service that receives its actions send no yes;
        // the activity keeps no notification-approve state. A sent approval
        // can only come from the card's own button now.
        for (rel in listOf("service/ApprovalNotifier.kt", "service/EventService.kt")) {
            assertFalse("$rel must not send an approval", approving.containsMatchIn(code(rel)))
        }
        val event = code("service/EventService.kt")
        assertFalse("the service has no approve action", event.contains("APPROVE_FROM_NOTIFICATION"))
        assertFalse(event.contains("approveFromNotification"))
        val main = code("MainActivity.kt")
        assertFalse("the activity has no notification approve state", main.contains("approveFromNotification"))
        assertFalse("approveItem has no notification flavour", main.contains("fromNotification"))
    }

    @Test
    fun `an old build's Approve intent only opens the card`() {
        val main = code("MainActivity.kt")
        val at = main.indexOf("private fun readApprovalIntent(")
        assertTrue("readApprovalIntent exists", at >= 0)
        val end = main.indexOf("\n    private fun ", at + 1).let { if (it > at) it else main.length }
        val reader = main.substring(at, end)
        assertTrue(reader.contains("InternalLaunch.OLD_APPROVE_ACTION"))
        assertTrue("it focuses the card", reader.contains("focusApproval.value ="))
        for (forbidden in listOf("decide", "approveItem", "approve = true", "EXTRA_PROOF")) {
            assertFalse("readApprovalIntent must not use $forbidden", reader.contains(forbidden))
        }
    }

    @Test
    fun `an unchanged card is not posted again`() {
        val mark = ApprovalNotificationPolicy.mark("t", "b", loud = true, deny = true, locked = false)
        assertTrue(ApprovalNotificationPolicy.needsPost(null, mark))
        assertFalse(ApprovalNotificationPolicy.needsPost(mark, mark))
        val locked = ApprovalNotificationPolicy.mark("t", "b", loud = true, deny = true, locked = true)
        assertTrue(ApprovalNotificationPolicy.needsPost(mark, locked))
    }

    @Test
    fun `the app buzzes only when the notification will not`() {
        assertFalse(ApprovalNotificationPolicy.arrivalNeedsHaptic(emptyList(), true))
        assertFalse(ApprovalNotificationPolicy.arrivalNeedsHaptic(listOf(true), true))
        assertFalse(ApprovalNotificationPolicy.arrivalNeedsHaptic(listOf(false, true), true))
        assertTrue(ApprovalNotificationPolicy.arrivalNeedsHaptic(listOf(false), true))
        assertTrue(ApprovalNotificationPolicy.arrivalNeedsHaptic(listOf(true), false))
    }
}
