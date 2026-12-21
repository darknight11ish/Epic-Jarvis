package com.jarvis.client.ui.approval

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * DEF-113 - the waiting-card banner may only OPEN the card, never decide it.
 *
 * MEASURED ON THE OWNER'S PHONE 2026-11-28 (the lead's field test, audited in
 * `~/.openjarvis/logs/jarvis-2026-11-29.jsonl`): while a `change_own_config`
 * card waited, the phone showed "Connected · 1 waiting / Needs your OK /
 * Jarvis wants to change one of its settings / Open the card →", and a probe
 * tap on that waiting line ended in `{"event": "gate.approved", "by": "phone",
 * "id": "0c2cfe10dc76"}`. The banner's promise is "open", so the tap must not
 * be able to approve a `tier=ask` card - the owner's ruling of the same day:
 * a banner/footer that says "Open the card" MUST only open the card detail
 * view, and approving must require the explicit Approve inside the opened
 * card (non-negotiable #4, never auto-approve).
 *
 * WHAT THE OLD SHAPE WAS, and why the first test below bites on it. The
 * banner is an OVERLAY drawn over every screen but Home (`MainActivity`,
 * `waitingLineShown`); its only clickable was the little `Quiet` link at the
 * bottom, so every other row of the drawn band - the kicker, the title, the
 * "and N more waiting" line - sent the tap to whatever the overlay covered.
 * A tap on the band was therefore delivered to a control the banner does not
 * name. The fix is one tap target over the whole band (`CardWaitingLine`),
 * whose only possible action is `CardBannerAction.OpenCard` - a sealed type
 * with no approve/deny case - so the banner cannot express a decision even by
 * mistake.
 *
 * WHAT THIS SUITE HOLDS HONESTLY. There is no Compose test rule in this
 * project (`jarvis-client/app/build.gradle.kts:496-499` says why), so a JVM
 * test cannot render the banner and dispatch a tap through it. What it can
 * hold - and does - is:
 *  1. the routing type's only case, over a spread of card ids;
 *  2. the wiring, read off the sources the way `BottomReserveTest` already
 *     holds this Compose app: ONE target over the whole band, placed before
 *     the band's padding, no link-only target, no decision name in the file;
 *  3. the overlay's own `onOpen` lambda opens and does not decide;
 *  4. the measured geometry: the old link target was exactly one 48 dp touch
 *     row (144 px at density 3) inside a 249 px band, so 129 px of the band
 *     was never the link's and fell through.
 *
 * WHAT REMAINS UNPROVEN, said plainly: that Compose on a phone delivers a tap
 * on the kicker or the title to the new whole-band target and not to a control
 * beneath the overlay. That needs a device (or an emulator instrumentation
 * test this project does not run); the PR body names the device step, and the
 * field re-run on the next APK is what closes the row.
 */
class CardBannerTapTest {

    @Test
    fun `a banner tap can only open the card it names`() {
        // A real live id, a second real one, and the shapes a test or a bug
        // could pass: the action must still be the same single case.
        for (id in listOf("0c2cfe10dc76", "f2495b5e4e98", "", "and three more")) {
            val action = CardBannerTap.action(id)
            assertTrue(
                "a banner tap produced $action - the banner has no other outcome",
                action is CardBannerAction.OpenCard,
            )
            assertEquals("a banner tap opens the card it names", id, action.cardId)
        }
    }

    @Test
    fun `the banner action type carries no approve or deny case`() {
        val route = source(
            "jarvis-client/app/src/main/java/com/jarvis/client/ui/approval/CardBannerTap.kt",
        )
        assertTrue(
            "the banner's outcome must stay a sealed type, so a new outcome is a " +
                "compile error at the banner's `when` and not a quiet addition",
            route.contains("sealed interface CardBannerAction"),
        )
        assertTrue("OpenCard is the only case", route.contains("data class OpenCard"))
        // Every line that DECLARES an implementation of the sealed type; the
        // factory's `fun action(...): CardBannerAction` return type is not one.
        val cases = route.lines().count { line ->
            line.contains(": CardBannerAction") && !line.contains("fun action")
        }
        assertEquals(
            "exactly ONE outcome may implement the sealed type: $cases found, so a " +
                "decision case has been added to the banner's outcome type",
            1,
            cases,
        )
        for (call in listOf("onApprove", "onDeny", "approveItem", "denyItem", "decideAndReset", ".decide(")) {
            assertFalse(
                "the banner's outcome type must never carry $call - a decision belongs " +
                    "to the card's own Explicit Approve button, never to this banner",
                route.contains(call),
            )
        }
    }

    @Test
    fun `the whole drawn band is one target, and it is not the old link`() {
        val line = source(
            "jarvis-client/app/src/main/java/com/jarvis/client/ui/approval/CardWaitingLine.kt",
        )
        val targetAt = line.indexOf(".pressable(")
        assertTrue(
            "the banner must carry ONE tap target of its own; without it the band's " +
                "rows are inert and the tap goes to whatever the overlay covers",
            targetAt >= 0,
        )
        val paddingAt = line.indexOf(".padding(horizontal = 12.dp, vertical = 8.dp)")
        assertTrue(
            "the banner's padding must be found after the tap target (DEF-113 measured " +
                "the defect as a target smaller than the band it sits in)",
            paddingAt > targetAt,
        )
        assertFalse(
            "the old link-only quiet target must not come back: it left the kicker and " +
                "the title falling through the overlay",
            line.contains("Quiet("),
        )
        assertTrue(
            "the words the owner reads must not change",
            line.contains("\"\${CardWords.OPEN_CARD} →\""),
        )
        for (call in listOf("onApprove", "onDeny", "approveItem", "denyItem", "decideAndReset", ".decide(")) {
            assertFalse(
                "the banner must never call $call - opening is the whole of its job",
                line.contains(call),
            )
        }
    }

    @Test
    fun `MainActivity's overlay opens that card and decides nothing`() {
        val main = source("jarvis-client/app/src/main/java/com/jarvis/client/MainActivity.kt")
        // The line and the floating needs-you card share ONE action, so the
        // checks are on that action and on both places using it.
        val start = main.indexOf("val openCard: (String) -> Unit")
        assertTrue("the one open-the-card action must still be found", start >= 0)
        val call = main.substring(start, minOf(start + 1600, main.length))
        assertTrue(
            "the open callback must reset to Home, where the card is",
            call.substringBefore("if (look.needsYouCard)").contains("nav.resetTo(Screen.HOME)"),
        )
        assertTrue(
            "and it must focus that card, so the owner lands on it",
            call.substringBefore("if (look.needsYouCard)").contains("focusApproval.value = id"),
        )
        assertTrue("the line opens with it", call.contains("onOpen = openCard"))
        assertTrue("the floating card's Answer is it too", call.contains("onAnswer = openCard"))
        for (forbidden in listOf("approveItem", "denyItem", "decideAndReset", ".decide(", "onApprove")) {
            assertFalse(
                "the overlay that draws the banner must not call $forbidden",
                call.contains(forbidden),
            )
        }
    }

    @Test
    fun `the old link target was smaller than the band it sat in`() {
        // Measured from `uiautomator dump` on the owner's phone (1080x2412,
        // density 480 = 3 px to the dp) while the wake-word card waited:
        //   kicker  "Needs your OK"          [72,2103][346,2149]
        //   title   "Jarvis wants to ..."    [72,2149][919,2202]
        //   link    "Open the card →"        [102,2257][404,2303]
        //   the link's own clickable         [72,2208][434,2352]
        // So the old target was the link's 48 dp row and the band the line
        // paints is the kicker's top to the link's bottom.
        val linkTargetPx = 2352 - 2208
        val bandTopPx = 2103
        val bandBottomPx = 2352
        val bandPx = bandBottomPx - bandTopPx
        assertEquals("the old target was one 48 dp touch row at density 3", 144, linkTargetPx)
        assertEquals("the band the line paints, measured", 249, bandPx)
        assertTrue("the old target was strictly smaller than its own band", linkTargetPx < bandPx)
        assertEquals(
            "the kicker and title rows - the rows a probe tap would hit - were outside " +
                "the old target and fell through to the screen underneath",
            105,
            bandPx - linkTargetPx,
        )
        assertTrue(
            "the band is more than one 48 dp row tall, which is why a link-only target " +
                "could never cover it",
            bandPx > 48 * 3,
        )
    }

    /** A file under the repository, found by walking up from Gradle's folder. */
    private fun source(rel: String): String {
        var dir: File? = File(System.getProperty("user.dir") ?: ".").absoluteFile
        while (dir != null) {
            val f = File(dir, rel)
            if (f.isFile) return f.readText()
            dir = dir.parentFile
        }
        error("$rel not found above ${System.getProperty("user.dir")}")
    }
}
