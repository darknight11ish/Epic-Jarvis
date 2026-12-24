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
            shell("input keyevent KEYCODE_HOME")
            val log = StringBuilder()
            repeat(12) { log.append("\nD ").append(it).append(' ').append(state()); Thread.sleep(1_000) }
            log.append("\nframes ").append(frames(2_000))
            if (frames(1_000) <= 3) org.junit.Assert.fail("DIAG $log")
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

    private fun state(): String {
        var r = ""
        main {
            val c = AvatarOverlayService::class.java
            val s = c.declaredFields.first { it.name == "showing" }.apply { isAccessible = true }.get(null)
            fun f(n: String) = runCatching { c.getDeclaredField(n).apply { isAccessible = true }.get(s) }.getOrElse { "?" }
            val root = f("avatarView") as? android.view.View
            r = "faceShown=${f("faceShown")} covering=${f("covering")} shared=${f("shared")} inSight=${JarvisRuntime.inSight.value} " +
                "awake=${(f("awake") as? kotlinx.coroutines.flow.StateFlow<*>)?.value} root=${root?.visibility} win=${root?.windowVisibility} " +
                "faceNow=${FloatingFaceView.faceNow()} doc=${com.jarvis.client.face.ExtrasNow.doc} closed=${JarvisRuntime.settings.hangClosed.value} " +
                "locked=${context.getSystemService(android.app.KeyguardManager::class.java).isKeyguardLocked} steps=${FloatingFaceView.steps}"
        }
        return r
    }

    /** Whether a hidden window over other apps is told that the status bar came back. */
    @Test
    fun probeInsets() {
        val wm = context.getSystemService(android.view.WindowManager::class.java)
        val log = StringBuffer()
        val views = ArrayList<android.view.View>()
        ActivityScenario.launch(MainActivity::class.java).use { sc ->
            main {
                for (n in listOf("stays", "goes")) {
                    val v = android.view.View(context)
                    v.setOnApplyWindowInsetsListener { view, i ->
                        val bar = i.isVisible(android.view.WindowInsets.Type.statusBars())
                        log.append("\n").append(n).append(" bar=").append(bar)
                        if (n == "goes") view.visibility = if (bar) android.view.View.VISIBLE else android.view.View.GONE
                        i
                    }
                    wm.addView(v, android.view.WindowManager.LayoutParams(200, 200,
                        android.view.WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
                        android.view.WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE,
                        android.graphics.PixelFormat.TRANSLUCENT))
                    views += v
                }
            }
            Thread.sleep(2_000); log.append("\n-- hide bars")
            sc.onActivity { it.window.insetsController?.hide(android.view.WindowInsets.Type.statusBars()) }
            Thread.sleep(3_000); log.append("\n-- home")
            shell("input keyevent KEYCODE_HOME")
            Thread.sleep(5_000)
            main {
                log.append("\nend: ").append(views.map { it.visibility })
                log.append(" metrics bar=").append(wm.currentWindowMetrics.windowInsets.isVisible(android.view.WindowInsets.Type.statusBars()))
                views.forEach { wm.removeView(it) }
            }
        }
        org.junit.Assert.fail("DIAG insets $log")
    }
}
