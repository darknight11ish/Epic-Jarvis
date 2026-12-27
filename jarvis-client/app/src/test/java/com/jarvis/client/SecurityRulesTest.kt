package com.jarvis.client

import com.jarvis.client.data.ApprovalCheck
import com.jarvis.client.data.CheckAvailability
import com.jarvis.client.data.CheckMethod
import com.jarvis.client.data.CheckOutcome
import com.jarvis.client.data.LockSession
import com.jarvis.client.data.RelockAfter
import com.jarvis.client.data.Security
import com.jarvis.client.data.SecurityRules
import com.jarvis.client.data.SecurityRules.Verdict
import com.jarvis.client.net.PendingItem
import com.jarvis.client.net.Raised
import com.jarvis.client.net.Risk
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The phone's lock and fingerprint settings (data/Security.kt): which
 * approvals ask, what a phone with no screen lock does, what counts as
 * loosening, and when the app locks again.
 */
class SecurityRulesTest {

    private val safe = PendingItem(
        id = "s",
        risk = Risk(reversible = "yes", reach = "local", swipeOk = true, classified = true),
    )
    private val outbound = PendingItem(
        id = "o",
        risk = Risk(reversible = "yes", reach = "outbound", classified = true),
    )
    private val irreversible = PendingItem(
        id = "i",
        risk = Risk(reversible = "no", reach = "local", classified = true),
    )
    private val unclassified = PendingItem(id = "u")
    private val rushed = PendingItem(
        id = "r",
        risk = Risk(reversible = "yes", reach = "local", swipeOk = true, classified = true),
        raised = Raised(code = "rushed", quote = "hurry", countToday = 1),
    )

    // ---------------------------------------------------------- defaults --

    @Test
    fun `the defaults are the shipped ones`() {
        val d = Security()
        assertFalse(d.appLock)
        assertEquals(RelockAfter.ONE_MINUTE, d.relockAfter)
        // ApprovalCheck.SMALL is the owner's request of 2026-11-01 and the
        // shipped default since it. RISKY stays a choice: it is today's rule.
        assertEquals(ApprovalCheck.SMALL, d.approvals)
        assertFalse(d.privateLists)
        assertEquals(CheckMethod.FINGERPRINT_OR_PIN, d.method)
        assertFalse(d.anyLockOn)
    }

    @Test
    fun `today's rule asks for outbound, irreversible, unclassified and rushed`() {
        assertTrue(SecurityRules.riskyByToday(outbound))
        assertTrue(SecurityRules.riskyByToday(irreversible))
        assertTrue(SecurityRules.riskyByToday(unclassified))
        assertTrue(SecurityRules.riskyByToday(rushed))
        assertFalse(SecurityRules.riskyByToday(safe))
    }

    @Test
    fun `every approval asks for the check, and risky only never asks for less than today`() {
        val every = Security(approvals = ApprovalCheck.EVERY)
        val riskyOnly = Security(approvals = ApprovalCheck.RISKY)
        for (item in listOf(safe, outbound, irreversible, unclassified, rushed)) {
            assertTrue(SecurityRules.approvalNeedsCheck(every, item))
            assertEquals(SecurityRules.riskyByToday(item), SecurityRules.approvalNeedsCheck(riskyOnly, item))
        }
    }

    // ------------------------------------------------ the small cards ----

    /** The owner's own example: one web search, outbound and undoable. */
    private val search = PendingItem(
        id = "w",
        action = "search_the_web",
        risk = Risk(reversible = "yes", reach = "outbound", classified = true),
    )

    /** A local read: NOT risky today, and small all the same. */
    private val calendarRead = PendingItem(
        id = "c",
        action = "calendar_read",
        risk = Risk(reversible = "yes", reach = "local", classified = true),
    )

    @Test
    fun `a small card is a read-only action the gate says changes nothing`() {
        assertTrue(SecurityRules.isSmall(search))
        assertTrue(SecurityRules.isSmall(calendarRead))
        // Outbound, so still risky: small and risky are two different answers.
        assertTrue(SecurityRules.riskyByToday(search))
        assertFalse(SecurityRules.riskyByToday(calendarRead))
        // The same action, but the gate says it cannot be undone: not small.
        assertFalse(SecurityRules.isSmall(search.copy(risk = Risk(reversible = "no", reach = "outbound", classified = true))))
        // Not classified: not small (the fail-closed direction).
        assertFalse(SecurityRules.isSmall(search.copy(risk = Risk(reversible = "yes", reach = "outbound", classified = false))))
        // A rush latch: not small.
        assertFalse(SecurityRules.isSmall(search.copy(raised = Raised(code = "rushed", quote = "hurry", countToday = 1))))
        // A write, a spend, a send, a delete, a service stop: never on the list.
        for (action in listOf("send_email", "spend_money", "docker_service_stop", "delete_calendar_event", "")) {
            assertFalse(action, SecurityRules.isSmall(search.copy(action = action)))
        }
        // No action at all (the shapes the older tests build): not small.
        assertFalse(SecurityRules.isSmall(outbound))
    }

    @Test
    fun `the default leaves the small cards alone and every other risky card still asks`() {
        val shopping = Security()
        assertFalse(SecurityRules.approvalNeedsCheck(shopping, search))
        assertFalse(SecurityRules.approvalNeedsCheck(shopping, calendarRead))
        // Everything risky that is not small still asks, exactly as today.
        for (item in listOf(outbound, irreversible, unclassified, rushed)) {
            assertTrue(SecurityRules.approvalNeedsCheck(shopping, item))
        }
        // "Risky only" is today's rule, small cards included.
        val riskyOnly = Security(approvals = ApprovalCheck.RISKY)
        assertTrue(SecurityRules.approvalNeedsCheck(riskyOnly, search))
        // "Every approval" asks even for the local reads.
        val every = Security(approvals = ApprovalCheck.EVERY)
        assertTrue(SecurityRules.approvalNeedsCheck(every, calendarRead))
    }

    @Test
    fun `Maximum on the PC turns the small-card skip off and never saves it`() {
        val mine = Security()
        val max = SecurityRules.underLevel(mine, true)
        assertEquals(ApprovalCheck.RISKY, max.approvals)
        assertEquals(ApprovalCheck.SMALL, mine.approvals)
        // The web search the default waves through now asks, and takes the signed path.
        assertTrue(SecurityRules.approvalNeedsCheck(max, search))
        assertTrue(SecurityRules.approveTakesSignedPath(max, search))
        assertNotNull(SecurityRules.approveCheckWords(max, search))
        // A stricter choice of the owner's stays, and no other level changes anything.
        val every = Security(approvals = ApprovalCheck.EVERY)
        assertEquals(every, SecurityRules.underLevel(every, true))
        assertEquals(mine, SecurityRules.underLevel(mine, false))
    }

    @Test
    fun `a card that must not ask is never signed either`() {
        // A signature can only be made after a fingerprint, so the signed path
        // follows the check, not the risk flag.
        assertFalse(SecurityRules.approveTakesSignedPath(Security(), search))
        assertTrue(SecurityRules.approveTakesSignedPath(Security(approvals = ApprovalCheck.RISKY), search))
        assertFalse(SecurityRules.approveTakesSignedPath(Security(), calendarRead))
        assertTrue(SecurityRules.approveTakesSignedPath(Security(approvals = ApprovalCheck.EVERY), outbound))
    }

    @Test
    fun `moving down the three choices loosens, moving up does not`() {
        val small = Security()
        val riskyOnly = Security(approvals = ApprovalCheck.RISKY)
        val every = Security(approvals = ApprovalCheck.EVERY)
        assertTrue(SecurityRules.loosens(riskyOnly, small))    // today's rule -> small
        assertTrue(SecurityRules.loosens(every, riskyOnly))
        assertTrue(SecurityRules.loosens(every, small))
        assertFalse(SecurityRules.loosens(small, riskyOnly))   // stricter: instant
        assertFalse(SecurityRules.loosens(small, every))
        assertFalse(SecurityRules.loosens(riskyOnly, every))
    }

    // ------------------------------------------------- no screen lock ----

    @Test
    fun `no lock, no risky approval - even with nothing turned on`() {
        // The owner's decision of 2026-09-25. It used to go through unchecked.
        val v = SecurityRules.afterApprovalCheck(Security(), CheckOutcome.UNAVAILABLE)
        assertEquals(Verdict.Stop(SecurityRules.NO_SCREEN_LOCK, offerLockSettings = true), v)
        val say = SecurityRules.NO_SCREEN_LOCK
        assertTrue(say, say.startsWith("Nothing was approved."))
        assertTrue(say, "risky approvals are refused until it has one" in say)
        assertTrue(say, "Settings (Security, Screen lock)" in say)
        // The notice that shows it offers the button; nothing else does.
        assertTrue(SecurityRules.offersLockSettings(say))
        assertFalse(SecurityRules.offersLockSettings(SecurityRules.CHECK_NOT_SHOWN))
        assertFalse(SecurityRules.offersLockSettings(null))
        assertFalse(SecurityRules.offersLockSettings("Nothing was approved."))
    }

    @Test
    fun `the Security screen warns about a missing screen lock even with nothing turned on`() {
        val none = SecurityRules.noCheckWarning(Security())
        assertTrue(none, none.startsWith("Risky approvals are refused for now."))
        assertTrue(none, "screen lock" in none)
        val locked = SecurityRules.noCheckWarning(Security(appLock = true))
        assertTrue(locked, locked.startsWith("Approvals that need the check are refused for now"))
    }

    @Test
    fun `with any lock on, a phone with no screen lock refuses and says how to fix it`() {
        val turnedOn = listOf(
            Security(appLock = true),
            Security(approvals = ApprovalCheck.EVERY),
            Security(privateLists = true),
            Security(method = CheckMethod.FINGERPRINT_ONLY),
        )
        for (s in turnedOn) {
            val v = SecurityRules.afterApprovalCheck(s, CheckOutcome.UNAVAILABLE)
            assertTrue("$s", v is Verdict.Stop)
            assertTrue("$s", (v as Verdict.Stop).offerLockSettings)
            assertTrue("$s", SecurityRules.offersLockSettings(v.say))
            val say = v.say!!
            assertTrue(say, say.startsWith("Nothing was approved."))
            if (s.method == CheckMethod.FINGERPRINT_ONLY) {
                assertTrue(say, "Add a fingerprint" in say)
            } else {
                assertTrue(say, "screen lock" in say)
            }
        }
    }

    @Test
    fun `a cancelled check stops quietly and a check that did not show says so`() {
        val s = Security(appLock = true)
        assertEquals(Verdict.Stop(null), SecurityRules.afterApprovalCheck(s, CheckOutcome.CANCELLED))
        assertEquals(Verdict.Stop(SecurityRules.CHECK_NOT_SHOWN), SecurityRules.afterApprovalCheck(s, CheckOutcome.FAILED))
        assertEquals(Verdict.Go, SecurityRules.afterApprovalCheck(s, CheckOutcome.CONFIRMED))
    }

    @Test
    fun `loosening, unlocking or showing needs a real confirmation`() {
        val m = CheckMethod.FINGERPRINT_OR_PIN
        assertEquals(Verdict.Go, SecurityRules.afterOwnerCheck(m, CheckOutcome.CONFIRMED, "nothing was changed"))
        assertEquals(Verdict.Stop(null), SecurityRules.afterOwnerCheck(m, CheckOutcome.CANCELLED, "nothing was changed"))
        val none = SecurityRules.afterOwnerCheck(m, CheckOutcome.UNAVAILABLE, "nothing was changed")
        assertEquals("Nothing was changed.", ((none as Verdict.Stop).say!!).substringBefore(" This"))
        val failed = SecurityRules.afterOwnerCheck(m, CheckOutcome.FAILED, "nothing was changed")
        assertTrue((failed as Verdict.Stop).say!!.contains("so nothing was changed."))
    }

    // ------------------------------------------------------ loosening ----

    @Test
    fun `each loosening is caught, one field at a time`() {
        val strict = Security(
            appLock = true,
            relockAfter = RelockAfter.NOW,
            approvals = ApprovalCheck.EVERY,
            privateLists = true,
            method = CheckMethod.FINGERPRINT_ONLY,
        )
        assertTrue(SecurityRules.loosens(strict, strict.copy(appLock = false)))
        assertTrue(SecurityRules.loosens(strict, strict.copy(relockAfter = RelockAfter.ONE_MINUTE)))
        assertTrue(SecurityRules.loosens(strict, strict.copy(approvals = ApprovalCheck.RISKY)))
        assertTrue(SecurityRules.loosens(strict, strict.copy(privateLists = false)))
        assertTrue(SecurityRules.loosens(strict, strict.copy(method = CheckMethod.FINGERPRINT_OR_PIN)))
        assertFalse(SecurityRules.loosens(strict, strict))
    }

    @Test
    fun `each tightening is instant`() {
        val loose = Security(relockAfter = RelockAfter.FIFTEEN_MINUTES)
        assertFalse(SecurityRules.loosens(loose, loose.copy(appLock = true)))
        assertFalse(SecurityRules.loosens(loose, loose.copy(relockAfter = RelockAfter.FIVE_MINUTES)))
        assertFalse(SecurityRules.loosens(loose, loose.copy(approvals = ApprovalCheck.EVERY)))
        assertFalse(SecurityRules.loosens(loose, loose.copy(privateLists = true)))
        assertFalse(SecurityRules.loosens(loose, loose.copy(method = CheckMethod.FINGERPRINT_ONLY)))
    }

    @Test
    fun `a change that tightens one thing and loosens another still needs the check`() {
        val from = Security(appLock = true)
        assertTrue(SecurityRules.loosens(from, Security(appLock = false, approvals = ApprovalCheck.EVERY)))
    }

    @Test
    fun `a lock the phone cannot check is refused before it can lock the owner out`() {
        val on = Security(appLock = true)
        assertNull(SecurityRules.refuseTightening(on, CheckAvailability.READY))
        assertNotNull(SecurityRules.refuseTightening(on, CheckAvailability.NOT_SET_UP))
        assertNotNull(SecurityRules.refuseTightening(on, CheckAvailability.NO_HARDWARE))
        val fp = Security(method = CheckMethod.FINGERPRINT_ONLY)
        assertTrue(SecurityRules.refuseTightening(fp, CheckAvailability.NOT_SET_UP)!!.startsWith("Add a fingerprint"))
        // Everything off needs nothing from the phone.
        assertNull(SecurityRules.refuseTightening(Security(), CheckAvailability.NO_HARDWARE))
    }

    @Test
    fun `the Checks summary says what is on in plain words`() {
        assertTrue(SecurityRules.summary(Security()).startsWith("Off."))
        assertEquals(
            "App lock on (5 min), every approval asks, memory lists hidden, fingerprint only.",
            SecurityRules.summary(
                Security(true, RelockAfter.FIVE_MINUTES, ApprovalCheck.EVERY, true, CheckMethod.FINGERPRINT_ONLY),
            ),
        )
        // The default since 2026-11-01 says what it leaves alone, and the
        // stricter choice keeps its own sentence: both are checked.
        assertEquals(
            "App lock off, risky approvals ask, apart from small ones, memory lists hidden.",
            SecurityRules.summary(Security(privateLists = true)),
        )
        assertEquals(
            "App lock off, risky approvals ask, memory lists hidden.",
            SecurityRules.summary(Security(privateLists = true, approvals = ApprovalCheck.RISKY)),
        )
        assertTrue(
            SecurityRules.summary(Security())
                .startsWith("Off. Your fingerprint or PIN is asked for risky approvals only, apart from"),
        )
    }

    // -------------------------------------------------------- storage ----

    @Test
    fun `settings survive the round trip, and unreadable ones fall back to the default`() {
        val s = Security(true, RelockAfter.FIVE_MINUTES, ApprovalCheck.EVERY, true, CheckMethod.FINGERPRINT_ONLY)
        val stored = SecurityRules.toStored(s)
        assertEquals(s, SecurityRules.fromStored { stored[it] })
        assertEquals(Security(), SecurityRules.fromStored { null })
        assertEquals(Security(), SecurityRules.fromStored { "garbage" })
    }

    @Test
    fun `the small choice is saved by its own word and an unreadable one is the default`() {
        // A phone that has chosen "Small cards" keeps it; one that has never
        // chosen, or saved something unreadable, is the shipped default.
        val small = Security(approvals = ApprovalCheck.SMALL)
        val stored = SecurityRules.toStored(small)
        assertEquals(small, SecurityRules.fromStored { stored[it] })
        assertEquals("small", stored[SecurityRules.KEY_APPROVALS])
        assertEquals(ApprovalCheck.SMALL, ApprovalCheck.fromWire("small"))
        assertEquals(ApprovalCheck.SMALL, ApprovalCheck.fromWire(null))
        assertEquals(ApprovalCheck.SMALL, ApprovalCheck.fromWire("nonsense"))
        assertEquals(ApprovalCheck.RISKY, ApprovalCheck.fromWire("risky"))
        assertEquals(ApprovalCheck.EVERY, ApprovalCheck.fromWire("every"))
    }

    // ---------------------------------------------------- lock session ----

    @Test
    fun `a fresh process starts locked when the app lock is on, and open when it is off`() {
        val session = LockSession()
        assertTrue(session.locked(Security(appLock = true)))
        assertFalse(session.locked(Security()))
    }

    @Test
    fun `it locks again only after the chosen time away`() {
        val s = Security(appLock = true, relockAfter = RelockAfter.ONE_MINUTE)
        val session = LockSession().apply { unlock() }
        session.left(1_000)
        session.returned(1_000 + 59_999, s)
        assertFalse(session.locked(s))
        session.left(100_000)
        session.returned(100_000 + 60_000, s)
        assertTrue(session.locked(s))
    }

    @Test
    fun `straight away locks on any time out of sight`() {
        val s = Security(appLock = true, relockAfter = RelockAfter.NOW)
        val session = LockSession().apply { unlock() }
        session.left(5)
        session.returned(5, s)
        assertTrue(session.locked(s))
    }

    @Test
    fun `a clock that goes backwards locks`() {
        val s = Security(appLock = true, relockAfter = RelockAfter.FIFTEEN_MINUTES)
        val session = LockSession().apply { unlock() }
        session.left(10_000)
        session.returned(5_000, s)
        assertTrue(session.locked(s))
    }

    @Test
    fun `the PIN screen during a confirmed check does not count as away, in either order`() {
        val s = Security(appLock = true, relockAfter = RelockAfter.NOW)
        // Activity comes back before the success arrives.
        val a = LockSession()
        a.beginCheck()
        a.left(1_000)
        a.returned(4_000, s)
        a.endCheck(CheckOutcome.CONFIRMED, 4_001, s)
        a.unlock()
        assertFalse(a.locked(s))
        // Success arrives before the activity comes back.
        val b = LockSession()
        b.beginCheck()
        b.left(1_000)
        b.endCheck(CheckOutcome.CONFIRMED, 4_000, s)
        b.unlock()
        b.returned(4_001, s)
        assertFalse(b.locked(s))
    }

    @Test
    fun `leaving during a check that was not confirmed counts from when they left`() {
        val s = Security(appLock = true, relockAfter = RelockAfter.ONE_MINUTE)
        val session = LockSession().apply { unlock() }
        session.beginCheck()
        session.left(1_000)
        session.endCheck(CheckOutcome.CANCELLED, 1_500, s)
        session.returned(1_000 + 60_000, s)
        assertTrue(session.locked(s))
    }

    @Test
    fun `private lists hide again when the app relocks, even with the app lock off`() {
        val s = Security(privateLists = true, relockAfter = RelockAfter.ONE_MINUTE)
        val session = LockSession()
        assertTrue(session.privateHidden(s))
        session.showPrivate()
        assertFalse(session.privateHidden(s))
        session.left(0)
        session.returned(30_000, s)
        assertFalse(session.privateHidden(s))
        session.left(100_000)
        session.returned(200_000, s)
        assertTrue(session.privateHidden(s))
        assertFalse(session.privateHidden(Security()))
    }

    @Test
    fun `turning the lock on keeps the owner in`() {
        val session = LockSession()
        session.lockTurnedOn()
        assertFalse(session.locked(Security(appLock = true)))
    }

    @Test
    fun `screenshots are blocked while App lock or hidden lists is on, and only then`() {
        assertFalse("defaults block nothing", SecurityRules.blockScreenCapture(Security()))
        assertTrue(SecurityRules.blockScreenCapture(Security(appLock = true)))
        assertTrue(SecurityRules.blockScreenCapture(Security(privateLists = true)))
        assertTrue(SecurityRules.blockScreenCapture(Security(appLock = true, privateLists = true)))
        // The other settings are about approvals and how to check, not about
        // what is on screen: on their own they block nothing.
        assertFalse(SecurityRules.blockScreenCapture(Security(approvals = ApprovalCheck.EVERY)))
        assertFalse(SecurityRules.blockScreenCapture(Security(method = CheckMethod.FINGERPRINT_ONLY)))
        assertFalse(SecurityRules.blockScreenCapture(Security(relockAfter = RelockAfter.NOW)))
        // Whether the app is locked right now does not matter: the rule is
        // the setting, so an unlocked, in-use Jarvis is covered too.
        val session = LockSession()
        session.lockTurnedOn()
        val on = Security(appLock = true)
        assertFalse(session.locked(on))
        assertTrue(SecurityRules.blockScreenCapture(on))
    }

    @Test
    fun `a pairing token shown in plain letters blocks screenshots whatever the settings`() {
        assertTrue(SecurityRules.blockScreenCapture(Security(), keyShown = true))
        assertTrue(SecurityRules.blockScreenCapture(Security(appLock = true), keyShown = true))
        // Hidden again: back to what the settings say.
        assertFalse(SecurityRules.blockScreenCapture(Security(), keyShown = false))
        assertTrue(SecurityRules.blockScreenCapture(Security(privateLists = true), keyShown = false))
    }

    @Test
    fun `a backup recovery code on screen blocks screenshots whatever the settings`() {
        // P-3 of the 2026-10-27 privacy audit. The code is shown once, Jarvis
        // keeps no copy, and it is the whole key to a backup holding memory,
        // chat history and settings - so a screenshot, a cast or the
        // recent-apps picture taken with the dialog up would hand it over.
        // Same rule as the pairing token one test above.
        assertTrue(
            "defaults: a code on screen must still block",
            SecurityRules.blockScreenCapture(Security(), codeShown = true),
        )
        assertTrue(SecurityRules.blockScreenCapture(Security(appLock = true), codeShown = true))
        assertTrue(SecurityRules.blockScreenCapture(Security(privateLists = true), codeShown = true))
        // Closed again: back to what the settings say, and nothing else keeps
        // the block on.
        assertFalse(SecurityRules.blockScreenCapture(Security(), codeShown = false))
        // The two guards are independent reasons, not one shared flag: a code
        // hidden while the pairing key is shown is still covered, and the
        // other way round.
        assertTrue(SecurityRules.blockScreenCapture(Security(), keyShown = true, codeShown = false))
        assertTrue(SecurityRules.blockScreenCapture(Security(), keyShown = false, codeShown = true))
        assertFalse(
            SecurityRules.blockScreenCapture(Security(), keyShown = false, codeShown = false),
        )
    }

    @Test
    fun theHiddenListsSettingSaysWhatItHidesInTheDesktopsWords() {
        val says = SecurityRules.PRIVATE_HIDES
        for (hid in listOf("deep questions", "timers, reminders and lists", "morning briefing's lines",
            "what a focus session is on", "Their notifications say only what kind of thing is due.")) {
            org.junit.Assert.assertTrue(hid, hid in says)
        }
        val js = listOf(java.io.File("../../jarvis-desktop/src/security-settings.js"),
            java.io.File("../jarvis-desktop/src/security-settings.js"))
            .firstOrNull { it.isFile }?.readText() ?: return
        val m = Regex("""export const PRIVATE_HIDES = ([\s\S]*?);\n""").find(js)
        org.junit.Assert.assertNotNull("the desktop's PRIVATE_HIDES is gone", m)
        val desktop = Regex("\"([^\"]*)\"").findAll(m!!.groupValues[1]).joinToString("") { it.groupValues[1] }
        org.junit.Assert.assertEquals(desktop, says)
    }

    // --- "Swipe to approve or deny" (the owner, 2026-09-28) ---

    @Test
    fun `swiping is on by default, as it was before the setting existed`() {
        assertTrue(Security().swipeDecides)
    }

    @Test
    fun `turning swiping off is stricter, so it needs no check`() {
        assertFalse(SecurityRules.loosens(Security(), Security(swipeDecides = false)))
    }

    @Test
    fun `turning swiping back on loosens, so it needs the check`() {
        assertTrue(SecurityRules.loosens(Security(swipeDecides = false), Security()))
    }

    @Test
    fun `swiping off is saved, and a phone with nothing saved reads it as on`() {
        val stored = SecurityRules.toStored(Security(swipeDecides = false))
        assertEquals("false", stored[SecurityRules.KEY_SWIPE])
        assertFalse(SecurityRules.fromStored { stored[it] }.swipeDecides)
        assertTrue(SecurityRules.fromStored { null }.swipeDecides)
        // Anything unreadable falls back to on - today's behaviour, never looser.
        assertTrue(SecurityRules.fromStored { if (it == SecurityRules.KEY_SWIPE) "maybe" else null }.swipeDecides)
    }

    @Test
    fun `the Checks line says when swiping is off, and says nothing new when it is on`() {
        assertTrue(SecurityRules.summary(Security(swipeDecides = false)).endsWith(SecurityRules.SWIPE_OFF_SUMMARY))
        assertFalse(SecurityRules.summary(Security()).contains(SecurityRules.SWIPE_OFF_SUMMARY))
        val locked = Security(appLock = true, swipeDecides = false)
        assertTrue(SecurityRules.summary(locked).endsWith(SecurityRules.SWIPE_OFF_SUMMARY))
    }

    // --- M12: the first-pair default, and lock-screen redaction ---

    @Test
    fun `App lock defaults on at first pairing, for a phone that can check`() {
        val on = SecurityRules.setupDefault(Security(), canCheck = true, alreadyPaired = false)
        assertTrue(on.appLock)
        // The other choices are untouched.
        assertEquals(Security().relockAfter, on.relockAfter)
        assertEquals(Security().method, on.method)
        // A re-pair is an existing phone: the owner's choice is left exactly.
        val existing = SecurityRules.setupDefault(
            Security(appLock = false, privateLists = true), canCheck = true, alreadyPaired = true,
        )
        assertFalse(existing.appLock)
        assertTrue(existing.privateLists)
        // No way to check: the setup adds no lock, and never removes one the
        // owner already had (availability can be transiently busy).
        val cannot = SecurityRules.setupDefault(Security(), canCheck = false, alreadyPaired = false)
        assertFalse(cannot.appLock)
        assertTrue(SecurityRules.setupDefault(Security(appLock = true), false, false).appLock)
        // A phone already on before setup stays on.
        assertTrue(SecurityRules.setupDefault(Security(appLock = true), true, false).appLock)
    }

    @Test
    fun `notification words are redacted when App lock is on, lists are hidden, or the phone has no secure lock`() {
        assertTrue(SecurityRules.notificationsLocked(Security(appLock = true), deviceSecure = true))
        assertTrue(SecurityRules.notificationsLocked(Security(privateLists = true), deviceSecure = true))
        assertTrue(SecurityRules.notificationsLocked(Security(), deviceSecure = false))
        assertFalse(SecurityRules.notificationsLocked(Security(), deviceSecure = true))
        // Any one is enough: turning both settings off does not override an
        // insecure keyguard, which is the whole M12 point.
        assertTrue(
            SecurityRules.notificationsLocked(
                Security(appLock = false, privateLists = false),
                deviceSecure = false,
            ),
        )
    }

    @Test
    fun `the setup sentences say what happened and how to fix it`() {
        assertTrue(SecurityRules.SETUP_LOCK_ON.startsWith("App lock is on"))
        assertTrue(SecurityRules.SETUP_LOCK_OFF.contains("no screen lock"))
        assertTrue(SecurityRules.SETUP_LOCK_OFF.contains("Risky approvals"))
    }
}
