package com.jarvis.client

import com.jarvis.client.data.CardShield
import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * While an approval card is on screen, nothing may sit over it: other apps'
 * overlay windows and Atlas's own floating face are hidden, and a touch that
 * arrives through another window is ignored ([CardShield], 2026-12-24).
 *
 * The counting is tested for real. The Android half (a Window, a Service) is
 * beyond a JVM test, so it is pinned in the source; whether an overlay really
 * disappears is a check on the phone, not proven here.
 */
class CardShieldTest {

    private val log = mutableListOf<String>()

    private fun enter(window: String): () -> Unit = CardShield.enter(window) {
        log += "shield $window"
        val undo: () -> Unit = { log += "unshield $window" }
        undo
    }

    @Test
    fun `the first card shields its window and the last one lets go`() {
        assertFalse(CardShield.onScreen.value)
        val first = enter("a")
        assertTrue(CardShield.onScreen.value)
        val second = enter("a")
        assertEquals(listOf("shield a"), log)
        first()
        assertTrue(CardShield.onScreen.value)
        assertEquals(listOf("shield a"), log)
        second()
        assertFalse(CardShield.onScreen.value)
        assertEquals(listOf("shield a", "unshield a"), log)
    }

    @Test
    fun `two windows are shielded each on their own`() {
        val a = enter("a")
        val b = enter("b")
        a()
        assertTrue(CardShield.onScreen.value)
        b()
        assertFalse(CardShield.onScreen.value)
        assertEquals(listOf("shield a", "shield b", "unshield a", "unshield b"), log)
    }

    @Test
    fun `letting go twice does not let go of another card`() {
        val first = enter("a")
        val second = enter("a")
        first()
        first()
        assertTrue(CardShield.onScreen.value)
        second()
        assertFalse(CardShield.onScreen.value)
    }

    private val main = "jarvis-client/app/src/main"

    private fun file(path: String): String {
        var dir: File? = File(System.getProperty("user.dir")!!)
        while (dir != null && !File(dir, path).isFile) dir = dir.parentFile
        return File(requireNotNull(dir) { "not found: $path" }, path).readText().replace("\r\n", "\n")
    }

    @Test
    fun `the app may ask Android to hide other windows`() {
        assertTrue(
            file("$main/AndroidManifest.xml")
                .contains("<uses-permission android:name=\"android.permission.HIDE_OVERLAY_WINDOWS\" />"),
        )
    }

    @Test
    fun `every approval card shields itself while it can be seen`() {
        val card = file("$main/java/com/jarvis/client/ui/approval/ApprovalCard.kt")
        assertTrue(card.contains("ShieldApprovalCard()"))
        val effect = file("$main/java/com/jarvis/client/ui/approval/ShieldApprovalCard.kt")
        assertTrue(effect.contains("setHideOverlayWindows(true)"))
        assertTrue(effect.contains("setHideOverlayWindows(false)"))
        assertTrue(effect.contains("filterTouchesWhenObscured = true"))
        // A card in a dialog is in the dialog's own window.
        assertTrue(effect.contains("DialogWindowProvider"))
        // Only while it can be seen: the face comes back over other apps.
        assertTrue(effect.contains("Lifecycle.Event.ON_START"))
        assertTrue(effect.contains("Lifecycle.Event.ON_STOP"))
    }

    @Test
    fun `the floating face and its small windows hide while a card is up`() {
        val overlay = file("$main/java/com/jarvis/client/service/AvatarOverlayService.kt")
        assertTrue(overlay.contains("CardShield.onScreen.collect"))
        assertTrue(overlay.contains("val show = !pipUpNow && !CardShield.onScreen.value &&"))
        assertTrue(overlay.contains("if (panelView != null || pipUpNow || CardShield.onScreen.value) return"))
        assertTrue(overlay.contains("if (closeTarget != null || CardShield.onScreen.value) return"))
    }
}
