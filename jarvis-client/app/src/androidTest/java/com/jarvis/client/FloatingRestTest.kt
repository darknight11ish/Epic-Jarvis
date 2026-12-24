package com.jarvis.client

import android.os.ParcelFileDescriptor
import android.os.PowerManager
import android.provider.Settings
import android.util.Log
import androidx.test.core.app.ActivityScenario
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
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

    private fun say(command: String): String {
        val out = InstrumentationRegistry.getInstrumentation().uiAutomation.executeShellCommand(command)
        return ParcelFileDescriptor.AutoCloseInputStream(out).use { it.readBytes().decodeToString() }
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
        wake()
    }

    @After
    fun tidy() {
        wake()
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
            // Pressed again until it takes: right after a launch it can be missed.
            val log = StringBuilder()
            fun look(w: String) {
                log.append("\n== ").append(w).append(" inSight=").append(JarvisRuntime.inSight.value).append(" state=").append(it.state).append(" pip=").append(JarvisRuntime.settings.pipMode.value)
                log.append("\n").append(say("dumpsys activity activities").lines().filter { l -> Regex("ResumedActivity|state=(RESUMED|PAUS|STOP|START)|mode=pinned|\\* Hist|mVisible=true").containsMatchIn(l) }.take(24).joinToString("\n") { l -> l.trim().take(170) })
                log.append("\n").append(say("dumpsys window").lines().filter { l -> l.contains("mCurrentFocus") || l.contains("mFocusedApp") }.joinToString(" | ") { l -> l.trim().take(150) })
            }
            look("before")
            for (n in 1..4) {
                shell("input keyevent KEYCODE_HOME")
                Thread.sleep(2_500)
                look("home $n")
                if (!JarvisRuntime.inSight.value) break
            }
            if (JarvisRuntime.inSight.value) org.junit.Assert.fail("DIAG $log")
            waitFor("the face to be out and moving") { frames(1_000) > 3 }
            val out = frames(3_000)

            shell("input keyevent KEYCODE_SLEEP")
            waitFor("the screen to go off") { !lit }
            Thread.sleep(1_500)
            val off = frames(4_000)

            wake()
            waitFor("the screen to come back") { lit }
            waitFor("the face to move again") { frames(1_000) > 3 }
            Log.i("JarvisFloatingRest", "3 s out: $out frames; 4 s with the screen off: $off")
            assertTrue("with the screen off it still worked out $off frames in 4 s (out over another app: $out in 3 s)", off == 0L)
        }
    }
}
