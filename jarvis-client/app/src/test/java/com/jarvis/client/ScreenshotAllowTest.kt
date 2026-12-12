package com.jarvis.client

import com.jarvis.client.data.Security
import com.jarvis.client.data.SecurityRules
import com.jarvis.client.net.ScreenshotRoute
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** "Allow screenshots while locked" (2026-12-11): default unchanged, loosening asks, undo is instant. */
class ScreenshotAllowTest {
    private val locked = Security(appLock = true, privateLists = true)

    @Test
    fun defaultIsUnchanged() {
        assertFalse(Security().allowCapture)
        assertTrue(SecurityRules.blockScreenCapture(locked))
        assertFalse(SecurityRules.blockScreenCapture(Security()))
    }

    @Test
    fun allowingLetsTheLockAndListsThrough() {
        assertFalse(SecurityRules.blockScreenCapture(locked.copy(allowCapture = true)))
    }

    @Test
    fun secretsAreNeverCapturableWhateverTheSwitch() {
        val on = locked.copy(allowCapture = true)
        assertTrue(SecurityRules.blockScreenCapture(on, keyShown = true))
        assertTrue(SecurityRules.blockScreenCapture(on, handoffShown = true))
        assertTrue(SecurityRules.blockScreenCapture(on, formPictureShown = true))
        assertTrue(SecurityRules.blockScreenCapture(on, codeShown = true))
    }

    @Test
    fun allowingLoosensAndBlockingAgainDoesNot() {
        assertTrue(SecurityRules.loosens(locked, locked.copy(allowCapture = true)))
        assertFalse(SecurityRules.loosens(locked.copy(allowCapture = true), locked))
    }

    @Test
    fun itSurvivesStorageAndAnUnreadableValueMeansBlocked() {
        val stored = SecurityRules.toStored(locked.copy(allowCapture = true))
        assertTrue(SecurityRules.fromStored { stored[it] }.allowCapture)
        assertFalse(SecurityRules.fromStored { null }.allowCapture)
        assertFalse(SecurityRules.fromStored { if (it == SecurityRules.KEY_ALLOW_CAPTURE) "maybe" else null }.allowCapture)
    }

    @Test
    fun theRouteHeaderIsReadStrictly() {
        assertEquals(true, ScreenshotRoute.fromRoute("""{"quick":"screenshot_set","screenshots":"allow"}"""))
        assertEquals(false, ScreenshotRoute.fromRoute("""{"screenshots":"block"}"""))
        assertNull(ScreenshotRoute.fromRoute("""{"screenshots":"yes"}"""))
        assertNull(ScreenshotRoute.fromRoute("""{"screenshots":true}"""))
        assertNull(ScreenshotRoute.fromRoute("not json"))
        assertNull(ScreenshotRoute.fromRoute(null))
    }

    @Test
    fun allowingGoesThroughTheCheckedPathNotAroundIt() {
        var dir: java.io.File? = java.io.File(System.getProperty("user.dir") ?: ".").absoluteFile
        val rel = "jarvis-client/app/src/main/java/com/jarvis/client/MainActivity.kt"
        while (dir != null && !java.io.File(dir, rel).isFile) dir = dir.parentFile
        val ma = java.io.File(dir!!, rel).readText()
        val start = ma.indexOf("chat.screenshotChange")
        assertTrue(start >= 0)
        val block = ma.substring(start, start + 900)
        assertTrue(block.contains("changeSecurity("))
        assertFalse(block.contains("setSecurity("))
    }
}
