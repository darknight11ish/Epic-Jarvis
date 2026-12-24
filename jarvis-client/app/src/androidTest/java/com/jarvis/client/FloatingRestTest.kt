package com.jarvis.client

import android.os.ParcelFileDescriptor
import android.os.PowerManager
import android.os.SystemClock
import android.provider.Settings
import android.util.Log
import androidx.test.core.app.ActivityScenario
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.jarvis.client.data.PipMode
import com.jarvis.client.face.FaceEase
import com.jarvis.client.face.FaceQuality
import com.jarvis.client.net.AnimalOptions
import com.jarvis.client.service.AvatarOverlayService
import com.jarvis.client.service.FloatingFaceView
import org.junit.After
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith

/**
 * The face over other apps costs nothing while nobody can see it (the owner,
 * 2026-12-24: "how to balance battery usage"). Counted on a real Android,
 * because it is Android that decides what a window over other apps is told when
 * the screen goes off: an activity's window is hidden then, and this one is not.
 */
@RunWith(AndroidJUnit4::class)
class FloatingRestTest {

    private val context get() = ApplicationProvider.getApplicationContext<android.content.Context>()

    private fun shell(command: String) {
        val out = InstrumentationRegistry.getInstrumentation().uiAutomation.executeShellCommand(command)
        ParcelFileDescriptor.AutoCloseInputStream(out).use { it.readBytes() }
    }

    private fun main(block: () -> Unit) = InstrumentationRegistry.getInstrumentation().runOnMainSync(block)

    private fun waitFor(what: String, ms: Long = 15_000, yes: () -> Boolean) {
        val until = System.currentTimeMillis() + ms
        while (!yes()) {
            assertTrue("waited ${ms / 1000} s for: $what", System.currentTimeMillis() < until)
            Thread.sleep(100)
        }
    }

    private val lit get() = context.getSystemService(PowerManager::class.java).isInteractive

    /** Frames the floating face worked out in [ms]. */
    private fun frames(ms: Long): Long {
        val from = FloatingFaceView.steps
        Thread.sleep(ms)
        return FloatingFaceView.steps - from
    }

    private fun wake() {
        shell("input keyevent KEYCODE_WAKEUP")
        shell("wm dismiss-keyguard")
    }

    private fun hang(on: Boolean) = main {
        JarvisRuntime.appearance.setAnimal(
            checkNotNull(AnimalOptions.decode("""{"extras":{"v":{"hang":$on,"hang_idle":"sit","hang_where":"corner","hang_corner":"br"},"now":{}}}""")),
        )
    }

    @Before
    fun ready() {
        shell("appops set ${context.packageName} SYSTEM_ALERT_WINDOW allow")
        assumeTrue("this phone does not let the test show a window over other apps", Settings.canDrawOverlays(context))
        JarvisRuntime.initialize(context)
        JarvisRuntime.settings.setHost("127.0.0.1:1")
        JarvisRuntime.tokens.setToken("instrumentation-test-token")
        JarvisRuntime.appearance.setFace("robot")
        // On, its window takes Atlas's place on the Home screen and the face stays in.
        JarvisRuntime.settings.setPipMode(PipMode.OFF)
        wake()
    }

    @After
    fun tidy() {
        wake()
        JarvisRuntime.settings.setPipMode(PipMode.DEFAULT)
        FaceQuality.battery = null
        hang(false)
        main { AvatarOverlayService.stop(context) }
        waitFor("the floating face to close") { !AvatarOverlayService.running.value }
    }

    @Test
    fun nothingIsWorkedOutWithTheScreenOff() {
        hang(true)
        ActivityScenario.launch(MainActivity::class.java).use {
            waitFor("the floating face's service") { AvatarOverlayService.running.value }
            // Behind Atlas's own screen it steps aside; over another app it is out.
            shell("input keyevent KEYCODE_HOME")
            waitFor("Atlas to leave the screen") { !JarvisRuntime.inSight.value }
            waitFor("the face to be out and moving") { frames(1_000) > 3 }
            // An emulator says it is on a charger, which keeps the face lively.
            FaceQuality.battery = { 80 to false }
            FaceQuality.leftAloneFor(0, SystemClock.uptimeMillis())
            val out = frames(3_000)
            // "Balanced": left alone it draws half as often, then dozes; a use wakes it.
            FaceQuality.leftAloneFor(FaceEase.GENTLE_AFTER_MS, SystemClock.uptimeMillis())
            Thread.sleep(500)
            val gentle = frames(3_000)
            FaceQuality.leftAloneFor(FaceEase.DOZE_AFTER_MS, SystemClock.uptimeMillis())
            Thread.sleep(500)
            val doze = frames(3_000)
            FaceQuality.used(SystemClock.uptimeMillis())
            Thread.sleep(500)
            val again = frames(3_000)

            shell("input keyevent KEYCODE_SLEEP")
            waitFor("the screen to go off") { !lit }
            Thread.sleep(1_500)
            val off = frames(4_000)

            wake()
            waitFor("the screen to come back") { lit }
            waitFor("the face to move again") { frames(1_000) > 3 }
            Log.i("JarvisFloatingRest", "3 s out: $out frames, gentle $gentle, dozing $doze, used again $again; 4 s with the screen off: $off")
            assertTrue("left alone it should draw about half: $out, then $gentle", gentle < out * 0.7)
            assertTrue("dozing it should draw about a third: $out, then $doze", doze in 1 until gentle && doze < out * 0.5)
            assertTrue("used again it should be lively again: $doze, then $again", again > gentle)
            assertTrue("with the screen off it still worked out $off frames in 4 s (out over another app: $out in 3 s)", off == 0L)
        }
    }
}
