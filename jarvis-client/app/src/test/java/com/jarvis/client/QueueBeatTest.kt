package com.jarvis.client

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * The phone's fallback queue read (the owner's report of 2026-10-29): *"no stale
 * card left showing, no dead Approve/Deny on a resolved card."*
 *
 * Every Android surface - the home-screen approval widget, the notification,
 * Home's card, the Inbox plate - draws from `JarvisRuntime.pending`, and before
 * this the only thing that ever re-assigned it was the PC's `approval` event. A
 * doorbell that is missed leaves a decided card on the lock screen for ever, so
 * `JarvisRuntime` now re-reads the queue on a 30-second beat while a card is
 * waiting on a link that can answer. [QueueBeat] is that decision on its own,
 * because the runtime is a singleton built from a `Context` and cannot be
 * constructed in a JVM test.
 *
 * The cases that must be FALSE matter as much as the ones that must be true: a
 * beat that fired on an empty queue would be a poll of the owner's PC every 30
 * seconds for nothing, and one that fired on a dead link would replace a card
 * with "Could not re-read what is waiting" over a queue that is fine.
 *
 * The DISCOVERY half (2026-11-28) is the other question: with nothing waiting,
 * when is it worth one read a minute to find a card the phone never received?
 * `due` cannot answer that - it counts `pending`, and a card that never arrived
 * is not in `pending` - so `discover` is its own rule with its own bounds.
 */
class QueueBeatTest {

    @Test
    fun `a card waiting on a live link is re-read`() {
        assertTrue(
            "this is the whole case: something is on the home screen and the PC can be asked",
            QueueBeat.due(waiting = 1, connected = true),
        )
        assertTrue(QueueBeat.due(waiting = 4, connected = true))
    }

    @Test
    fun `an empty queue is never asked about by the stale-card beat`() {
        // Nothing is drawn from the queue, so there is nothing a stale read could
        // hold open. This is what keeps `due` - the 30-second correction of a
        // card already on screen - from being a poll. FINDING a card is
        // `discover`'s job, and it is bounded separately (below).
        assertFalse(QueueBeat.due(waiting = 0, connected = true))
    }

    // ------------------------------------------- finding a card that never came

    /**
     * The half that left (2026-11-28): a missed `approval` event means no card
     * arrived, so `pending` is empty, so `due` is false - and the beat that
     * exists to survive a missed doorbell was silent in exactly that case. A
     * `price_radar_enable` card lapsed that way with `decided_by: null`, and it
     * is a one-tap approve here, so the card was never the problem.
     */
    @Test
    fun `a quiet queue on a live link is read once a minute to find a card`() {
        assertTrue(
            "a minute with nothing waiting is exactly when a missed card is found",
            QueueBeat.discover(connected = true, idleForMs = QueueBeat.DISCOVERY_MS),
        )
        assertTrue(QueueBeat.discover(connected = true, idleForMs = 5 * QueueBeat.DISCOVERY_MS))
        assertFalse(
            "the beat ticks every 30 s, so every other tick must be silent",
            QueueBeat.discover(connected = true, idleForMs = QueueBeat.EVERY_MS),
        )
        assertFalse(QueueBeat.discover(connected = true, idleForMs = 0L))
    }

    @Test
    fun `discovery adds no request to a phone with no link`() {
        // Same rule `due` follows: a dead link has its own recovery, and asking
        // anyway would replace a fine queue with "Could not re-read what is
        // waiting" about a phone with no signal.
        assertFalse(QueueBeat.discover(connected = false, idleForMs = 0L))
        assertFalse(QueueBeat.discover(connected = false, idleForMs = 10 * QueueBeat.DISCOVERY_MS))
    }

    @Test
    fun `discovery is slower than the stale-card beat and well inside the PC's card window`() {
        assertTrue(
            "discovery must not run on every 30 s tick: ${QueueBeat.DISCOVERY_MS}",
            QueueBeat.DISCOVERY_MS >= 2 * QueueBeat.EVERY_MS,
        )
        // The PC's own `[autonomy] approval_timeout_seconds = 900`. A minute is
        // fourteen more chances to find a card while it can still be answered;
        // a discovery beat near that window would find cards already too late.
        assertTrue(
            "discovery must find a card while the PC can still answer it: ${QueueBeat.DISCOVERY_MS}",
            QueueBeat.DISCOVERY_MS <= 900_000L / 3,
        )
        assertTrue(
            "and it must not be a busy loop either: ${QueueBeat.DISCOVERY_MS}",
            QueueBeat.DISCOVERY_MS >= 30_000L,
        )
    }

    @Test
    fun `a link that is down is left to its own recovery`() {
        // `refreshPending`'s failure arm sets `stale` and a notice, so asking on
        // a dead line would turn a phone with no signal into one that says
        // "Could not re-read what is waiting" every 30 seconds.
        assertFalse(QueueBeat.due(waiting = 1, connected = false))
        assertFalse(QueueBeat.due(waiting = 0, connected = false))
        assertFalse(QueueBeat.due(waiting = 9, connected = false))
    }

    @Test
    fun `the beat is the same thirty seconds the desktop's safety net uses`() {
        // `jarvis_hud.html`'s `setInterval(() => apprPoll(), 30000)` and
        // `stream.rs`'s `QUEUE_BEAT` are the other two halves. One number, so
        // "how stale can a card be" has one answer across the three surfaces.
        assertTrue(
            "the beat must not be slower than the desktop's: ${QueueBeat.EVERY_MS}",
            QueueBeat.EVERY_MS == 30_000L,
        )
        assertTrue(
            "and not a busy loop either",
            QueueBeat.EVERY_MS >= 10_000L,
        )
    }

    /**
     * The STALE dimension, which is the one the two platforms must agree on
     * (2026-10-30 follow-up). The rule is TWO conditions on both sides -
     * `waiting > 0 && connected` here, `connected && approvals > 0` in
     * `stream.rs` - and `stale` is deliberately not one of them.
     *
     * Why: a stale link is what one failed queue read leaves behind, and the
     * next successful read is the only thing that clears it. On the desktop,
     * requiring `!stale` meant one transient failure switched off the only
     * retry that could recover, so Approve stayed refused until the hourly
     * reconnect. Here a success sets `refreshedSinceOpen`, which the stale
     * watchdog uses to clear `_stale`, so the same recovery is already in
     * place - and suppressing the beat while stale would remove it.
     *
     * The reflection check is the part that can catch a regression: if a
     * `stale` term is added to the signature, the parameter count stops being
     * two and this fails. The matrix below names `stale` on every row so the
     * intent is not hidden in a loop variable.
     */
    @Test
    fun `stale is not a condition - a waiting card on a connected link is re-read`() {
        assertEquals(
            "QueueBeat.due must take waiting and connected, and no stale term",
            2,
            QueueBeat::class.java.getDeclaredMethod(
                "due",
                Int::class.javaPrimitiveType!!,
                Boolean::class.javaPrimitiveType!!,
            ).parameterCount,
        )
        for (stale in listOf(false, true)) {
            assertTrue(
                "stale=$stale: something is on screen and the PC can be asked",
                QueueBeat.due(waiting = 1, connected = true),
            )
            assertFalse(
                "stale=$stale: nothing is waiting, so there is nothing to correct",
                QueueBeat.due(waiting = 0, connected = true),
            )
            assertFalse(
                "stale=$stale: a dead link has its own recovery",
                QueueBeat.due(waiting = 1, connected = false),
            )
            assertFalse(
                "stale=$stale: nothing waiting and no link",
                QueueBeat.due(waiting = 0, connected = false),
            )
        }
    }

    // ------------------------------------------------------- the wiring ----

    /**
     * The rule above decides nothing on its own: `JarvisRuntime` is the thing
     * that runs it, and there is no way to construct that singleton (it takes a
     * `Context` and starts collectors) in a JVM test. So this is a SOURCE test
     * and says so, the same shape `ApprovalDecisionTest` uses for its own
     * finding - the closure that clears the card's flag cannot be reached
     * off-device either.
     *
     * Comments are stripped before anything is looked for, so no assertion here
     * can be satisfied by a comment naming the same thing on purpose.
     */
    @Test
    fun `the runtime runs the beat and does not stack a second one`() {
        val src = code(repoFile("jarvis-client/app/src/main/java/com/jarvis/client/JarvisRuntime.kt").readText())
        assertTrue(
            "nothing starts the beat - every surface is back to the event only",
            src.contains("queueBeat = scope.launch {"),
        )
        assertTrue(
            "the beat must not be re-created beside a running one on a restart",
            src.contains("queueBeat?.cancel()"),
        )
        assertTrue(
            "the wait must be QueueBeat's, not a number typed here",
            src.contains("delay(QueueBeat.EVERY_MS)"),
        )
        assertTrue(
            "and it must ask the rule rather than re-read unconditionally",
            src.contains("QueueBeat.due("),
        )
        assertTrue(
            "the beat must also FIND a card, not only correct one already on screen " +
                "(2026-11-28: a price_radar_enable card expired with decided_by null)",
            src.contains("QueueBeat.discover("),
        )
        // The read itself must be refreshPending - the ONE assignment of
        // `pending` every Android surface draws from.
        val fromBeat = src.substringAfter("queueBeat = scope.launch {")
        val loop = fromBeat.substringBefore("\n        }")
        assertTrue(
            "the beat must re-read through refreshPending, the one queue read",
            loop.contains("refreshPending()"),
        )
        // And every read must be ordered, or the beat's slow pre-decision
        // answer can re-add the card a decision just cleared
        // (`PendingRefreshOrderTest` proves the ordering itself).
        assertTrue(
            "every read must take a generation number before the request",
            src.contains("val generation = pendingReadOrder.begin()"),
        )
        assertTrue(
            "and only the newest read may write the queue",
            src.contains("pendingReadOrder.applyIfLatest(generation)"),
        )
        assertTrue(
            "discovery's own traffic must be bounded by a real read timestamp, " +
                "taken before the request so a failure counts",
            src.contains("lastQueueReadAt = System.currentTimeMillis()"),
        )
    }

    private fun repoFile(rel: String): File {
        var d: File? = File(System.getProperty("user.dir") ?: ".").absoluteFile
        while (d != null) {
            val f = File(d, rel)
            if (f.isFile) return f
            d = d.parentFile
        }
        error("$rel not found above ${System.getProperty("user.dir")}")
    }

    /** Comments become empty lines, so a comment cannot satisfy an assertion. */
    private fun code(text: String): String {
        val out = ArrayList<String>()
        var inBlock = false
        for (line in text.lines()) {
            val t = line.trimStart()
            if (inBlock) {
                if (t.contains("*/")) inBlock = false
                out.add("")
                continue
            }
            if (t.startsWith("/*")) {
                if (!t.contains("*/")) inBlock = true
                out.add("")
                continue
            }
            if (t.startsWith("//")) {
                out.add("")
                continue
            }
            out.add(line)
        }
        return out.joinToString("\n")
    }
}
